// Lockstep check: random programs on the RTL cluster (Verilator) and on the independent model, compared every cycle.
// usage: cosim <seed> <runs> <cycles per run>
#include "Vbn_cluster.h"
#include "Vbn_cluster___024root.h"
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>
#include <string>
#include <map>
#include <array>
#define private public                                            // the comparison looks at every register of the model
#include "../model/model.hpp"
#undef private
#ifndef NC
#define NC 4
#endif
using namespace std; using namespace bouncer;
typedef Vbn_cluster V;
static mt19937_64 rg;
static uint32_t rnd(uint32_t n) { return rg() % n; }
static bool chance(int pct) { return (int)rnd(100) < pct; }

static uint32_t rts() { return chance(70) ? rnd(chance(70) ? 12 : 60) : 256 | rnd(4) << 2 | rnd(4); }
static int strictp = 0;                                           // percent of the timed instructions that must not start late
static uint32_t rinstr0(int len) {
  uint32_t w = (uint32_t)rg(), t = rnd(len) << 9;
  switch (rnd(30)) {
    case 0: { uint32_t b = 1u << rnd(19); if (b == 1 && !chance(5)) b = 2; if (chance(30)) b |= 1u << (1 + rnd(14)); return b | rnd(4) << 8; }
    case 1: case 2: case 3: case 4: case 5: return 1u << 28 | (w & 0x0FBC0000) | (chance(10) ? 1u << 22 : 0) | t | rts();
    case 6: case 7: return 2u << 28 | (w & 0x0F1C0000) | t | rts();
    case 8: case 9: case 10: case 11: return 3u << 28 | (w & 0x0FFF0000 & (chance(50) ? ~0u : ~(1u << 21 | 1u << 18))) | rts();
    case 12: case 13: case 14: case 15: return 4u << 28 | (w & 0x0FFFE000 & (chance(75) ? ~(1u << 13) : ~0u)) | rts();
    case 16: case 17: { w = 5u << 28 | (w & 0x0FA00000) | rts(); return w | (((w >> 24) + 1 + rnd(3)) & 3) << 19; }
    case 18: case 19: return 6u << 28 | (w & 0x0EC003FF) | (w & 0x01000000 & (chance(20) ? ~0u : 0));
    case 20: case 21: return 7u << 28 | (w & 0x0FF000FF) | (chance(10) ? 1u << 19 : 0);
    case 22: case 23: return 8u << 28 | (w & 0x0FF00000) | t | rts() | (w & 0x00600000);
    case 24: return 9u << 28 | (w & 0x0DFE00FF) | t;
    case 25: case 26: case 27: {
      uint32_t d = rnd(16), v = w & 0xFFFF;
      if (d <= 3) v = rnd(40);
      if (d == 4) v = 20 + rnd(300);
      if (d == 5) v = chance(70) ? 0 : rnd(4);
      if (d == 6 || d == 7) v = rnd(6);
      if (d == 14 && chance(60)) v &= 0x01F;
      if (d == 14 && chance(60)) v &= 0x0FFF;
      return 10u << 28 | d << 24 | v;
    }
    case 28: return 11u << 28 | (w & 0x0FE00000) | rts();
    default: return (12 + rnd(4)) << 28 | (w & 0x0FFFFFFF);
  }
}
static uint32_t rinstr(int len) {
  static const uint32_t mark[16] = {0, 1u << 17, 1u << 17, 1u << 15, 1u << 12, 0, 0, 0, 0, 0, 0, 1u << 20, 0, 0, 0, 0};
  uint32_t w = rinstr0(len); return chance(w >> 28 == 1 ? 5 * strictp : strictp) ? w | mark[w >> 28] : w;   // EDGE more often: there the mark only counts for the owner
}

