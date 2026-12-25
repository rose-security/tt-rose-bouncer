// Board simulator: several complete chips (RTL, through their pins only), wires with pull-ups, each chip on its own clock.
// Plain C interface for sim/board.py. SPDX-License-Identifier: Apache-2.0
#include "Vtt_um_rose_security_bouncer.h"
#include "Vtt_um_rose_security_bouncer___024root.h"
#include "verilated.h"
#include <cstdint>
#include <deque>
#include <vector>
typedef Vtt_um_rose_security_bouncer V;
double sc_time_stamp() { return 0; }
struct Conn { int chip, sig, net; };
struct Chip { V* v; uint64_t next, half; bool clk; uint32_t in, out = ~0u; uint32_t pins() const { return v->uo_out | v->uio_out << 8 | v->uio_oe << 16; } };   // in: ui[7:0], uio[23:16]
struct Tr { uint64_t t, v; };
// A bus transceiver (CAN, LIN, K-line): txd = 0 pulls the bus down, rxd shows the bus. Both ways take time.
struct Xcvr { int tx, bus, rx; uint64_t dly; bool pull = false, out = true, l0 = true, l1 = true; std::deque<std::pair<uint64_t, bool>> a, b; };
// A host that works on its own, like a microcontroller with interrupts: look at the queues, fill, collect, repeat.
struct Auto {
  int cs, sck, mosi, miso; uint64_t half, next; std::deque<uint32_t> tx; std::vector<uint32_t> rx; int core = 0;
  std::vector<uint8_t> out, in; size_t bit = 0; int ph = 0, job = 0, txn = 0, rxn = 0;
  void start(int j, uint16_t hdr, std::vector<uint32_t> words, int nread) {
    job = j; out = {uint8_t(hdr >> 8), uint8_t(hdr)}; for (uint32_t w : words) for (int s = 24; s >= 0; s -= 8) out.push_back(uint8_t(w >> s));
    if (nread) out.resize(3 + 4 * nread, 0); in.assign(out.size(), 0); bit = 0; ph = 0;
  }
  void plan() {
    uint16_t a = uint16_t(core << 8);
    if (job == 1) { uint32_t s = in[3] << 24 | in[4] << 16 | in[5] << 8 | in[6]; txn = 8 - (s >> 24 & 15); rxn = s >> 16 & 31; }
    if (job == 3) for (size_t i = 3; i + 1 < in.size(); i += 2) { uint32_t r = in[i] << 8 | in[i + 1]; if (r >> 15) rx.push_back(r); }
    int n = txn < (int)tx.size() ? txn : (int)tx.size();
    if (job == 1 && n > 0) {
      std::vector<uint32_t> w; if (n & 1) { w.push_back(tx.front()); tx.pop_front(); }
      for (int i = 0; i < n / 2; i++) { uint32_t x = tx.front(); tx.pop_front(); w.push_back(1u << 31 | x << 16 | tx.front()); tx.pop_front(); }
      start(2, uint16_t(0x9000 | a | 4), w, 0);
    } else if ((job == 1 || job == 2) && rxn) { start(3, uint16_t(0x1000 | a | 5), {}, (rxn + 1) / 2); rxn = 0; }
    else start(1, uint16_t(0x1000 | a | 6), {}, 1);
  }
};
struct Board {
  VerilatedContext cx; std::vector<Chip> ch; std::vector<Conn> cn; int nets; uint64_t t = 0, pull = ~0ull, xd = 0, xv = 0, val = 0, fight = 0, nfight = 0, sm = 0, sv = 0;       // sm, sv: spikes. These wires have this value, whoever drives them
  uint64_t rise[64] = {0}, up[64] = {0};   // rise time of a released wire, time at which it is up
  std::vector<Xcvr> xc; std::vector<Auto> au; int auon = 0; bool rising = false;       // auon 2: hosts finish what they are doing and start nothing new
  std::vector<Tr> tr; bool trace = true; uint64_t cycles = 0;
  bool settle() {
    bool any = false;
    for (int it = 0; it < 12; it++) {
      uint64_t hi = xd & xv, lo = xd & ~xv;
      for (auto& c : cn) {
        if (c.sig < 8) continue;
        V* v = ch[c.chip].v; bool d, o;
        if (c.sig < 16) { d = true; o = v->uo_out >> (c.sig - 8) & 1; }
        else { d = v->uio_oe >> (c.sig - 16) & 1; o = v->uio_out >> (c.sig - 16) & 1; }
        if (d) (o ? hi : lo) |= 1ull << c.net;
      }
      for (auto& x : xc) { if (x.pull) lo |= 1ull << x.bus; (x.out ? hi : lo) |= 1ull << x.rx; }
      uint64_t f = hi & lo; if (f & ~fight) nfight++; fight = f;
      uint64_t fl = pull & ~(hi | lo);                         // wires held only by their pull-up
      for (uint64_t m = fl & ~val; m; m &= m - 1) {            // were low: they rise slowly
        int k = __builtin_ctzll(m); if (!rise[k]) continue;
        if (up[k] == 0) { up[k] = t + rise[k]; rising = true; }
        if (t < up[k]) fl &= ~(1ull << k); else up[k] = 0;
      }
      for (uint64_t m = lo | hi; m; m &= m - 1) up[__builtin_ctzll(m)] = 0;
      uint64_t n = ((hi | fl) & ~lo & ~sm) | (sv & sm);
      if (rising) for (uint64_t m = n; m; m &= m - 1) up[__builtin_ctzll(m)] = 0;      // it is up, whoever did it
      bool chg = n != val; if (chg) { any = true; val = n; if (trace) { if (!tr.empty() && tr.back().t == t) tr.back().v = n; else tr.push_back({t, n}); } }
      bool re = false;
      for (auto& x : xc) {
        bool p = val >> x.tx & 1, q = val >> x.bus & 1;
        if (p != x.l0) { x.l0 = p; x.a.push_back({t + x.dly, !p}); }
        if (q != x.l1) { x.l1 = q; x.b.push_back({t + x.dly, q}); }
      }
      for (size_t i = 0; i < ch.size(); i++) {
        uint32_t in = ch[i].in;
        for (auto& c : cn) if (c.chip == (int)i && (c.sig < 8 || c.sig >= 16)) { uint32_t b = 1u << (c.sig < 8 ? c.sig : c.sig); if (val >> c.net & 1) in |= b; else in &= ~b; }
        if (in != ch[i].in) { ch[i].in = in; ch[i].v->ui_in = in & 255; ch[i].v->uio_in = in >> 16 & 255; ch[i].v->eval(); ch[i].out = ch[i].pins(); re = true; }
      }
      if (!chg && !re) break;
    }
    return any;
  }
};
extern "C" {
static int seed = 1;
void bs_seed(int s) { seed = s; }
Board* bs_new(int nets) { auto* b = new Board; b->cx.threads(1); b->nets = nets; b->cx.randReset(2); b->cx.randSeed(seed++); return b; }
// Verilator takes chips off the context that was used last. That may be another board, already gone: then this waits for ever on Linux.
void bs_free(Board* b) { Verilated::threadContextp(&b->cx); for (auto& c : b->ch) { c.v->final(); delete c.v; } delete b; }
int bs_chip(Board* b, uint64_t half_ps, uint64_t phase_ps) {
  Chip c; c.v = new V(&b->cx); c.half = half_ps; c.next = b->t + phase_ps + half_ps; c.clk = false; c.in = 1;
  c.v->ena = 1; c.v->rst_n = 1; c.v->clk = 0; c.v->ui_in = 1; c.v->uio_in = 0;
  // Every register starts with a random value. A few clocks bring the reset synchronizer to 1, so that every register then sees a real falling reset edge.
  for (int i = 0; i < 9; i++) { c.v->clk = i & 1; c.v->eval(); }
  c.v->rst_n = 0; c.v->eval();
  b->ch.push_back(c); return (int)b->ch.size() - 1;
}
void bs_reset(Board* b, int chip, int rst_n) { b->ch[chip].v->rst_n = rst_n; b->ch[chip].v->eval(); b->ch[chip].out = b->ch[chip].pins(); b->settle(); }
void bs_conn(Board* b, int chip, int sig, int net) { b->cn.push_back({chip, sig, net}); }
void bs_pull(Board* b, uint64_t mask) { b->pull = mask; }
void bs_rise(Board* b, int net, uint64_t ps) { b->rise[net] = ps; }
void bs_ext(Board* b, uint64_t d, uint64_t v) { b->xd = d; b->xv = v; b->settle(); }
void bs_xcvr(Board* b, int tx, int bus, int rx, uint64_t dly) { Xcvr x; x.tx = tx; x.bus = bus; x.rx = rx; x.dly = dly; b->xc.push_back(x); b->settle(); }
void bs_spike(Board* b, uint64_t m, uint64_t v) { b->sm = m; b->sv = v; b->settle(); }
uint64_t bs_nets(Board* b) { return b->val; }
uint64_t bs_time(Board* b) { return b->t; }
uint64_t bs_fights(Board* b) { return b->nfight; }
uint64_t bs_cycles(Board* b) { return b->cycles; }
// which instructions core 0 of a chip has finished: 8 words "it jumped", 8 words "it went on"
void bs_cov(Board* b, int chip, uint32_t* o) {
  auto* r = b->ch[chip].v->rootp;
#define COV(x) r->tt_um_rose_security_bouncer__DOT__u_cl__DOT__g_core__BRA__0__KET____DOT__u_core__DOT__##x
  for (int i = 0; i < 8; i++) { o[i] = COV(cov_t)[i]; o[8 + i] = COV(cov_n)[i]; }
}
// run until time `until`, or until a net in `watch` changes. Returns 1 if stopped by a change.
int bs_run(Board* b, uint64_t until, uint64_t watch) {
  uint64_t v0 = b->val;
  while (true) {
    uint64_t n = until; bool dirty = false; for (auto& c : b->ch) if (c.next < n) n = c.next;      // dirty: something happened that can change a wire
    if (b->rising) { bool any = false; for (int k = 0; k < b->nets; k++) if (b->up[k]) { any = true; if (b->up[k] < n) n = b->up[k]; } if (any) dirty = true; else b->rising = false; }
    if (b->auon) for (auto& a : b->au) if (a.next < n) n = a.next;
    for (auto& x : b->xc) { if (!x.a.empty() && x.a.front().first < n) n = x.a.front().first; if (!x.b.empty() && x.b.front().first < n) n = x.b.front().first; }
    b->t = n;
    if (n >= until) return 0;
    for (auto& x : b->xc) {
      while (!x.a.empty() && x.a.front().first <= n) { x.pull = x.a.front().second; x.a.pop_front(); dirty = true; }
      while (!x.b.empty() && x.b.front().first <= n) { x.out = x.b.front().second; x.b.pop_front(); dirty = true; }
    }
    if (b->auon) for (auto& a : b->au) if (a.next == n) {
      if (a.ph == 0 && b->auon == 2) { a.next += a.half; continue; }
      dirty = true; a.next += a.half; uint64_t CS = 1ull << a.cs, CK = 1ull << a.sck, MO = 1ull << a.mosi; b->xd |= CS | CK | MO;
      if (a.ph == 0) { b->xv &= ~(CS | CK); a.ph = 1; }                          // select
      else if (a.ph == 1) {                                                    // clock low: next data bit, or the end
        b->xv &= ~CK;
        if (a.bit == 8 * a.out.size()) a.ph = 3;
        else { if (a.out[a.bit / 8] >> (7 - a.bit % 8) & 1) b->xv |= MO; else b->xv &= ~MO; a.ph = 2; }
      } else if (a.ph == 2) { a.in[a.bit / 8] = uint8_t(a.in[a.bit / 8] << 1 | (b->val >> a.miso & 1)); b->xv |= CK; a.bit++; a.ph = 1; }
      else { b->xv |= CS; a.plan(); }
    }
    for (auto& c : b->ch) if (c.next == n) { c.clk = !c.clk; c.v->clk = c.clk; c.v->eval(); c.next += c.half; b->cycles += c.clk; uint32_t o = c.pins(); if (o != c.out) { c.out = o; dirty = true; } }
    if (!dirty) continue;
    b->settle();
    if ((b->val ^ v0) & watch) return 1;
  }
}
// host SPI transfer on nets of one chip (cs, sck, mosi, miso), MSB first. half = half a bit in ps. Other chips keep running.
void bs_spi(Board* b, int cs, int sck, int mosi, int miso, uint64_t half, const uint8_t* tx, uint8_t* rx, int n) {
  uint64_t m = 1ull << cs | 1ull << sck | 1ull << mosi; b->xd |= m; b->xv = (b->xv | 1ull << cs) & ~(1ull << sck);
  b->settle(); b->xv &= ~(1ull << cs); b->settle(); bs_run(b, b->t + half, 0);
  for (int i = 0; i < n * 8; i++) {
    bool o = tx[i / 8] >> (7 - i % 8) & 1; b->xv = o ? b->xv | 1ull << mosi : b->xv & ~(1ull << mosi); b->settle(); bs_run(b, b->t + half, 0);
    bool r = b->val >> miso & 1; if (rx) rx[i / 8] = (uint8_t)(rx[i / 8] << 1 | r);
    b->xv |= 1ull << sck; b->settle(); bs_run(b, b->t + half, 0); b->xv &= ~(1ull << sck); b->settle();
  }
  bs_run(b, b->t + half, 0); b->xv |= 1ull << cs; b->settle(); bs_run(b, b->t + half, 0);
}
// the same on k chips at once, each with its own host: pins = cs, sck, mosi, miso of each; n = its number of bytes
void bs_spin(Board* b, int k, const int* pins, uint64_t half, const uint8_t* tx, uint8_t* rx, const int* n, int stride) {
  int mx = 0; auto M = [&](int c, int s) { return 1ull << pins[4 * c + s]; };
  for (int c = 0; c < k; c++) { b->xd |= M(c, 0) | M(c, 1) | M(c, 2); b->xv &= ~(M(c, 0) | M(c, 1)); if (n[c] > mx) mx = n[c]; }
  b->settle(); bs_run(b, b->t + half, 0);
  for (int i = 0; i <= mx * 8; i++) {
    for (int c = 0; c < k; c++) { if (i < n[c] * 8 && (tx[c * stride + i / 8] >> (7 - i % 8) & 1)) b->xv |= M(c, 2); else b->xv &= ~M(c, 2); }
    b->settle(); bs_run(b, b->t + half, 0);
    for (int c = 0; c < k; c++) {
      if (i == n[c] * 8) b->xv |= M(c, 0);
      if (i < n[c] * 8) { uint8_t& r = rx[c * stride + i / 8]; r = (uint8_t)(r << 1 | (b->val >> pins[4 * c + 3] & 1)); b->xv |= M(c, 1); }
    }
    b->settle(); bs_run(b, b->t + half, 0); for (int c = 0; c < k; c++) b->xv &= ~M(c, 1); b->settle();
  }
  bs_run(b, b->t + half, 0);
}
int bs_auto(Board* b, int cs, int sck, int mosi, int miso, uint64_t half, int core) {
  Auto a; a.cs = cs; a.sck = sck; a.mosi = mosi; a.miso = miso; a.half = half; a.next = b->t + half; a.core = core; a.plan(); b->au.push_back(a); return (int)b->au.size() - 1;
}
void bs_auto_on(Board* b, int on) { b->auon = on; for (auto& a : b->au) if (a.next <= b->t) a.next = b->t + a.half; }
int bs_auto_idle(Board* b, int i) { return b->au[i].ph == 0; }
void bs_auto_send(Board* b, int i, uint32_t w) { b->au[i].tx.push_back(w); }
void bs_auto_drop(Board* b, int i) { b->au[i].tx.clear(); }
int bs_auto_left(Board* b, int i) { return (int)b->au[i].tx.size(); }
int bs_auto_recv(Board* b, int i, uint32_t* out, int max) { auto& r = b->au[i].rx; int n = (int)r.size() < max ? (int)r.size() : max; for (int k = 0; k < n; k++) out[k] = r[k]; r.erase(r.begin(), r.begin() + n); return n; }
size_t bs_tlen(Board* b) { return b->tr.size(); }
void bs_tget(Board* b, uint64_t* out) { for (size_t i = 0; i < b->tr.size(); i++) { out[2 * i] = b->tr[i].t; out[2 * i + 1] = b->tr[i].v; } }
void bs_tclear(Board* b) { b->tr.clear(); b->tr.push_back({b->t, b->val}); }
}
