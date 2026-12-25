// Ethernet tests on the complete chip, through its pins only: RMII PHYs, a 10BASE-T line with jitter, a host on SPI.
// Frames, checksums and rules are judged by the code in this file, never by the chip's own reports.
// usage: eth <test> [seed] [count] [option]     SPDX-License-Identifier: Apache-2.0
#include "Vtt_um_rose_security_bouncer.h"
#include "verilated.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <random>
#include <string>
#include <vector>
using namespace std;
typedef Vtt_um_rose_security_bouncer V; typedef vector<uint8_t> Bytes;
double sc_time_stamp() { return 0; }
static mt19937_64 rg;
static uint32_t rnd(uint32_t n) { return rg() % n; }
static bool chance(int p) { return (int)rnd(100) < p; }
static uint32_t fcs(const uint8_t* p, size_t n) { uint32_t c = ~0u; while (n--) { c ^= *p++; for (int i = 0; i < 8; i++) c = c >> 1 ^ (c & 1 ? 0xEDB88320u : 0); } return ~c; }
static Bytes seal(Bytes b) { uint32_t c = fcs(b.data(), b.size()); for (int i = 0; i < 4; i++) b.push_back(c >> 8 * i); return b; }
static bool sound(const Bytes& b) { if (b.size() < 5) return false; uint32_t c = fcs(b.data(), b.size() - 4); for (int i = 0; i < 4; i++) if (b[b.size() - 4 + i] != uint8_t(c >> 8 * i)) return false; return true; }
static int bad = 0;
static void fail(const string& s) { if (++bad <= 6) printf("FAIL %s\n", s.c_str()); }

// ---- RMII: what a PHY sends to us
struct Di { uint8_t d, v; };
struct Phy {
  deque<Di> q; int crs, d0, d1;                                  // pin numbers: 0-7 = ui, 16 = uio0
  void gap(int n) { while (n--) q.push_back({0, 0}); }
  // pre: number of preamble nibbles (0x5); toggled: how many nibbles at the end come after carrier loss
  void frame(const Bytes& b, int zeros, int pre, int late, int ifg) {
    for (int i = 0; i < zeros; i++) q.push_back({0, 1});
    vector<uint8_t> n(pre, 5); n.push_back(0xD); for (uint8_t x : b) { n.push_back(x & 15); n.push_back(x >> 4); }
    for (size_t i = 0; i < n.size(); i++) { bool t = i + late >= n.size(); q.push_back({uint8_t(n[i] & 3), !t}); q.push_back({uint8_t(n[i] >> 2), 1}); }
    gap(ifg);
  }
};
// ---- RMII: what a PHY and the station behind it receive from us. Nibbles start with TX_EN; the first 0xD starts the frame.
struct Mon {
  bool on = false; vector<uint8_t> di; vector<Bytes> all; vector<uint64_t> t0, t1; uint64_t start = 0; int runt = 0, odd = 0, nosfd = 0;
  void clk(bool en, uint8_t d, uint64_t t) {
    if (en) { if (!on) { on = true; di.clear(); start = t; } di.push_back(d); return; }
    if (!on) return;
    on = false; size_t i = 0, n = di.size() / 2; auto nib = [&](size_t k) { return di[2 * k] | di[2 * k + 1] << 2; };
    while (i < n && nib(i) != 0xD) i++;
    if (i == n) { nosfd++; return; }
    Bytes b; for (i++; i + 1 < n; i += 2) b.push_back(nib(i) | nib(i + 1) << 4);
    if (di.size() & 1) odd++;
    all.push_back(b); t0.push_back(start); t1.push_back(t);
  }
};
struct Line {                                                    // 10BASE-T: a list of times (ps) at which the level changes
  deque<uint64_t> e; bool lv = false; uint64_t busy = 0;
  bool at(uint64_t t) { while (!e.empty() && e.front() <= t) { lv = !lv; e.pop_front(); } return lv; }
  // idle level before and after, jitter of every edge +/- jit ps, bit time in ps
  void frame(const Bytes& b, uint64_t t, double bit, double jit, int pre, bool endlv, int junk = 0) {   // junk: so many bits of the preamble are garbage, as after a real wake-up of the line
    vector<bool> h; auto put = [&](int x) { h.push_back(!x); h.push_back(x); };
    for (int i = 0; i < pre; i++) put(i < junk ? rnd(2) : ~i & 1);                    // pre is even: 1 0 1 0 ...
    for (int i : {1, 0, 1, 0, 1, 0, 1, 1}) put(i);
    for (uint8_t x : b) for (int i = 0; i < 8; i++) put(x >> i & 1);
    for (int i = 0; i < 6; i++) h.push_back(true);
    bool l = e.empty() ? lv : (e.size() & 1) ^ lv; uniform_real_distribution<double> u(-jit, jit); uint64_t lastt = t;
    for (size_t i = 0; i < h.size(); i++) if (h[i] != l) { l = h[i]; uint64_t x = t + uint64_t(max(0.0, i * bit / 2 + (i ? u(rg) : 0))); if (x <= lastt) x = lastt + 1; e.push_back(x); lastt = x; }
    uint64_t z = t + uint64_t(h.size() * bit / 2); if (l != endlv) e.push_back(max(z, lastt + 1)); busy = z;
  }
  void pulse(uint64_t t) { bool l = e.empty() ? lv : (e.size() & 1) ^ lv; if (!l) { e.push_back(t); e.push_back(t + 100000); } else { e.push_back(t); e.push_back(t + 50000); } busy = t + 100000; }
};