int main(int argc, char** argv) {
  uint64_t seed = argc > 1 ? strtoull(argv[1], 0, 0) : 1;
  int runs = argc > 2 ? atoi(argv[2]) : 100, cycles = argc > 3 ? atoi(argv[3]) : 3000;
  uint64_t total = 0; map<int, uint64_t> cov, rolecov;
  for (int run = 0; run < runs; run++) {
    uint64_t s = seed * 1000003ull + run; rg.seed(s);
    VerilatedContext cx; cx.threads(1); cx.commandArgs(argc, argv); cx.randReset(0);
    V* v = new V(&cx); Model m(NC); m.reset();
    v->clk = 0; v->rst_n = 0; v->bus_we = v->bus_rp = v->bus_re = 0; v->log_push = 0; v->uo_pad = 0; v->eval();
    v->clk = 1; v->eval(); v->clk = 0; v->rst_n = 1; v->eval();
    struct W { uint16_t a; uint32_t d; }; vector<W> q;
    vector<vector<uint32_t>> prog(NC);
    bool guarded = false;
    auto cfgcore = [&](int c) {
      int len = 8 + rnd(40); strictp = chance(35) ? 12 : 0;
      prog[c].assign(256, 0);
      for (int i = 0; i < 256; i++) prog[c][i] = i < len ? rinstr(len) : (8u << 28);   // the rest jumps to 0
      if (strictp) {                                                             // edges that start in time and then wait: for data, or for a wire that somebody holds low
        prog[c][0] = 10u << 28 | 14u << 24 | rnd(16);
        for (int k = 0; k < 3; k++) { int i = 1 + rnd(len - 3); prog[c][i] = 1u << 14; prog[c][i + 1] = 1u << 28 | rnd(2) << 26 | rnd(4) << 24 | rnd(2) << 23 | rnd(2) << 22 | 1u << 17 | (3 + rnd(30)); }
      }
      if (guarded) {                                                             // guarded pins, with a frame, edges, a choice and reads that look at them
        prog[c][0] = 10u << 28 | 14u << 24 | (1 + rnd(15)) << 12 | (chance(30) ? rnd(16) : 0);
        for (int k = 0; k < 4; k++) {
          int i = 1 + rnd(len - 4); uint32_t p = rnd(3), v = rnd(2);
          prog[c][i] = chance(60) ? 1u << 1 : prog[c][i]; prog[c][i + 1] = chance(50) ? 1u << 28 | p << 24 | v << 23 | rnd(4) : 5u << 28 | (1 + rnd(3)) << 24 | v << 23 | rnd(4);
          prog[c][i + 2] = 4u << 28 | 1u << 27 | rnd(4) << 25 | rnd(6);
        }
      }
      for (int i = 0; i < 256; i++) q.push_back({(uint16_t)(c << 8 | i), prog[c][i]});
      auto wr = [&](int r, uint32_t d) { q.push_back({(uint16_t)(1 << 12 | c << 8 | r), d}); };
      wr(0, rnd(4) | (uint32_t)chance(30) << 2 | rnd(16) << 4);
      uint32_t mx = 0, my = 0;
      for (int p = 0; p < 4; p++) { mx |= (chance(92) ? 16 | (chance(80) ? rnd(8) : rnd(16)) : 0) << 5 * p; my |= (chance(92) ? 16 | (chance(80) ? rnd(8) : rnd(16)) : 0) << 5 * p; }
      wr(1, mx); wr(2, my); wr(3, rg() & 0xFFFF);
      for (int r = 8; r < 12; r++) wr(r, chance(50) ? 0 : (1u << 21 | (rnd(2) << 20) | rnd(16) << 16 | (chance(50) ? rnd(256) & rnd(256) : rnd(256)) << 8 | rnd(256)));
      for (int i = rnd(10); i > 0; i--) wr(4, rnd(1024));
    };
    if (chance(70)) q.push_back({2 << 12 | 3, 2});
    for (int c = 0; c < NC; c++) { guarded = chance(25); cfgcore(c); }
    bool calm = chance(35);                                                      // wires that change one by one, as real ones do
    bool slow = chance(30);                                                      // a host that rarely sends: programs run out of data
    q.push_back({2 << 12 | 0, (1u << NC) - 1});
    uint8_t ui = rg(), uio = 0xFF; int hold = 0; size_t qi = 0; int lim = cycles + (int)q.size();
    uint32_t runmask = 0;
    bool bad = false; string why;
    for (int cy = 0; cy < lim && !bad; cy++) {
      In in; 
      if (qi < q.size()) { in.bus_we = 1; in.bus_addr = q[qi].a; in.bus_wdata = q[qi].d; qi++; }
      else if (chance(4)) {   // host traffic while running
        int c = rnd(NC), k = rnd(20); in.bus_addr = 1 << 12 | c << 8;
        if (k < 7 && !(slow && chance(90))) { in.bus_we = 1; in.bus_addr |= 4; in.bus_wdata = rnd(1024); }
        else if (k < 12) { in.bus_re = 1; in.bus_addr |= 5; }
        else if (k < 15) { in.bus_re = 1; in.bus_addr |= 6; }
        else if (k == 15) { in.bus_we = 1; in.bus_addr |= 6; }
        else if (k == 16) { in.bus_we = chance(10); in.bus_addr |= 7; }
        else if (k == 17) { in.bus_re = 1; in.bus_addr = 2 << 12 | rnd(8); }
        else if (k == 18) { in.bus_re = 1; in.bus_addr |= rnd(12); }
        else if (chance(15)) { in.bus_we = 1; in.bus_addr = 2 << 12; in.bus_wdata = rnd(1 << NC); if (chance(80)) q.push_back({2 << 12, (1u << NC) - 1}); }
      }
      if (calm) { if (hold-- <= 0) { hold = rnd(chance(50) ? 6 : 40); if (chance(50)) ui ^= 1 << rnd(8); else uio ^= 1 << rnd(8); } }
      else if (hold-- <= 0) { hold = rnd(chance(50) ? 4 : 30); ui = rg(); uio = chance(60) ? 0xFF : rg(); if (chance(30)) uio = rg(); }
      // the pads feed back: a pin the chip drives reads back its own value (wired-AND with the outside for low)
      v->eval();
      uint8_t oe = v->uio_oe, o = v->uio_out;
      in.ui_in = ui; in.uio_in = (uio & ~oe) | (o & oe & (chance(97) ? 0xFF : uio));
      v->bus_we = in.bus_we; v->bus_re = in.bus_re; v->bus_rp = 0; v->bus_addr = in.bus_addr; v->bus_wdata = in.bus_wdata;
      v->ui_in = in.ui_in; v->uio_in = in.uio_in; v->eval(); v->uo_pad = v->uo | v->irq << 1; v->eval();
      Out out; m.step(in, out);
      auto cmp = [&](const char* n, uint64_t r, uint64_t mm) { if (r != mm && !bad) { bad = true; char b[200]; snprintf(b, 200, "%s rtl %llx model %llx", n, (unsigned long long)r, (unsigned long long)mm); why = b; } };
      cmp("uio_oe", v->uio_oe, out.uio_oe); cmp("uio_out", v->uio_out, out.uio_out);
      cmp("uo", v->uo, out.uo_out & 0xFC); cmp("irq", v->irq, out.irq);
      if (in.bus_re && (in.bus_addr >> 12) != 0 ) cmp("rdata", v->bus_rdata, out.bus_rdata);
      auto* R = v->rootp;
      // instruction trace for the failure report
      v->clk = 1; v->eval();
      Debug d[NC]; for (int c = 0; c < NC; c++) d[c] = m.debug(c);
      char nm[40];
// every register of a core, by its name in the Verilog and its value in the model
#define AT(c, u, f) R->bn_cluster__DOT__g_core__BRA__##c##__KET____DOT__##u##__DOT__##f
#define C1(c, f, val) snprintf(nm, 40, "core%d." #f " (after edge)", c); cmp(nm, AT(c, u_core, f), val);
#define C2(c, f) C1(c, f, z.f)
#define PER_PIN(a, bits) uint64_t(a[0]) | uint64_t(a[1]) << bits | uint64_t(a[2]) << 2 * bits | uint64_t(a[3]) << 3 * bits
// a queue: how many items, and each of them in its order
#define QUEUE(c, u, f, n) { unsigned rp = AT(c, u, rp), k = (AT(c, u, wp) - rp) & (2 * n - 1); snprintf(nm, 40, "core%d." #u " items", c); cmp(nm, k, f.count); \
        for (unsigned i = 0; i < k && !bad; i++) { snprintf(nm, 40, "core%d." #u " item %u", c, i); cmp(nm, AT(c, u, mem)[(rp + i) & (n - 1)], f.buf[(f.rd + i) & (n - 1)]); } }
#define CA(I) { auto& q = m.s_.c[I]; auto& z = q.core; uint64_t fw = 0; for (int i = 0; i < 4; i++) if (z.dir[i]) fw |= 3 << 2 * i;    /* blank counts only while dir is not 0 */ \
        C2(I, T) C2(I, TC) C1(I, pcnt, z.pc_cnt) C2(I, r0) C2(I, r1) C2(I, O) C2(I, osel) C2(I, rep) C2(I, ro) C1(I, mod, z.mod[0] | z.mod[1] << 1) \
        C1(I, L0, z.L[0]) C1(I, L1, z.L[1]) C1(I, K0, z.K[0]) C1(I, K1, z.K[1]) C1(I, K2, z.K[2]) C1(I, K3, z.K[3]) C2(I, TMO) C2(I, PRE) C2(I, CRC) C2(I, POLY) C2(I, LTAB) C2(I, LCFG) \
        C1(I, PINS, z.PINS & 0xFF1F) C2(I, lpb) C2(I, lv) C1(I, runl, z.runlen) C2(I, cb) C2(I, stf) C2(I, trk) C2(I, tp) C2(I, bo) C2(I, ph) C2(I, fy) C2(I, role) \
        C2(I, lost) C2(I, lerr) C2(I, eop) C2(I, tmof) C2(I, blocked) C2(I, alert) C2(I, ovf) C2(I, halted) C2(I, late) C1(I, brk, z.broken) C1(I, moved, PER_PIN(z.moved, 1)) \
        C1(I, xd, z.d[0]) C1(I, xv, z.v[0]) C1(I, yd, z.d[1]) C1(I, yv, z.v[1]) C1(I, dir, PER_PIN(z.dir, 2)) \
        snprintf(nm, 40, "core%d.blank (after edge)", I); cmp(nm, AT(I, u_core, blank) & fw, (PER_PIN(z.blank, 2)) & fw); \
        QUEUE(I, u_tx, q.tx, 8) QUEUE(I, u_rx, q.rx, 16) }
      CA(0) CA(1)
#if NC > 2
      CA(2) CA(3)
#endif
      for (int c = 0; c < NC; c++) if (d[c].done) { cov[prog[c][d[c].pc] >> 28]++; rolecov[d[c].role * 16 + (prog[c][d[c].pc] >> 28)]++; }
      if (bad) {
        printf("MISMATCH seed %llu run %d (s=%llu) cycle %d: %s\n", (unsigned long long)seed, run, (unsigned long long)s, cy, why.c_str());
        for (int c = 0; c < NC; c++) printf("  core %d: done %d pc %02x instr %08x role %d T %04x flags %02x\n", c, d[c].done, d[c].pc, d[c].done ? prog[c][d[c].pc] : 0, d[c].role, d[c].T, d[c].flags);
      }
      v->clk = 0; v->eval(); total++;
    }
    v->final(); delete v;
    if (bad) return 1;
  }
  printf("OK %d runs, %llu cycles, no difference. Instructions completed by op:", runs, (unsigned long long)total);
  for (auto& k : cov) printf(" %d:%llu", k.first, (unsigned long long)k.second);
  printf("\n");
  return 0;
}
