// The board of the exam: complete chips, used only through their pins, wires with pull-ups, each chip on its own clock,
// and one host computer for each chip. A plain C interface for board.py.   SPDX-License-Identifier: Apache-2.0
#include "Vdut.h"
#include "verilated.h"
#include <cstdint>
#include <deque>
#include <vector>
typedef uint64_t U;
double sc_time_stamp() { return 0; }
struct Conn { int chip, sig, net; bool od; };                                          // sig: 0-7 ui, 8-15 uo, 16-23 uio. od: a transistor on the board, 1 = let go
struct Chip { Vdut* v; U next, half; bool clk; uint32_t in, out; uint32_t pins() const { return v->uo_out | v->uio_out << 8 | v->uio_oe << 16; } };
struct Step { uint32_t drive, value; U dt; };                                          // bit k: pin k of this host
struct Host { std::vector<int> net; std::deque<Step> q; std::vector<uint32_t> got; bool busy = false; U next = 0; uint64_t rng = 1; };
struct Spike { U t0, t1; int net, st; };
struct Tr { U t, v; };
struct Board {
  VerilatedContext cx; std::vector<Chip> ch; std::vector<Conn> cn; std::vector<Host> ho; std::vector<Spike> sp;
  U t = 0, pull = 0, xd = 0, xv = 0, val = 0, fight = 0, nfight = 0, sm = 0, sv = 0, keep = ~0ull, cycles = 0, slack = 0;
  U rise[64] = {0}, up[64] = {0}; bool rising = false; std::vector<Tr> tr; bool trace = false; U fmask = ~0ull;
  void feed(Chip& c, int i) {
    uint32_t in = c.in;
    for (auto& k : cn) if (k.chip == i && (k.sig < 8 || k.sig >= 16)) { if (val >> k.net & 1) in |= 1u << k.sig; else in &= ~(1u << k.sig); }
    c.in = in; c.v->ui_in = in & 255; c.v->uio_in = in >> 16 & 255;
  }
  void settle() {
    for (int it = 0; it < 12; it++) {
      U hi = xd & xv, lo = xd & ~xv;
      for (auto& c : cn) {
        if (c.sig < 8) continue;
        Vdut* v = ch[c.chip].v; bool d, o;
        if (c.sig < 16) { d = true; o = v->uo_out >> (c.sig - 8) & 1; } else { d = v->uio_oe >> (c.sig - 16) & 1; o = v->uio_out >> (c.sig - 16) & 1; }
        if (c.od && o) d = false;
        if (d) (o ? hi : lo) |= 1ull << c.net;
      }
      U f = hi & lo & fmask; if (f & ~fight) nfight++; fight = f;                      // two sides push against each other
      U fl = pull & ~(hi | lo);                                                        // wires held only by their pull-up
      for (U m = fl & ~val; m; m &= m - 1) {                                           // were low: they rise slowly
        int k = __builtin_ctzll(m); if (!rise[k]) continue;
        if (up[k] == 0) { up[k] = t + rise[k]; rising = true; }
        if (t < up[k]) fl &= ~(1ull << k); else up[k] = 0;
      }
      for (U m = lo | hi; m; m &= m - 1) up[__builtin_ctzll(m)] = 0;
      U n = ((hi | fl) & ~lo & ~sm) | (sv & sm);
      if (rising) for (U m = n; m; m &= m - 1) up[__builtin_ctzll(m)] = 0;
      bool chg = n != val;
      if (chg) { U d = (n ^ val) & keep; val = n; if (trace && d) { if (!tr.empty() && tr.back().t == t) tr.back().v = n; else tr.push_back({t, n}); } }
      bool re = false;
      for (size_t i = 0; i < ch.size(); i++) { uint32_t was = ch[i].in; feed(ch[i], (int)i); if (was != ch[i].in) { ch[i].v->eval(); ch[i].out = ch[i].pins(); re = true; } }
      if (!chg && !re) break;
    }
  }
  void apply(Host& h) {                                                                // the next step of a host begins now
    Step s = h.q.front(); h.q.pop_front();
    for (size_t k = 0; k < h.net.size(); k++) { U m = 1ull << h.net[k]; if (s.drive >> k & 1) xd |= m; else xd &= ~m; if (s.value >> k & 1) xv |= m; else xv &= ~m; }
    h.rng = h.rng * 6364136223846793005ull + 1442695040888963407ull; double u = double(h.rng >> 40) / double(1 << 24);
    h.next = t + s.dt + U(double(s.dt) * u * double(slack) / 1000.0);                  // a step may take longer than asked, never less
  }
  void sample(Host& h) { uint32_t g = 0; for (size_t k = 0; k < h.net.size(); k++) g |= uint32_t(val >> h.net[k] & 1) << k; h.got.push_back(g); }
};
extern "C" {
Board* px_new(int seed) { auto* b = new Board; b->cx.threads(1); b->cx.randReset(2); b->cx.randSeed(seed); return b; }
void px_free(Board* b) { Verilated::threadContextp(&b->cx); for (auto& c : b->ch) { c.v->final(); delete c.v; } delete b; }
// Every register starts with a random value. A few clocks before the reset, so that every register sees a real reset edge.
int px_chip(Board* b, U half, U phase, uint32_t in) {
  Chip c; c.v = new Vdut(&b->cx); c.half = half; c.next = b->t + phase + half; c.clk = false; c.in = in;
  c.v->ena = 1; c.v->rst_n = 1; c.v->clk = 0; c.v->ui_in = in & 255; c.v->uio_in = 0;
  for (int i = 0; i < 9; i++) { c.v->clk = i & 1; c.v->eval(); }
  c.v->rst_n = 0; c.v->eval(); c.out = c.pins(); b->ch.push_back(c); return (int)b->ch.size() - 1;
}
void px_reset(Board* b, int chip, int rst_n) { b->ch[chip].v->rst_n = rst_n; b->ch[chip].v->eval(); b->ch[chip].out = b->ch[chip].pins(); b->settle(); }
void px_conn(Board* b, int chip, int sig, int net, int od) { b->cn.push_back({chip, sig, net, od != 0}); }
void px_wires(Board* b, U pull, U keep, U fmask) { b->pull = pull; b->keep = keep; b->fmask = fmask; b->settle(); }
void px_rise(Board* b, int net, U ps) { b->rise[net] = ps; }
void px_slack(Board* b, U permille) { b->slack = permille; }
int px_host(Board* b, const int* nets, int n, uint32_t drive, uint32_t value, U rng) {
  Host h; h.net.assign(nets, nets + n); h.rng = rng | 1;
  for (int k = 0; k < n; k++) { U m = 1ull << nets[k]; if (drive >> k & 1) b->xd |= m; if (value >> k & 1) b->xv |= m; }
  b->ho.push_back(h); b->settle(); return (int)b->ho.size() - 1;
}
void px_play(Board* b, int host, const uint32_t* drive, const uint32_t* value, const U* dt, int n) {
  Host& h = b->ho[host]; h.q.clear(); for (int i = 0; i < n; i++) h.q.push_back({drive[i], value[i], dt[i]});
  h.got.clear(); h.busy = n > 0; if (n) { b->apply(h); b->settle(); }
}
int px_got(Board* b, int host, uint32_t* out) { auto& g = b->ho[host].got; for (size_t i = 0; i < g.size(); i++) out[i] = g[i]; return (int)g.size(); }
void px_spike(Board* b, U t0, U t1, int net) { b->sp.push_back({t0, t1, net, 0}); }
void px_trace(Board* b, int on) { b->trace = on; b->tr.clear(); if (on) b->tr.push_back({b->t, b->val}); }
size_t px_tlen(Board* b) { return b->tr.size(); }
void px_tget(Board* b, U* out) { for (size_t i = 0; i < b->tr.size(); i++) { out[2 * i] = b->tr[i].t; out[2 * i + 1] = b->tr[i].v; } }
U px_time(Board* b) { return b->t; }
U px_nets(Board* b) { return b->val; }
U px_fights(Board* b) { return b->nfight; }
U px_cycles(Board* b) { return b->cycles; }
// run until `until`, or until a host has finished its steps. Returns the number of that host, or -1.
int px_run(Board* b, U until) {
  Verilated::threadContextp(&b->cx);
  while (true) {
    U n = until; bool dirty = false;
    for (auto& c : b->ch) if (c.next < n) n = c.next;
    for (auto& h : b->ho) if (h.busy && h.next < n) n = h.next;
    if (b->rising) { bool any = false; for (int k = 0; k < 64; k++) if (b->up[k]) { any = true; if (b->up[k] < n) n = b->up[k]; } if (any) dirty = true; else b->rising = false; }
    for (auto& s : b->sp) { U e = s.st == 0 ? s.t0 : s.st == 1 ? s.t1 : ~0ull; if (e < n) n = e > b->t ? e : b->t; }
    b->t = n; if (n >= until) return -1;
    for (auto& s : b->sp) {                                                            // noise: the wire has the wrong level for a while, whoever drives it
      U m = 1ull << s.net; if (s.st == 0 && s.t0 <= n) { s.st = 1; b->sm |= m; b->sv = (b->sv & ~m) | (~b->val & m); dirty = true; } else if (s.st == 1 && s.t1 <= n) { s.st = 2; b->sm &= ~m; dirty = true; }
    }
    int done = -1;
    for (size_t i = 0; i < b->ho.size(); i++) { Host& h = b->ho[i]; if (h.busy && h.next == n) { b->sample(h); if (h.q.empty()) { h.busy = false; done = (int)i; } else { b->apply(h); dirty = true; } if (done >= 0) break; } }
    for (auto& c : b->ch) if (c.next == n) { c.clk = !c.clk; c.v->clk = c.clk; c.v->eval(); c.next += c.half; b->cycles += c.clk; uint32_t o = c.pins(); if (o != c.out) { c.out = o; dirty = true; } }
    if (dirty) b->settle();
    if (done >= 0) return done;
  }
}
}