struct Chip {
  VerilatedContext cx; V* v; uint64_t t = 0, cyc = 0; double per; uint8_t ui = 1, uio = 0; Phy px, py; Mon mx, my; Line ln; bool man = false, swap = false; int skew = 0;   // skew 1: the PHY's data changes 14 ns after the clock
  vector<pair<uint64_t, uint8_t>> wire;                          // 10BASE-T output: {p, m} changes
  uint8_t pm = 0; bool rec = false;
  Chip(double mhz, uint64_t seed) : per(1e6 / mhz) {
    cx.threads(1); cx.randReset(2); cx.randSeed(int(seed & 0x7FFFFFFF)); v = new V(&cx); px = Phy{{}, 5, 3, 4}; py = Phy{{}, 16, 6, 7};
    v->ena = 1; v->rst_n = 1; v->clk = 0; v->ui_in = 1; v->uio_in = 0; for (int i = 0; i < 9; i++) { v->clk = i & 1; v->eval(); }
    v->rst_n = 0; v->eval(); run(3); v->rst_n = 1; run(8);
  }
  ~Chip() { Verilated::threadContextp(&cx); v->final(); delete v; }
  void pin(int p, bool b) { if (p < 8) ui = b ? ui | 1 << p : ui & ~(1 << p); else uio = b ? uio | 1 << (p - 16) : uio & ~(1 << (p - 16)); }
  void phy(Phy& p) { Di x = {0, 0}; if (!p.q.empty()) { x = p.q.front(); p.q.pop_front(); } pin(p.d0, x.d & 1); pin(p.d1, x.d >> 1); pin(p.crs, x.v); }
  void ev() { v->ui_in = ui; v->uio_in = uio; v->eval(); }
  void step() {
    t = uint64_t(cyc * per); if (man) pin(7, ln.at(t) ^ swap); ev(); v->clk = 1; v->eval(); cyc++;
    if (cyc > 25000000) { printf("FAIL: a wait never ends\n"); exit(1); }
    uint8_t o = v->uo_out;
    if (man) { if (rec && (o >> 2 & 3) != pm) { pm = o >> 2 & 3; wire.push_back({t, pm}); } }
    else { mx.clk(o >> 4 & 1, o >> 2 & 3, cyc); my.clk(o >> 7 & 1, o >> 5 & 3, cyc); if (!skew) { phy(px); phy(py); } }
    ev(); if (man) { pin(7, ln.at(t + uint64_t(per / 2)) ^ swap); ev(); }
    v->clk = 0; v->eval(); if (!man && skew) { phy(px); phy(py); ev(); }
  }
  void run(uint64_t n) { while (n--) step(); }
  // host, 1/8 of the clock
  Bytes spi(const Bytes& o) {
    Bytes r(o.size(), 0); pin(0, 0); run(4);
    for (size_t i = 0; i < 8 * o.size(); i++) { pin(2, o[i / 8] >> (7 - i % 8) & 1); run(4); r[i / 8] = r[i / 8] << 1 | (v->uo_out & 1); pin(1, 1); run(4); pin(1, 0); }
    run(4); pin(0, 1); run(6); return r;
  }
  void wr(int sp, int a, const vector<uint32_t>& w) { Bytes o = {uint8_t(0x80 | sp << 4 | a >> 8), uint8_t(a)}; for (uint32_t x : w) for (int s = 24; s >= 0; s -= 8) o.push_back(x >> s); spi(o); }
  vector<uint32_t> rd(int sp, int a, int n) { Bytes o = {uint8_t(sp << 4 | a >> 8), uint8_t(a)}; o.resize(3 + 4 * n, 0); o = spi(o); vector<uint32_t> w; for (int i = 0; i < n; i++) w.push_back(o[3 + 4 * i] << 24 | o[4 + 4 * i] << 16 | o[5 + 4 * i] << 8 | o[6 + 4 * i]); return w; }
  uint32_t rd1(int sp, int a) { return rd(sp, a, 1)[0]; }
  // frames
  int half = 0; uint32_t last = 0;                               // last: the word that started the last frame
  void send(const Bytes& b) { half ^= 512; int a = half + rnd(513 - (b.size() + 3) / 4); vector<uint32_t> w((b.size() + 3) / 4, 0); for (size_t i = 0; i < b.size(); i++) w[i / 4] |= b[i] << (24 - 8 * (i % 4)); wr(0, a, w); while (rd1(3, 3) & 1) {} wr(3, 3, {last = uint32_t(b.size() << 16 | a)}); }
  struct Got { Bytes b; uint32_t h; };
  bool fetch(Got& g, int base, int last) {                         // the oldest frame in the ring
    uint32_t p = rd1(3, 2); int hp = p >> 16 & 1023, rp = p & 1023; if (hp == rp) return false;
    g.h = rd1(0, rp); int n = g.h & 2047, k = (n + 3) / 4, a = rp == last ? base : rp + 1; vector<uint32_t> w;
    while (k) { int c = min(k, last + 1 - a); auto x = rd(0, a, c); w.insert(w.end(), x.begin(), x.end()); k -= c; a = a + c > last ? base : a + c; }
    g.b.resize(n); for (int i = 0; i < n; i++) g.b[i] = w[i / 4] >> (24 - 8 * (i % 4)); wr(3, 2, {uint32_t(a)}); return true;
  }
};
static Bytes rbytes(int n) { Bytes b(n); int k = rnd(4); for (auto& x : b) x = k == 0 ? rnd(256) : k == 1 ? 0 : k == 2 ? 255 : rnd(2) ? 0x55 : 0xD5; return b; }
static int rlen() { return chance(50) ? 60 : chance(80) ? 60 + rnd(100) : 60 + rnd(1455); }
static void phyframe(Phy& p, const Bytes& b) { p.frame(b, rnd(12), 9 + 2 * rnd(4), chance(50) ? 0 : rnd(12), 40 + rnd(60)); }
enum { RMII = 1, MAN = 2, RX = 4, FW = 8, KEEP = 16, NEG = 32, SELY = 64, NLP = 128, INV = 256 };

static void rmii_tx(int seed, int n) {
  Chip c(50, seed); c.wr(3, 0, {RMII}); c.run(4); c.mx = Mon(); vector<Bytes> want; uint64_t bytes = 0;      // before the setup TX_EN is high: the PHY must still be in reset
  for (int i = 0; i < n; i++) { Bytes b = rbytes(i < 8 ? 57 + i : i == 8 ? 1514 : rlen()); want.push_back(seal(b)); bytes += b.size() + 4; c.send(b); }
  c.run(8000); if (c.mx.all != want) fail("rmii_tx: the PHY saw other frames");
  for (size_t i = 1; i < c.mx.t0.size(); i++) if (c.mx.t0[i] - c.mx.t1[i - 1] < 48) fail("rmii_tx: gap too short");
  if (c.mx.odd || c.mx.nosfd) fail("rmii_tx: half nibbles"); if (c.rd1(3, 3) & 2) fail("rmii_tx: underrun");
  printf("rmii_tx: %d frames, %llu bytes, %d problems\n", n, (unsigned long long)bytes, bad);
}
static void rmii_rx(int seed, int n, int skew) {
  Chip c(50, seed); c.skew = skew; int port = seed & 1, base = rnd(200), last = base + 420 + rnd(1024 - base - 420); Phy& p = port ? c.py : c.px;
  c.wr(3, 1, {uint32_t(last << 16 | base)}); c.wr(3, 0, {uint32_t(RMII | RX | (port ? SELY : 0) | (skew ? NEG : 0))}); c.run(20);
  deque<Bytes> sent; int got = 0, crc = 0, lost = 0, k = 0;
  while (k < n || !p.q.empty()) {
    int burst = k < n ? 1 + rnd(4) : 0;
    while (burst-- && k < n) { bool big = chance(4); Bytes b = seal(rbytes(big ? 2040 + rnd(12) : rlen())); if (b.size() > 2047) crc++;   // the header has 11 bits for the length
      else if (chance(15)) { b[rnd(b.size())] ^= 1 << rnd(8); crc++; } else sent.push_back(b); phyframe(p, b); k++; }
    if (chance(30)) { c.run(rnd(3000)); }
    Chip::Got g; while (c.fetch(g, base, last)) {
      while (!sent.empty() && sent.front() != g.b) { sent.pop_front(); lost++; }
      if (sent.empty()) { fail("rmii_rx: a frame nobody sent"); return; }
      sent.pop_front(); got++; if ((g.h >> 11) != (3u << 19) + (port ? 1u << 17 : 0)) fail("rmii_rx: header " + to_string(g.h));
    }
  }
  c.run(3000); Chip::Got g; while (c.fetch(g, base, last)) { while (!sent.empty() && sent.front() != g.b) { sent.pop_front(); lost++; } if (sent.empty()) { fail("rmii_rx: a frame nobody sent"); return; } sent.pop_front(); got++; }
  lost += sent.size(); uint32_t cn = c.rd1(3, 4); int good = cn >> 24, drop = cn >> 16 & 255;
  if (good != min(got, 255) || drop != min(crc + lost, 255)) fail("rmii_rx: counters " + to_string(good) + " " + to_string(drop) + " want " + to_string(got) + " " + to_string(crc + lost));
  printf("rmii_rx: %d frames, %d read back, %d with a wrong checksum or too long dropped, %d lost because the memory was full, %d problems\n", n, got, crc, lost, bad);
}
static void duplex(int seed, int n) {
  Chip c(50, seed); c.wr(3, 1, {uint32_t(511 << 16 | 0)}); c.wr(3, 0, {RMII | RX}); c.run(20); vector<Bytes> out, in, back;
  for (int i = 0; i < n; i++) {
    Bytes a = seal(rbytes(rlen())), b = rbytes(rlen()); in.push_back(a); out.push_back(seal(b));
    vector<uint32_t> w((b.size() + 3) / 4, 0); for (size_t j = 0; j < b.size(); j++) w[j / 4] |= b[j] << (24 - 8 * (j % 4));
    int at = 512 + rnd(512 - w.size() + 1); while (c.rd1(3, 3) & 1) {} c.wr(0, at, w);
    phyframe(c.px, a); c.wr(3, 3, {uint32_t(b.size() << 16 | at)}); Chip::Got g; while (!c.fetch(g, 0, 511)) {} back.push_back(g.b);
  }
  c.run(8000); if (c.mx.all != out) fail("duplex: sent frames"); if (back != in) fail("duplex: received frames");
  printf("duplex: %d frames each way at the same time, %d problems\n", n, bad);
}
struct Rule { int off; bool deny; uint8_t mask, val; bool xy, yx; };
static bool judge(const vector<Rule>& rs, const Bytes& b, bool xy) {     // may this frame pass?
  for (int o = 0; o < (int)b.size() && o <= 58; o++) { bool any = false, hit = false; for (auto& r : rs) if (r.off == o && (xy ? r.xy : r.yx)) { bool h = !((b[o] ^ r.val) & r.mask); if (r.deny) { if (h) return false; } else { any = true; hit |= h; } } if (any && !hit) return false; }
  return true;
}
static uint64_t lat_max = 0;
static void firewall(int seed, int n) {
  Chip c(50, seed); int pass = 0, stop = 0, tricks = 0;
  for (int round = 0; round * 40 < n; round++) {
    c.wr(3, 0, {RMII}); vector<Rule> rs; vector<uint32_t> win(1, 0);
    for (int g = 0; g < 4; g++) {
      int base = rnd(chance(50) ? 20 : 59), dir = chance(70) ? 3 : rnd(4); win[0] |= (base | dir << 6) << 8 * g; vector<uint32_t> w;
      for (int r = 0; r < 4; r++) {
        bool en = chance(40), deny = chance(60); int tag = rnd(16); uint8_t m = chance(60) ? 255 : rnd(256), x = rnd(256); if (!deny) m &= rnd(256);
        w.push_back(en << 21 | deny << 20 | tag << 16 | m << 8 | x); if (en && base + tag <= 58) rs.push_back({base + tag, deny, m, x, bool(dir & 1), bool(dir & 2)});
      }
      c.wr(1, g << 8 | 8, w);
    }
    int sel = rnd(2), base = 0, last = 1023; c.wr(3, 5, win); c.wr(3, 4, {0}); c.wr(3, 1, {uint32_t(last << 16 | base)}); c.wr(3, 0, {uint32_t(RMII | RX | FW | (sel ? SELY : 0))}); c.run(20); c.mx.all.clear(); c.my.all.clear(); c.mx.t0.clear(); c.my.t0.clear();
    vector<Bytes> wx, wy, seen; uint32_t kill[2] = {0, 0}; int kk = 0;
    for (int i = 0; i < 40; i++) for (int d = 0; d < 2; d++) {
      Bytes b = rbytes(chance(90) ? 60 + rnd(12) : 60 + rnd(900));
      for (auto& r : rs) if (chance(r.deny ? 12 : 90) && (d ? r.yx : r.xy)) b[r.off] = (b[r.off] & ~r.mask) | (r.val & r.mask);   // near misses and hits
      b = seal(b); Phy& p = d ? c.py : c.px; bool ok = judge(rs, b, !d); phyframe(p, b); (ok ? pass : stop)++; if (!ok) kill[d]++; else (d ? wx : wy).push_back(b);
      if (d == sel && ++kk <= 8) seen.push_back(b);
    }
    while (!c.px.q.empty() || !c.py.q.empty()) c.run(50);
    c.run(200);
    for (int d = 0; d < 2; d++) {                                    // what the stations on the other side accept
      Mon& m = d ? c.mx : c.my; vector<Bytes> acc; for (auto& b : m.all) if (b.size() >= 64 && sound(b)) acc.push_back(b); else if (b.size() >= 64) fail("firewall: a stopped frame is 64 bytes or longer");
      if (acc != (d ? wx : wy)) fail("firewall: seed " + to_string(seed) + " round " + to_string(round) + (d ? " Y to X: " : " X to Y: ") + to_string(acc.size()) + " frames accepted, " + to_string((d ? wx : wy).size()) + " allowed");
    }
    uint32_t cn = c.rd1(3, 4); if ((cn >> 8 & 255) != kill[0] || (cn & 255) != kill[1]) fail("firewall: counters");
    // the memory keeps the frames of one side, also the stopped ones, whole
    Chip::Got g; for (auto& b : seen) { if (!c.fetch(g, base, last) || g.b != b || (g.h >> 29 & 1) == judge(rs, b, !sel)) { fail("firewall: the recorded frame differs"); break; } }
  }
  printf("firewall: %d frames, %d passed, %d stopped, %d problems\n", pass + stop, pass, stop, bad);
}
// A sender that tries to fool the firewall: odd preambles, frame starts at a shifted place, frames that hold frames
static void tricks(int seed, int n) {
  Chip c(50, seed); vector<uint32_t> w = {1u << 21 | 12 << 16 | 0xFF00 | 0x08, 1u << 21 | 13 << 16 | 0xFF00 | 0x00, 0, 0}; c.wr(1, 8, w); c.wr(1, 0x108, {0, 0, 0, 0}); c.wr(1, 0x208, {0, 0, 0, 0}); c.wr(1, 0x308, {0, 0, 0, 0}); c.wr(3, 5, {0xC0});
  c.wr(3, 0, {RMII | FW}); c.run(20); int acc = 0, good = 0;                      // only EtherType 0x0800 may pass
  for (int i = 0; i < n; i++) {
    vector<uint8_t> d; Bytes evil = rbytes(60 + rnd(20)); evil[12] = 0x86; evil[13] = 0xDD; evil = seal(evil); Bytes nice = rbytes(60 + rnd(40)); nice[12] = 8; nice[13] = 0;
    auto put = [&](const Bytes& b) { for (uint8_t x : b) for (int k = 0; k < 8; k += 2) d.push_back(x >> k & 3); };
    int pre = rnd(40); for (int k = 0; k < pre; k++) d.push_back(1);
    int kind = rnd(6);
    if (kind == 0) d.push_back(3);                                            // a start at a place that depends on pre
    else if (kind == 1) for (int k = rnd(12); k > 0; k--) d.push_back(rnd(4));       // noise in the preamble
    else if (kind == 2) { d.push_back(3); for (int k = rnd(4); k > 0; k--) d.push_back(1); }
    if (kind == 3) { d.push_back(3); put(nice); }                                // the evil frame hides behind a good beginning
    if (kind == 4) { d.push_back(3); put(Bytes{0x55, 0x55, 0x55, 0xD5}); }
    if (kind == 5) { d.push_back(3); put(Bytes(nice.begin(), nice.begin() + 14 + rnd(30))); }
    for (int k = rnd(6); k > 0; k--) d.push_back(1); d.push_back(3); put(evil);
    for (int k = rnd(4); k > 0; k--) c.px.q.push_back({0, 1});
    for (uint8_t x : d) c.px.q.push_back({x, 1}); c.px.gap(48 + rnd(9));
    if (i % 10 == 9) { Bytes b = seal(nice); phyframe(c.px, b); good++; }
    while (!c.px.q.empty()) c.run(20);
  }
  c.run(100); for (auto& b : c.my.all) if (b.size() >= 64 && sound(b)) { acc++; if (b[12] != 8 || b[13] != 0) fail("tricks: a forbidden frame was accepted on the other side"); }
  if (acc < good) fail("tricks: good frames were lost");
  printf("tricks: %d attacks, %d good frames in between all passed, %d problems\n", n, good, bad);
}
static void latency() {
  Chip c(50, 1); c.wr(3, 0, {RMII | FW}); c.run(20); Bytes b = seal(rbytes(60)); c.px.frame(b, 0, 15, 0, 60); uint64_t t = c.cyc; c.run(500);
  printf("latency: a frame comes out %llu clocks (%llu ns at 50 MHz) after it goes in\n", (unsigned long long)(c.my.t0[0] - t - 1), (unsigned long long)(c.my.t0[0] - t - 1) * 20);
}
static void man_rx(int seed, int n, double jit, bool quiet = false) {     // jit in ns
  for (double mhz : {60.0}) {
    Chip c(mhz * (1 + (int(rnd(201)) - 100) * 1e-6), seed); c.man = true; c.ln.lv = rnd(2); bool inv = c.swap = chance(30);        // swap: the two wires of the pair are crossed
    int base = 0, last = 1023; int half = 3; uint32_t rate = lround(4096 * 10 / mhz);
    c.wr(3, 7, {uint32_t(half << 12 | rate)}); c.wr(3, 1, {uint32_t(last << 16 | base)}); c.wr(3, 0, {uint32_t(MAN | RX | (inv ? INV : 0))}); int lost = 0, wrong = 0;
    for (int i = 0; i < n; i++) {
      Bytes b = seal(rbytes(chance(5) ? 1514 : rlen() % 300 + 60)); uint64_t t = uint64_t(c.cyc * c.per) + 200000 + rnd(100000); if (chance(20)) { c.ln.pulse(t); t += 2000000; }
      Line tmp; c.ln.frame(b, t, 1e5 * (1 + (int(rnd(201)) - 100) * 1e-6), jit * 1000, 56 - 8 * rnd(4), rnd(2), chance(30) ? 1 + rnd(8) : 0);
      while (uint64_t(c.cyc * c.per) < c.ln.busy + 1000000) c.run(200);
      Chip::Got g; if (!c.fetch(g, base, last)) lost++; else if (g.b != b) wrong++;
    }
    if (!quiet) { if (lost || wrong) fail("man_rx"); printf("man_rx: %d frames, edges off by up to %.1f ns: %d lost, %d wrong\n", n, jit, lost, wrong); }
    else printf("  +/-%4.1f ns: %d of %d lost, %d wrong\n", jit, lost, n, wrong);
  }
}
static void man_tx(int seed, int n) {
  Chip c(60, seed); c.man = true; c.rec = true; c.wr(3, 7, {3 << 12 | 683}); c.wr(3, 0, {MAN | NLP}); vector<Bytes> want;
  for (int i = 0; i < n; i++) { Bytes b = rbytes(rlen()); want.push_back(seal(b)); c.send(b); }
  // then a host that asks for the same frame again and again, without looking whether the sender is busy
  while (c.rd1(3, 3) & 1) {} Bytes again = rbytes(60); c.send(again); for (uint64_t end = c.cyc + 60000; c.cyc < end;) { c.run(rnd(150)); c.wr(3, 3, {c.last}); }
  while (c.rd1(3, 3) & 1) {} c.run(200);
  // decode the wires: level p while p != m; every half bit is 50 ns
  vector<Bytes> got; auto& w = c.wire; size_t i = 0; uint64_t end = 0;
  while (i < w.size()) {
    if (w[i].second == 0) { i++; continue; }
    if (got.size() && w[i].first - end < 9600000 - 400000) fail("man_tx: gap too short");
    vector<int> h; size_t k = i; while (k + 1 < w.size() && w[k].second) { if (w[k].second == 3) fail("man_tx: both wires high"); double x = (w[k + 1].first - w[k].first) / 50000.0; int m = lround(x); if (fabs(x - m) > 0.01) fail("man_tx: edge at the wrong time"); while (m--) h.push_back(w[k].second & 1); k++; }
    end = w[k].first; i = k + 1; if (h.size() < 20) continue;
    int tail = 0; while (tail < (int)h.size() && h[h.size() - 1 - tail]) tail++;
    if (tail < 6 || tail > 7) fail("man_tx: end of frame is " + to_string(tail) + " half bits high");
    h.resize(h.size() - 6); vector<int> b; for (size_t j = 0; j + 1 < h.size(); j += 2) { if (h[j] == h[j + 1]) fail("man_tx: no edge in the middle of a bit"); b.push_back(h[j + 1]); }
    size_t s = 0; while (s + 1 < b.size() && !(b[s] && b[s + 1])) s++; if (s != 62) fail("man_tx: preamble of " + to_string(s + 2) + " bits");
    Bytes f; for (s += 2; s + 7 < b.size(); s += 8) { int x = 0; for (int j = 0; j < 8; j++) x |= b[s + j] << j; f.push_back(x); } got.push_back(f);
  }
  if (got.size() < want.size() + 10) fail("man_tx: too few repeated frames"); while (want.size() < got.size()) want.push_back(seal(again));
  if (got != want) fail("man_tx: the wire carries other frames");
  w.clear(); c.run(60000 * 40); int np = 0; uint64_t lastp = 0; for (size_t k = 0; k + 1 < w.size(); k++) if (w[k].second == 1) { if (fabs(double(w[k + 1].first) - w[k].first - 100000) > 100) fail("man_tx: link pulse width"); if (np && (w[k].first - lastp < 8000000000ull || w[k].first - lastp > 24000000000ull)) fail("man_tx: link pulse distance"); lastp = w[k].first; np++; }
  if (np < 2) fail("man_tx: no link pulses"); printf("man_tx: %d frames, %d link pulses in 40 ms, %d problems\n", n, np, bad);
}
static uint32_t rev32(uint32_t x) { return x << 24 | (x & 0xFF00) << 8 | (x >> 8 & 0xFF00) | x >> 24; }
static bool shape(const vector<uint32_t>& w) {                     // the rules of section 12, written a second time
  int n = w.size(); if (!n) return false;
  for (int i = 0; i < n; i++) {
    uint32_t x = w[i], op = x >> 28, tg = x >> 9 & 255, lp = x >> 18 & 3; if (op >= 12) return false;
    if (((op == 1 || op == 2) && (lp == 1 || lp == 2)) || op == 8 || op == 9) if ((int)tg >= n) return false;
    if (op == 5 && (i + 3 >= n || (x >> 24 & 3) == (x >> 19 & 3))) return false;
  }
  uint32_t z = w[n - 1]; return (z >> 28 == 8 && !(z >> 23 & 31)) || (z >> 28 == 0 && (z & 1));
}
static void guard(int seed, int n) {
  Chip c(60, seed); c.wr(3, 6, {1u << 31}); int yes = 0, no = 0; uint32_t runm = 0; while (c.rd1(3, 6) & 256) {}
  auto pass = [&]() { return c.rd1(3, 6) & 15; };
  for (int i = 0; i < n; i++) {
    int k = rnd(4), len = 1 + rnd(chance(80) ? 12 : 255); vector<uint32_t> w; runm &= ~(1u << k); c.wr(2, 0, {runm});
    for (int j = 0; j < len; j++) { uint32_t op = chance(97) ? rnd(12) : rnd(16), x = (uint32_t)rg() & 0x0FFFFFFF; if (chance(96)) x = (x & ~(255u << 9)) | rnd(len) << 9; if (op == 5 && chance(90)) x = (x & ~(3u << 19)) | ((x >> 24) + 1 & 3) << 19; if (op == 0) x &= ~1u; if ((op == 1 || op == 2) && chance(15)) x |= 3u << 18 | rnd(256) << 9; w.push_back(op << 28 | x); }
    if (chance(90)) w[len - 1] = chance(50) ? 8u << 28 | rnd(len) << 9 : 1;
    Bytes b; for (uint32_t x : w) for (int s = 24; s >= 0; s -= 8) b.push_back(x >> s); auto img = w; img.push_back(rev32(fcs(b.data(), b.size()))); bool ok = shape(w);
    if (chance(15)) { img[rnd(len + 1)] ^= 1u << rnd(32); ok = false; }
    c.wr(0, k << 8, img); if (pass() >> k & 1) fail("guard: passed before the check");
    c.wr(3, 6, {uint32_t(k << 8 | len)}); bool touch = chance(10); if (touch) { c.wr(0, k << 8 | 255, {0}); ok = false; }
    while (c.rd1(3, 6) & 256) {} if ((pass() >> k & 1) != ok) fail("guard: seed " + to_string(seed) + " program " + to_string(i) + (ok ? " refused" : " accepted"));
    c.wr(2, 0, {runm | 1u << k}); uint32_t r = c.rd1(2, 0), f = c.rd1(3, 6) >> 4 & 15; if ((r >> k & 1) != ok || (f >> k & 1) == ok) fail("guard: start"); runm = r; (ok ? yes : no)++;
    if (chance(20)) { runm &= ~(1u << k); c.wr(2, 0, {runm}); c.wr(0, k << 8 | rnd(256), {0}); c.wr(2, 0, {runm | 1u << k}); if (c.rd1(2, 0) >> k & 1) fail("guard: started after a change"); }
  }
  // a long good program: somebody writes into its memory, or into another core's, while the check runs; or another check is asked for
  c.wr(2, 0, {0});
  for (int i = 0; i < 12; i++) {
    int k = rnd(4), len = 200 + rnd(50), what = i % 4; vector<uint32_t> w; for (int j = 0; j < len - 1; j++) w.push_back(10u << 28 | (rg() & 0x0FFFFFFF)); w.push_back(8u << 28);
    Bytes b; for (uint32_t x : w) for (int s = 24; s >= 0; s -= 8) b.push_back(x >> s); w.push_back(rev32(fcs(b.data(), b.size()))); c.wr(0, k << 8, w);
    c.wr(3, 6, {uint32_t(k << 8 | len)}); if (!(c.rd1(3, 6) & 256)) fail("guard: the check is already over");
    if (what == 1) { int a = rnd(len); c.wr(0, k << 8 | a, {w[a]}); }                                  // the same word again: still a write
    if (what == 2) c.wr(0, ((k + 1) & 3) << 8 | rnd(256), {0});
    if (what == 3) c.wr(3, 6, {uint32_t(((k + 1) & 3) << 8 | 1)});                                       // ignored: the checker is busy
    if (!(c.rd1(3, 6) & 256)) fail("guard: the check is already over"); while (c.rd1(3, 6) & 256) {}
    if ((pass() >> k & 1) != (what != 1)) fail("guard: a write during the check, case " + to_string(what));
  }
  // asking for a check of 0 words arms the guard or clears `refused`, and leaves what was checked alone
  { vector<uint32_t> w{8u << 28}; Bytes b{0x80, 0, 0, 0}; w.push_back(rev32(fcs(b.data(), b.size()))); for (int k = 0; k < 4; k++) { c.wr(0, k << 8, w); c.wr(3, 6, {uint32_t(k << 8 | 1)}); while (c.rd1(3, 6) & 256) {} } }
  if (pass() != 15) fail("guard: four good programs"); c.wr(3, 6, {1u << 31}); if (pass() != 15) fail("guard: arming again forgets a check"); c.wr(3, 6, {3u << 8}); if (pass() != 15) fail("guard: 0 words forgets a check");
  // a write into a core that was checked, at any moment around a start: the core never runs with a changed program
  for (int i = 0; i < 4; i++) { c.wr(0, i << 8 | 9, {1}); if (pass() != (15 & ~((2 << i) - 1))) fail("guard: a write into core " + to_string(i)); }
  printf("guard: %d programs, %d started, %d refused, %d problems\n", n, yes, no, bad);
}
// A received frame is written into a program that was checked, while the host starts this program: every distance between the two, clock by clock.
// Either the core starts and its memory stays as it was, or the start is refused.
static void race(int seed) {
  Chip c(60, seed); c.wr(3, 6, {1u << 31}); while (c.rd1(3, 6) & 256) {} int yes = 0, no = 0;
  for (int d = 280; d < 420; d++) {
    int k = rnd(4), len = 20; vector<uint32_t> w; for (int j = 0; j < len - 1; j++) w.push_back(10u << 28 | (rg() & 0x0FFFFFFF)); w.push_back(8u << 28);
    Bytes b; for (uint32_t x : w) for (int s = 24; s >= 0; s -= 8) b.push_back(x >> s); w.push_back(rev32(fcs(b.data(), b.size())));
    c.wr(2, 0, {0}); c.wr(0, k << 8, w); c.wr(3, 6, {uint32_t(k << 8 | len)}); while (c.rd1(3, 6) & 256) {} if (!(c.rd1(3, 6) >> k & 1)) fail("race: a good program was refused");
    c.wr(3, 1, {uint32_t((k << 8 | 30) << 16 | k << 8)}); c.wr(3, 0, {uint32_t(RMII | RX | KEEP)}); c.run(20);
    c.px.gap(d); c.px.frame(seal(rbytes(60)), 0, 15, 0, 60); c.wr(2, 0, {1u << k});
    bool on = c.rd1(2, 0) >> k & 1, ref = c.rd1(3, 6) >> (4 + k) & 1; while (!c.px.q.empty()) c.step(); c.run(40); c.wr(3, 0, {0}); c.wr(2, 0, {0});
    bool same = c.rd(0, k << 8, len) == vector<uint32_t>(w.begin(), w.begin() + len);
    if (on && !same) fail("race: distance " + to_string(d) + ", core " + to_string(k) + " runs a changed program"); if (on == ref) fail("race: distance " + to_string(d) + ", started and refused do not fit"); (on ? yes : no)++;
  }
  if (!yes || !no) fail("race: the two never met"); printf("race: %d started, %d refused, %d problems\n", yes, no, bad);
}
static void eq(const char* what, uint32_t got, uint32_t want) { if (got != want) { char b[160]; snprintf(b, 160, "regs: %s is %08x, want %08x", what, got, want); fail(b); } }
static void regs(int seed) {
  Chip c(50, seed); const uint32_t mask[8] = {0x1FF, 0x3FF03FF, 0x3FF, 0, 0, 0xFFFFFFFF, 0, 0xFFFF};
  auto irq = [&]() { c.run(3); return uint32_t(c.v->uo_out >> 1 & 1); }; auto idle = [&]() { while (c.rd1(3, 3) & 1) {} };
  for (int a = 0; a < 16; a++) eq("reset value", c.rd1(3, a), a == 7 ? 0x32AB : 0);
  for (int i = 0; i < 40; i++) { int a = i % 8; if (!mask[a]) continue; uint32_t x = rg(); if (a == 0) x &= ~3u; c.wr(3, a, {x}); eq("read back", c.rd1(3, a) & (a == 2 ? 0x3FF : ~0u), x & mask[a]); if (a == 1) eq("read pointer after a new ring", c.rd1(3, 2), (x & 0x3FF) * 0x10001u); }
  c.wr(3, 5, {0}); c.wr(3, 7, {0x32AB}); eq("space 1 beside it", c.rd1(1, 7), 0); eq("ID", c.rd1(2, 2), 0x424E4331);
  // receive: the interrupt, the header with and without a good checksum, the counters
  c.wr(3, 1, {uint32_t(300 << 16 | 40)}); c.wr(3, 4, {0}); eq("irq before", irq(), 0);
  for (int port = 0; port < 2; port++) {
    c.wr(3, 0, {uint32_t(RMII | RX | KEEP | (port ? SELY : 0))}); c.run(20); Phy& p = port ? c.py : c.px;
    Bytes a = seal(rbytes(61)), b = seal(rbytes(63)); b[7] ^= 4; Chip::Got g;
    phyframe(p, a); while (!p.q.empty()) c.step(); c.run(30); eq("irq with a frame", irq(), 1);
    if (!c.fetch(g, 40, 300) || g.b != a) fail("regs: good frame"); eq("header", g.h, 0xC0000000u | port << 28 | 65); eq("irq after reading", irq(), 0);
    phyframe(p, b); while (!p.q.empty()) c.step(); c.run(30); if (!c.fetch(g, 40, 300) || g.b != b) fail("regs: bad frame that is kept"); eq("header", g.h, 0x80000000u | port << 28 | 67);
    c.wr(3, 0, {uint32_t(RMII | RX | (port ? SELY : 0))}); phyframe(p, b); while (!p.q.empty()) c.step(); c.run(30); if (c.fetch(g, 40, 300)) fail("regs: a bad frame was kept"); eq("counters", c.rd1(3, 4), 2u << 24 | 1u << 16); c.wr(3, 4, {0}); eq("counters cleared", c.rd1(3, 4), 0);
    c.wr(3, 0, {RMII}); phyframe(p, a); while (!p.q.empty()) c.step(); c.run(30); if (c.fetch(g, 40, 300)) fail("regs: received while switched off"); eq("irq", irq(), 0);
  }
  // many frames: the counters stop at 255
  c.wr(3, 0, {RMII | RX}); c.run(20); Bytes z = seal(rbytes(60)); for (int i = 0; i < 260; i++) { c.px.frame(z, 0, 15, 0, 50); while (!c.px.q.empty()) c.step(); if (i % 8 == 7) c.wr(3, 1, {uint32_t(300 << 16 | 40)}); }
  c.run(30); eq("a counter stops at its end", c.rd1(3, 4) >> 24, 255); c.wr(3, 1, {uint32_t(300 << 16 | 40)});
  // send: nothing for zero bytes, with the firewall on, or while switched off; a second start during a frame is ignored
  c.mx = Mon(); c.wr(3, 0, {RMII}); c.run(4); c.mx = Mon(); Bytes a = rbytes(200), b = rbytes(77);
  c.wr(3, 3, {0}); eq("busy after a start with no bytes", c.rd1(3, 3), 0); c.send(a); int at = c.half == 512 ? 0 : 512; c.wr(3, 3, {uint32_t(77 << 16 | at)}); idle(); c.run(200); if (c.mx.all != vector<Bytes>{seal(a)}) fail("regs: a start during a frame");
  c.wr(3, 0, {RMII | FW}); c.run(9); c.mx.all.clear(); c.wr(3, 3, {uint32_t(77 << 16)}); eq("busy with the firewall on", c.rd1(3, 3) & 1, 0); c.wr(3, 0, {0}); c.wr(3, 3, {uint32_t(77 << 16)}); eq("busy while off", c.rd1(3, 3) & 1, 0);
  // memory of a running core: no access, so the frame ends early and says so; the memory stays as it was
  c.wr(0, 0x100, {0x80000000u}); c.wr(3, 0, {RMII}); c.run(9); c.mx = Mon(); c.wr(2, 0, {2}); c.wr(3, 3, {uint32_t(100 << 16 | 0xF8)}); c.run(3000); eq("underrun", c.rd1(3, 3), 2); if (c.mx.all.size() != 1 || sound(c.mx.all[0]) || c.mx.all[0].size() > 40) fail("regs: a cut frame must look cut");
  c.wr(2, 0, {0}); eq("memory of the core", c.rd1(0, 0x100), 0x80000000u); c.send(b); idle(); c.run(60); eq("underrun is over", c.rd1(3, 3), 0); if (c.mx.all.back() != seal(b)) fail("regs: frame after an underrun");
  // reset takes everything back
  c.wr(3, 6, {1u << 31}); while (c.rd1(3, 6) & 256) {} eq("armed", c.rd1(3, 6) >> 31, 1); c.wr(3, 6, {0}); while (c.rd1(3, 6) & 256) {} eq("still armed", c.rd1(3, 6) >> 31, 1); c.v->rst_n = 0; c.run(3); c.v->rst_n = 1; c.run(8); for (int r = 0; r < 8; r++) eq("value after a reset", c.rd1(3, r), r == 7 ? 0x32AB : 0);
  printf("regs: 1 run, %d problems\n", bad);
}
int main(int argc, char** argv) {
  string t = argc > 1 ? argv[1] : "all"; int seed = argc > 2 ? atoi(argv[2]) : 1, n = argc > 3 ? atoi(argv[3]) : 0; rg.seed(seed * 7919 + t.size()); auto N = [&](int d) { return n ? n : d; };
  if (t == "rmii_tx") rmii_tx(seed, N(40)); else if (t == "rmii_rx") rmii_rx(seed, N(80), 0); else if (t == "rmii_rx_neg") rmii_rx(seed, N(80), 1);
  else if (t == "duplex") duplex(seed, N(25)); else if (t == "firewall") firewall(seed, N(2000)); else if (t == "tricks") tricks(seed, N(4000)); else if (t == "latency") latency();
  else if (t == "man_rx") man_rx(seed, N(60), argc > 4 ? atof(argv[4]) : 13.5); else if (t == "man_sweep") { for (double j : {8.0, 13.5, 15.0, 16.0, 17.0, 18.0, 20.0, 22.0}) man_rx(seed, N(100), j, true); }
  else if (t == "man_tx") man_tx(seed, N(20)); else if (t == "guard") guard(seed, N(250)); else if (t == "race") race(seed); else if (t == "regs") regs(seed); else { printf("unknown test\n"); return 2; }
  return bad > 0;
}
