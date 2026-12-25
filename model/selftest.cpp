// Self-test of model.hpp. Every expected number is worked out by hand from docs/SPEC.md; the working is in the comments.
//
// Facts used everywhere:
//   run write in cycle c: reset at the end of c+1, T = 0 in c+2, address 0 executes in c+3 (section 3). So with PRE = 0 and no
//   event, T = x - (c+2) in cycle x.
//   A register written in cycle e is visible in e+1, so a drive in cycle e is on the pad in e+1.
//   A pad change in cycle x is seen by a core (s2) in x+2 (section 1).
#include "model.hpp"

#include <cstdio>
#include <functional>
#include <string>

using namespace bouncer;

static int checks = 0, fails = 0;
static const char* section = "";

static void expect(long long got, long long want, const char* what, int line) {
    checks++;
    if (got == want) return;
    fails++;
    std::printf("FAIL %s, line %d: %s = %lld (0x%llX), want %lld (0x%llX)\n", section, line, what, got,
                static_cast<unsigned long long>(got), want, static_cast<unsigned long long>(want));
}
static void expect(const std::string& got, const std::string& want, const char* what, int line) {
    checks++;
    if (got == want) return;
    fails++;
    std::printf("FAIL %s, line %d: %s =\n  %s, want\n  %s\n", section, line, what, got.c_str(), want.c_str());
}
#define EXPECT(got, want) expect(got, want, #got, __LINE__)

// ---------------------------------------------------------------- instruction words, field by field from section 5
enum { A = 0, B = 1, ANY = 2 };
static uint32_t f(uint32_t v, int lo) { return v << lo; }
static uint32_t K(uint32_t k, uint32_t shr = 0) { return 0x100 | (shr << 2) | k; }  // ts from a time constant

static uint32_t SYS(uint32_t b) { return b; }
static const uint32_t HALT = 1, FRAME = 2, CLR_R = 0x18, LINE_INIT = 0x20, TIMER = 0x4000;
static uint32_t EDGE(uint32_t O, uint32_t p, uint32_t v, uint32_t ts, uint32_t extra = 0) {
    return f(1, 28) | f(O, 26) | f(p, 24) | f(v, 23) | ts | extra;
}
static const uint32_t RDY = 1u << 22, TMO_EN = 1u << 21, KEEP = 1u << 20;
static uint32_t LP(uint32_t lp, uint32_t tgt) { return f(lp, 18) | f(tgt, 9); }
static uint32_t TICK(uint32_t ts, uint32_t extra = 0) { return f(2, 28) | ts | extra; }
static uint32_t AE(uint32_t p) { return f(1, 27) | f(p, 25); }
static uint32_t BE(uint32_t p) { return f(1, 24) | f(p, 22); }
static uint32_t LINE(uint32_t chip) { return f(1, 21) | f(chip, 19); }
static const uint32_t DIFF = 1u << 18, CRCB = 1u << 17, RAW = 1u << 16, LST = 1u << 15, FOLD = 1u << 14, ARB = 1u << 13;
static uint32_t BIT(uint32_t w, uint32_t ts) { return f(3, 28) | w | ts; }
static uint32_t GET(uint32_t w, uint32_t ts) { return f(4, 28) | w | ts; }
static uint32_t CHOICE(uint32_t O, uint32_t p, uint32_t v, uint32_t q, uint32_t ts) {
    return f(5, 28) | f(O, 26) | f(p, 24) | f(v, 23) | f(q, 19) | ts;
}
static uint32_t LOADI(uint32_t O, uint32_t sel, uint32_t val) { return f(6, 28) | f(O, 26) | f(1, 25) | f(sel, 8) | val; }
static uint32_t LOADF(uint32_t O, uint32_t wait, uint32_t rev = 0) { return f(6, 28) | f(O, 26) | f(wait, 24) | f(rev, 23); }
static uint32_t PUSH(uint32_t tag, uint32_t src, uint32_t val = 0) { return f(7, 28) | f(tag, 24) | f(src, 21) | val; }
static uint32_t JMP(uint32_t cond, uint32_t tgt, uint32_t extra = 0) { return f(8, 28) | f(cond, 24) | f(tgt, 9) | extra; }
static const uint32_t INV = 1u << 23;
static uint32_t JR(uint32_t r, uint32_t inv, uint32_t mask, uint32_t tgt, uint32_t val) {
    return f(9, 28) | f(r, 27) | f(inv, 26) | f(mask, 17) | f(tgt, 9) | val;
}
static uint32_t SET(uint32_t dst, uint32_t val) { return f(10, 28) | f(dst, 24) | val; }
enum { S_K0 = 0, S_TMO = 4, S_PRE, S_L0, S_L1, S_CRCH, S_CRCL, S_POLYH, S_POLYL, S_LTAB, S_LCFG, S_PINS };
static uint32_t DRV(uint32_t O, uint32_t p, uint32_t a, uint32_t ts = 0) {
    return f(11, 28) | f(O, 26) | f(p, 24) | f(a, 22) | ts;
}
static const uint32_t NOP = 0xF0000000;

// ---------------------------------------------------------------- test bench
struct Rec {
    Out o;
    Debug d[2];
    uint8_t uio = 0;  // pads as resolved by the bench
};

struct TB {
    Model m;
    std::vector<Rec> h;  // h[c]: cycle c
    uint8_t ui = 0;
    uint8_t pull = 0xFF;             // value of an undriven uio pad
    uint8_t ext_en = 0, ext_v = 0;   // outside push-pull driver (wins over the chip)
    uint8_t ext_low = 0;             // outside open-drain driver
    std::function<void(long)> stim;  // called before every cycle

    long now() const { return static_cast<long>(h.size()); }

    uint32_t cycle(bool we = false, bool re = false, uint32_t addr = 0, uint32_t data = 0) {
        if (stim) stim(now());
        In in;
        in.bus_we = we;
        in.bus_re = re;
        in.bus_addr = static_cast<uint16_t>(addr);
        in.bus_wdata = data;
        in.ui_in = ui;
        const Out pre = m.outputs();
        uint8_t pads = static_cast<uint8_t>((pre.uio_out & pre.uio_oe) | (pull & ~pre.uio_oe));
        pads = static_cast<uint8_t>((pads & ~ext_en) | (ext_v & ext_en));
        pads = static_cast<uint8_t>(pads & ~ext_low);
        in.uio_in = pads;
        Rec r;
        m.step(in, r.o);
        r.d[0] = m.debug(0);
        r.d[1] = m.debug(1);
        r.uio = pads;
        h.push_back(r);
        return r.o.bus_rdata;
    }
    void run(int n) {
        for (int i = 0; i < n; i++) cycle();
    }
    void wr(uint32_t addr, uint32_t data) { cycle(true, false, addr, data); }
    uint32_t rd(uint32_t addr) { return cycle(false, true, addr); }
    static uint32_t reg(uint32_t core, uint32_t r) { return 0x1000 | (core << 8) | r; }
    void prog(uint32_t core, const std::vector<uint32_t>& w, uint32_t at = 0) {
        for (size_t i = 0; i < w.size(); i++) wr((core << 8) | (at + static_cast<uint32_t>(i)), w[i]);
    }
    void role(uint32_t core, uint32_t r, uint32_t idle = 0) { wr(reg(core, 0), (idle << 4) | r); }
    static uint32_t map(int p0, int p1 = -1) {
        return (p0 < 0 ? 0 : 0x10u | static_cast<uint32_t>(p0)) | (p1 < 0 ? 0 : (0x10u | static_cast<uint32_t>(p1)) << 5);
    }
    void mapx(uint32_t core, uint32_t v) { wr(reg(core, 1), v); }
    void mapy(uint32_t core, uint32_t v) { wr(reg(core, 2), v); }
    void tx(uint32_t core, uint32_t sel, uint32_t data) { wr(reg(core, 4), (sel << 8) | data); }
    long start(uint32_t mask) {  // returns c
        const long c = now();
        wr(0x2000, mask);
        return c;
    }

    // cycle in which the instruction at pc completed for the nth time (from 0) after cycle `from`, or -1
    long done(int core, int pc, long from = 0, int nth = 0) const {
        for (size_t c = static_cast<size_t>(from); c < h.size(); c++)
            if (h[c].d[core].done && h[c].d[core].pc == pc && nth-- == 0) return static_cast<long>(c);
        return -1;
    }
    const Rec& at(long c) const { return h.at(static_cast<size_t>(c)); }
    // state DURING cycle c = debug after the step of cycle c-1
    const Debug& st(int core, long c) const { return h.at(static_cast<size_t>(c - 1)).d[core]; }
};

// ---------------------------------------------------------------- tests
static void test_run_start_and_jump() {
    section = "run start, jump bubble";
    TB t;
    // 0 jumps to 5; 6 is "always, inverted" = never.
    t.prog(0, {JMP(0, 5)});
    t.prog(0, {NOP, JMP(0, 0x20, INV), JMP(9, 255)}, 5);
    t.prog(0, {NOP}, 255);
    const long c = t.start(1);
    t.run(21);
    // Cycles after the write: 1 -, 2 -, 3 @0 jumps, 4 -, 5 @5, 6 @6, 7 @7 jumps, 8 -, 9 @255, 10 @0 (pc wraps), 11 -, 12 @5
    const int want[13] = {-1, -1, -1, 0, -1, 5, 6, 7, -1, 255, 0, -1, 5};
    for (int i = 0; i < 13; i++) EXPECT(t.at(c + i).d[0].done ? t.at(c + i).d[0].pc : -1, want[i]);
    EXPECT(t.st(0, c + 2).T, 0);
    EXPECT(t.st(0, c + 3).T, 1);

    // The program repeats every 7 cycles: address 0 in c+3, c+10, c+17, c+24. Writing 1 again in c+22 does not restart the core
    // (that would give address 0 in c+25).
    const long again = t.start(1);
    EXPECT(again, c + 22);
    t.run(10);
    EXPECT(t.done(0, 0, again), c + 24);
}

static void test_stop() {
    section = "stop, state held, restart";
    TB t;
    t.prog(0, {DRV(A, 0, 0), SYS(4 | HALT)});  // drive 0, then alert and halt
    t.role(0, ROLE_A, 1);
    t.mapx(0, TB::map(0));
    const long c = t.start(1);
    t.run(20);
    EXPECT(t.at(c + 3).o.uio_oe, 0);
    EXPECT(t.at(c + 4).o.uio_oe, 1);
    // RUN cleared in s: run = 0 in s+1, the release happens at the end of s+1, so the pin is free from s+2 with v = idle.
    const long s = t.start(0);
    t.run(10);
    EXPECT(t.at(s + 1).o.uio_oe, 1);
    EXPECT(t.at(s + 2).o.uio_oe, 0);
    EXPECT(t.st(0, s + 2).xv, 1);
    EXPECT(t.st(0, s + 1).T, s + 1 - (c + 2));
    EXPECT(t.st(0, s + 10).T, s + 1 - (c + 2));  // the timer is held too
    EXPECT(t.rd(TB::reg(0, 6)), (1u << 14) | (1u << 12));  // halted and alert can still be read, run = 0
    // idle written in w while stopped: register in w+1, v from w+2
    const long w = t.now();
    t.role(0, ROLE_B, 0x8);
    t.run(3);
    EXPECT(t.st(0, w + 1).xv, 1);
    EXPECT(t.st(0, w + 2).xv, 8);
    EXPECT(t.st(0, w + 2).yv, 8);
    EXPECT(t.st(0, w + 3).role, ROLE_A);  // the live role is held until the next start
    // Restart in r: old state in r+1, reset state in r+2.
    const long r = t.start(1);
    t.run(5);
    EXPECT(t.st(0, r + 1).flags, 0xA0);
    EXPECT(t.st(0, r + 2).flags, 0);
    EXPECT(t.st(0, r + 2).T, 0);
    EXPECT(t.st(0, r + 2).role, ROLE_B);
    EXPECT(t.st(0, r + 2).xv, 8);
    EXPECT(t.done(0, 0, r), r + 3);
    // AMBIG 25: idle written while running does not touch pins that nothing releases
    t.role(0, ROLE_B, 0x6);
    t.run(4);
    EXPECT(t.h.back().d[0].xv, 8);
}

static void test_timer() {
    section = "timer";
    TB t;
    t.prog(0, {SET(S_PRE, 2), SYS(TIMER), TICK(4), TICK(1), PUSH(0, 5), SET(S_PRE, 0), SYS(TIMER), TICK(1),
               TICK(3, KEEP), TICK(5), PUSH(0, 5), SET(S_K0 + 1, 40), SYS(TIMER), TICK(K(1, 2)), SYS(HALT)});
    t.wr(TB::reg(0, 3), 1);  // TAGEN[0]
    const long c = t.start(1);
    t.run(80);
    const long e = c + 4;  // event of address 1
    EXPECT(t.done(0, 1), e);
    for (int k = 1; k <= 12; k++) EXPECT(t.st(0, e + k).T, k / 3);  // floor(k / (PRE+1))
    EXPECT(t.done(0, 2), e + 12);                                   // first k with floor(k/3) >= 4
    EXPECT(t.done(0, 3), e + 15);                                   // that was an event: 3 more cycles
    // address 4 at e+16, 5 at e+17, 6 at e+18 = event with PRE = 0
    const long e2 = e + 18;
    EXPECT(t.done(0, 6), e2);
    EXPECT(t.st(0, e2 + 1).T, 1);
    EXPECT(t.done(0, 7), e2 + 1);  // T = 1 >= 1, event
    EXPECT(t.done(0, 8), e2 + 4);  // T = 3, keep: the timer goes on
    EXPECT(t.done(0, 9), e2 + 6);  // T = 5, measured from the event in e2+1
    // K1 = 40, >> 2 = 10
    const long e3 = t.done(0, 12);
    EXPECT(e3, e2 + 9);
    EXPECT(t.done(0, 13), e3 + 10);
    // TC pushed by address 4: T at the event of address 3 = 1. TC pushed by address 10: T at the event of address 9 = 5.
    EXPECT(t.rd(TB::reg(0, 5)), 0x10001);
    EXPECT(t.rd(TB::reg(0, 5)), 0x10005);
    EXPECT(t.rd(TB::reg(0, 5)), 0);
}

static void test_loop() {
    section = "loop rule";
    TB t;
    t.prog(0, {SET(S_L0, 3), SYS(TIMER), TICK(10, LP(1, 2)), SET(S_L1, 0), JMP(2, 6), HALT, HALT});
    const long c = t.start(1);
    t.run(60);
    const long e = c + 4;
    // Jump to itself costs one empty cycle but the period stays 10, because T counts from the event.
    EXPECT(t.done(0, 2, 0, 0), e + 10);
    EXPECT(t.at(e + 10).d[0].L0, 2);
    EXPECT(t.done(0, 2, 0, 1), e + 20);
    EXPECT(t.at(e + 20).d[0].L0, 1);
    EXPECT(t.done(0, 2, 0, 2), e + 30);  // L = 1: L := 0 and continue
    EXPECT(t.at(e + 30).d[0].L0, 0);
    EXPECT(t.done(0, 3), e + 31);
    EXPECT(t.done(0, 4), e + 32);  // L1 = 0 wraps to 255 and jumps: 6 in e+34, 5 never
    EXPECT(t.at(e + 32).d[0].L1, 255);
    EXPECT(t.done(0, 6), e + 34);
    EXPECT(t.done(0, 5), -1);

    // Conditions 1 and 2 with inv: jump if L = 1, nothing counted.
    TB u;
    u.prog(0, {SET(S_L0, 2), SET(S_L1, 1), JMP(1, 9, INV), JMP(2, 5, INV), HALT, SET(S_L0, 1), SET(S_L1, 0), JMP(2, 9, INV),
               JMP(1, 10, INV), HALT, HALT});
    const long d = u.start(1);
    u.run(30);
    EXPECT(u.done(0, 2), d + 5);  // L0 = 2: no jump
    EXPECT(u.at(d + 5).d[0].L0, 2);
    EXPECT(u.done(0, 3), d + 6);  // L1 = 1: jump
    EXPECT(u.at(d + 6).d[0].L1, 1);
    EXPECT(u.done(0, 5), d + 8);
    EXPECT(u.done(0, 7), d + 10);  // L1 = 0: no jump
    EXPECT(u.done(0, 8), d + 11);  // L0 = 1: jump
    EXPECT(u.done(0, 10), d + 13);
    EXPECT(u.at(d + 13).d[0].L0, 1);
    EXPECT(u.at(d + 13).d[0].L1, 0);
}

static void test_open_drain_edge() {
    section = "open-drain EDGE";
    for (int hold = 0; hold < 2; hold++) {
        TB t;
        t.prog(0, {SET(S_PINS, 0x001), DRV(A, 0, 0), SYS(TIMER), EDGE(A, 0, 1, 10), HALT});
        t.role(0, ROLE_A, 1);
        t.mapx(0, TB::map(0));
        const long c = t.now(), e = c + 5;
        // hold = 1: somebody else keeps the line low up to e+19, first high in e+20
        t.stim = [&](long x) { t.ext_low = (hold && x >= e && x < e + 20) ? 1 : 0; };
        t.start(1);
        t.run(60);
        EXPECT(t.at(c + 5).o.uio_oe, 1);  // DRV in c+4, on the pad in c+5
        EXPECT(t.at(c + 5).o.uio_out, 0);
        EXPECT(t.at(e + 10).o.uio_oe, 1);
        EXPECT(t.at(e + 11).o.uio_oe, 0);  // tgo in e+10: v = 1 with od = 1 means not driven from e+11
        // hold = 0: pad high in e+11, seen in e+13. hold = 1: pad high in e+20, seen in e+22.
        EXPECT(t.done(0, 3), hold ? e + 22 : e + 13);
        EXPECT(t.at(e + 13).d[0].xd, 1);  // still "driven", with 1
    }
    // push-pull pin: done in the tgo cycle. rdy = 1 waits for the TX FIFO.
    TB t;
    t.prog(0, {SYS(TIMER), EDGE(A, 0, 1, 10), EDGE(A, 0, 0, 0, RDY), HALT});
    t.mapx(0, TB::map(0));
    const long c = t.start(1);
    t.run(30);
    EXPECT(t.done(0, 1), c + 3 + 10);
    EXPECT(t.done(0, 2), -1);
    const long w = t.now();
    t.tx(0, 0, 0x55);
    t.run(5);
    EXPECT(t.done(0, 2), w + 1);  // an item written in w is there from w+1
}

static void test_choice() {
    section = "CHOICE";
    // f = event of TICK at address 4. A acts in f+4 (f+7 for a 1 on an open-drain pin), B sees it 3 cycles after the drive.
    struct Case {
        uint32_t sel, od;
        int outcome;
        long a, b;
    };
    const Case cases[] = {{0, 0, 0, 4, 7}, {1, 0, 0, 4, 7}, {2, 0, 1, 4, 7}, {3, 0, 2, 4, 7}, {2, 2, 1, 7, 7}};
    for (const Case& k : cases) {
        TB t;
        const uint32_t q0 = k.sel == 2 ? 0 : 1;  // q must be able to make the edge
        const std::vector<uint32_t> prog = {SET(S_PINS, k.od), LOADI(A, k.sel, 0), DRV(A, 1, q0), SYS(TIMER),
                                            TICK(10), CHOICE(A, 0, 0, 1, 4), HALT, HALT, HALT};
        for (uint32_t core = 0; core < 2; core++) {
            t.prog(core, prog);
            t.role(core, core, 3);
            t.mapx(core, TB::map(0, 1));
        }
        const long c = t.start(3);
        t.run(50);
        const long fev = c + 6 + 10;
        EXPECT(t.done(0, 4), fev);
        EXPECT(t.done(1, 4), fev);
        EXPECT(t.done(0, 5), fev + k.a);
        EXPECT(t.done(1, 5), fev + k.b);
        for (int core = 0; core < 2; core++) {
            const long d = t.done(core, 5);
            // outcome 0: pc+1 in the next cycle; 1 and 2 are jumps to pc+2 and pc+3
            for (int o = 0; o < 3; o++)
                EXPECT(t.done(core, 6 + o), o != k.outcome ? -1 : o == 0 ? d + 1 : d + 2);
            EXPECT(t.st(core, d + 1).T, 1);  // event
        }
    }
}

// Sends `bytes` with core 0 (role A) and receives with core 1 (role B), same program. Returns core 0's line levels, one per
// chip, and leaves the bench for further checks.
struct LineRun {
    TB t;
    std::string levels;
};
static void line_run(LineRun& r, const std::vector<uint8_t>& bytes, uint32_t ltab, uint32_t lcfg, bool two_chips, uint32_t opt) {
    TB& t = r.t;
    // Period 24. Chip 0: drive at T=2, sample at T=8. Chip 1: drive at T=12, sample at T=18. The receiver sees a drive after 3
    // cycles, so both samples are safe. The first BIT runs 4 cycles after the timer event of address 3, so its sample at T=8 is
    // 4 cycles later, and 5 cycles after the TICK for the next bytes (3 cycles later).
    std::vector<uint32_t> p = {SET(S_PINS, 0), SET(S_LTAB, ltab), SET(S_LCFG, lcfg), SYS(FRAME | LINE_INIT | CLR_R | TIMER),
                               SET(S_L1, static_cast<uint32_t>(bytes.size())), LOADF(A, 1), SET(S_L0, 8)};
    const uint32_t top = static_cast<uint32_t>(p.size());
    if (two_chips) {
        p.push_back(BIT(AE(0) | LINE(0) | opt, 2));
        p.push_back(GET(AE(0) | LINE(0) | opt, 8));
        p.push_back(BIT(AE(0) | LINE(1) | opt, 12));
        p.push_back(GET(AE(0) | LINE(1) | LST | opt, 18));
    } else {
        p.push_back(BIT(AE(0) | LINE(0) | opt, 2));
        p.push_back(GET(AE(0) | LINE(0) | LST | opt, 8));
    }
    p.push_back(TICK(24, LP(1, top)));
    p.push_back(JMP(2, 5));
    p.push_back(HALT);
    for (uint32_t core = 0; core < 2; core++) {
        t.prog(core, p);
        t.role(core, core, 1);
        t.mapx(core, TB::map(0, 1));
    }
    for (uint8_t b : bytes) t.tx(0, 0, b);
    t.start(3);
    t.run(24 * 40);
    for (const Rec& x : t.h)
        if (x.d[0].done && (x.d[0].pc == top + 1 || (two_chips && x.d[0].pc == top + 3)))
            r.levels += bit(x.d[0].xv, 0) ? '1' : '0';
}

static void test_line_codes() {
    // LTAB index = {lpb, db, chip[1:0]}.
    section = "Manchester";
    {
        // 0 is high then low, 1 is low then high, whatever lpb is: entries 0 (0,chip0) = 1, 5 (1,chip1) = 1, and the same +8.
        // 0x2121. 0xB2 = 1 0 1 1 0 0 1 0 -> 01 10 01 01 10 10 01 10
        LineRun r;
        line_run(r, {0xB2}, 0x2121, 0x00, true, 0);
        EXPECT(r.levels, "0110010110100110");
        EXPECT(r.t.h.back().d[0].r0, 0xB2);
        EXPECT(r.t.h.back().d[1].r0, 0xB2);
        EXPECT(r.t.h.back().d[1].flags, 0x80);  // halted, no lerr
        EXPECT(r.t.h.back().d[1].O, 0xFF);      // eight ones shifted in
    }
    {
        // A dead line gives chips 0,0, which is neither 1,0 nor 0,1: lerr after the second chip, dec = 0.
        TB t;
        t.pull = 0;
        t.prog(1, {SET(S_LTAB, 0x2121), GET(AE(0) | LINE(0), 8), GET(AE(0) | LINE(1) | LST, 18), HALT});
        t.role(1, ROLE_MON);
        t.mapx(1, TB::map(0));
        const long c = t.start(2);
        t.run(40);
        // no event: T = x - (c+2)
        EXPECT(t.done(1, 1), c + 10);
        EXPECT(t.at(c + 10).d[1].flags, 0);
        EXPECT(t.done(1, 2), c + 20);
        EXPECT(t.at(c + 20).d[1].flags, 0x04);
    }
    section = "NRZI, stuffing after N ones";
    {
        // toggle = 1; c = 1 (level changes) for data 0: entries 0 and 8 -> 0x0101. stuffN 6, stype 1, toggle, ilv 1 = 0x9E.
        // Data FF FC = 11111111 11111100. After six ones a 0 is inserted: 111111 [0] 11|1111 [0] 11 0 0.
        // Levels from 1, changing on every 0:                             111111  0  00 0000  1  11 0 1
        LineRun r;
        line_run(r, {0xFF, 0xFC}, 0x0101, 0x9E, false, DIFF);
        EXPECT(r.levels, "111111" "0" "00" "0000" "1" "11" "0" "1");
        EXPECT(r.t.h.back().d[0].r0, 0xFFFC);
        EXPECT(r.t.h.back().d[1].r0, 0xFFFC);
        EXPECT(r.t.h.back().d[1].flags, 0x80);  // no lerr; no eop because the pair is never 0,0
        bool pair = true;
        for (const Rec& x : r.t.h)
            if (x.d[0].done && x.d[0].pc == 7) pair = pair && bit(x.d[0].xv, 0) != bit(x.d[0].xv, 1) && (x.d[0].xd & 3) == 3;
        EXPECT(pair, true);
    }
    {
        // raw = 1: no stuffing at all, and run stays 0
        LineRun r;
        line_run(r, {0xFF}, 0x0101, 0x9E, false, RAW);
        EXPECT(r.levels, "11111111");
        EXPECT(r.t.h.back().d[1].r0, 0xFF);
    }
    section = "NRZ, stuffing after N equal bits";
    {
        // c = db: entries 4 and 12 -> 0x1010. stuffN 5, stype 0, ipb 1, ilv 1 = 0xC5.
        // Data 07 F8 = 00000111 11111000. Run length after each line bit:
        //   0 0 0 0 0 (1..5) [1] (1) 1 1 1 (2 3 4) | 1 (5) [0] (1) 1 (1) 1 1 1 (2 3 4) 0 (1) 0 0
        LineRun r;
        line_run(r, {0x07, 0xF8}, 0x1010, 0xC5, false, 0);
        EXPECT(r.levels, "00000" "1" "111" "1" "0" "1111" "000");
        EXPECT(r.t.h.back().d[0].r0, 0x07F8);
        EXPECT(r.t.h.back().d[1].r0, 0x07F8);
        EXPECT(r.t.h.back().d[1].flags, 0x80);
        // The loop rule did not count the stuff bits: 8 + 8 data bits took 18 passes of the TICK.
        EXPECT(r.t.done(0, 9, 0, 17) > 0 && r.t.done(0, 9, 0, 18) == -1, true);
    }
    {
        // Line stuck at 0: after five zeros the sixth bit must be 1. lerr on the sixth GET and nothing committed.
        TB t;
        t.pull = 0;
        t.prog(1, {SET(S_LTAB, 0x1010), SET(S_LCFG, 0xC5), SYS(LINE_INIT), SET(S_L0, 6),
                   GET(AE(0) | LINE(0) | LST, 10), JMP(1, 4), JMP(5, 8), NOP, HALT});
        t.role(1, ROLE_B);
        t.mapx(1, TB::map(0));
        t.start(2);
        t.run(60);
        EXPECT(t.at(t.done(1, 4, 0, 4)).d[1].flags, 0);
        EXPECT(t.at(t.done(1, 4, 0, 4)).d[1].O, 0x1F);     // five commits
        EXPECT(t.at(t.done(1, 4, 0, 5)).d[1].flags, 0x04);
        EXPECT(t.at(t.done(1, 4, 0, 5)).d[1].O, 0x1F);     // the stuff bit is not committed
        // stf = 1: the loop rule jumps without counting, so L0 stays 1 and a seventh GET runs before address 6
        EXPECT(t.at(t.done(1, 5, 0, 5)).d[1].L0, 1);
        EXPECT(t.done(1, 6), t.done(1, 4, 0, 6) + 2);
        EXPECT(t.done(1, 8), t.done(1, 6) + 2);
    }
    {
        // The same stuck line. After the sixth GET L0 = 1 and stf = 1: JMP inv jumps to 8 and keeps stf, so the loop rule in 8
        // jumps to 10 without counting. (With stf lost, it would make L0 = 0 and go on to 9.)
        TB t;
        t.pull = 0;
        t.prog(1, {SET(S_LTAB, 0x1010), SET(S_LCFG, 0xC5), SYS(LINE_INIT), SET(S_L0, 6), GET(AE(0) | LINE(0) | LST, 10),
                   JMP(1, 8, INV), JMP(1, 4), HALT, JMP(1, 10), HALT, HALT});
        t.role(1, ROLE_B);
        t.mapx(1, TB::map(0));
        t.start(2);
        t.run(80);
        EXPECT(t.done(1, 4, 0, 5) > 0 && t.done(1, 4, 0, 6) == -1, true);
        EXPECT(t.done(1, 8), t.done(1, 5, 0, 5) + 2);
        EXPECT(t.done(1, 10), t.done(1, 8) + 2);
        EXPECT(t.h.back().d[1].L0, 1);
    }
    section = "SE0";
    {
        TB t;
        t.pull = 0;
        t.prog(1, {GET(AE(0), 10), GET(AE(0) | DIFF, 0), HALT});
        t.role(1, ROLE_B);
        t.mapx(1, TB::map(0, 1));
        t.start(2);
        t.run(30);
        EXPECT(t.at(t.done(1, 0)).d[1].flags, 0);
        EXPECT(t.at(t.done(1, 1)).d[1].flags, 0x08);  // both 0: eop
    }
}

static void test_crc() {
    // Published check values of "123456789": CRC-16/XMODEM 0x31C3, CRC-32/MPEG-2 0x0376E6E7.
    struct Case {
        uint32_t init_h, init_l, poly_h, poly_l, nbits, lcfg, crc, sent;
    };
    const Case cases[] = {
        {0, 0, 0x1021, 0, 16, 0x00, 0x31C30000, 0x31C3},
        // sent inverted (crcinv): ~0x0376E6E7 = 0xFC891918, the last 16 bits stay in r0
        {0xFFFF, 0xFFFF, 0x04C1, 0x1DB7, 32, 0x20, 0x0376E6E7, 0x1918},
    };
    section = "CRC";
    for (const Case& k : cases) {
        TB t;
        t.prog(0, {SET(S_CRCH, k.init_h), SET(S_CRCL, k.init_l), SET(S_POLYH, k.poly_h), SET(S_POLYL, k.poly_l),
                   SET(S_LCFG, k.lcfg), SET(S_L1, 9),
                   LOADF(A, 1), SET(S_L0, 8), BIT(AE(0), 0), GET(AE(0) | FOLD, 0), JMP(1, 8), JMP(2, 6),
                   SET(S_L0, k.nbits), BIT(AE(0) | CRCB, 0), GET(AE(0) | CRCB | FOLD, 0), JMP(1, 13), HALT});
        t.mapx(0, TB::map(0));
        const char* msg = "123456789";
        for (int i = 0; i < 8; i++) t.tx(0, 0, static_cast<uint8_t>(msg[i]));
        t.start(1);
        t.run(20);
        t.tx(0, 0, static_cast<uint8_t>(msg[8]));  // the ninth, after the core took one
        t.run(800);
        const long d = t.done(0, 12);
        EXPECT(d > 0, true);
        EXPECT(t.at(d).d[0].CRC, k.crc);
        EXPECT(t.at(d).d[0].r0, 0x3839);  // "89"
        EXPECT(t.at(d).d[0].O, 0xFF);
        const Debug& z = t.h.back().d[0];
        EXPECT(z.CRC, 0);  // sending and folding the CRC leaves 0
        EXPECT(z.r0, k.sent);
        EXPECT(z.flags, 0x80);
    }
}

static void test_mid_forward() {
    section = "MID forwarding and blanking";
    TB t;
    // X = uio0, Y = uio1. Address 1 sets direction X to Y, address 4 turns it round.
    t.prog(0, {SET(S_PINS, 0), DRV(A, 0, 0), SYS(TIMER), TICK(40), DRV(B, 0, 0), HALT});
    t.role(0, ROLE_MID, 1);
    t.mapx(0, TB::map(0));
    t.mapy(0, TB::map(1));
    const long c = t.now(), g = c + 4, x = g + 10, s = c + 5 + 40 + 1;
    t.stim = [&](long y) {
        t.ext_en = y <= s ? 1 : 2;                                   // the outside drives X, later Y
        t.ext_v = y <= s ? (y < x ? 1 : 0) : (y < s + 20 ? 2 : 0);   // 1, falls in x; Y: 1, falls in s+20
    };
    t.start(1);
    t.run(100);
    EXPECT(t.done(0, 1), g);
    EXPECT(t.done(0, 4), s);
    EXPECT(t.at(g + 1).o.uio_oe, 0);  // dir = 1 from g+1, so the first forwarding is at the end of g+1
    EXPECT(t.at(g + 2).o.uio_oe, 2);
    EXPECT(t.at(g + 2).o.uio_out, 2);
    // pad falls in x: s1 x+1, s2 x+2, yv x+3
    EXPECT(t.at(x + 2).o.uio_out, 2);
    EXPECT(t.at(x + 3).o.uio_out, 0);
    EXPECT(t.at(x + 3).o.uio_oe, 2);
    // Turn in s: Y released from s+1, blank 3 2 1 in s+1..s+3, first drive of X at the end of s+4.
    EXPECT(t.at(s).o.uio_oe, 2);
    for (int i = 1; i <= 4; i++) EXPECT(t.at(s + i).o.uio_oe, 0);
    EXPECT(t.at(s + 5).o.uio_oe, 1);
    EXPECT(t.at(s + 5).o.uio_out, 1);
    EXPECT(t.at(s + 22).o.uio_out, 1);
    EXPECT(t.at(s + 23).o.uio_out, 0);
    EXPECT(t.at(s + 23).d[0].flags, 0x80);  // halted long ago: forwarding goes on
}

static void test_far_first() {
    section = "far first";
    // open drain and str on pin 0: 0x101. idle 1. uio0 is the clock owner's side (near), uio1 the other (far).
    // variant 0: clock by B, bo = A after the start. variant 1: clock by A, a BIT of B before (pin 3 is not mapped) makes bo = B.
    for (int variant = 0; variant < 2; variant++) {
        TB t;
        const uint32_t O = variant ? A : B;
        t.prog(0, {SET(S_PINS, 0x101), variant ? BIT(BE(3), 0) : NOP, EDGE(O, 0, 0, 0), EDGE(O, 0, 1, 10), HALT});
        t.role(0, ROLE_MID, 1);
        t.mapx(0, TB::map(variant ? 0 : 1));
        t.mapy(0, TB::map(variant ? 1 : 0));
        const long c = t.now(), x = c + 20, d0 = x + 2, y = d0 + 20;
        t.stim = [&](long z) {
            t.ext_low = 0;
            if (z >= x && z < x + 6) t.ext_low |= 1;   // the controller pulls low in x and lets go in x+6
            if (z >= d0 + 5 && z < y) t.ext_low |= 2;  // the target stretches until y
        };
        t.start(1);
        t.run(80);
        EXPECT(t.done(0, 2), d0);  // near value 0 seen in x+2
        EXPECT(t.at(d0).o.uio_oe, 0);
        EXPECT(t.at(d0 + 1).o.uio_oe, 3);  // 0 on both sides
        EXPECT(t.at(d0 + 1).o.uio_out, 0);
        // T = 10 in d0+10: far side released from d0+11, near side still held
        EXPECT(t.at(d0 + 10).o.uio_oe, 3);
        EXPECT(t.at(d0 + 11).o.uio_oe, 1);
        // Far high in y, seen y+2: near released from y+3, high there, seen y+5
        EXPECT(t.at(y + 2).o.uio_oe, 1);
        EXPECT(t.at(y + 3).o.uio_oe, 0);
        EXPECT(t.done(0, 3), y + 5);
    }
}

// Relay bench. Near side: pins 0, 1, 2 = uio0 (clock), uio1 (data), uio4. Far side: uio2, uio3, uio5. idle = 0011.
// Pins 0 and 1 are open drain, pin 0 is the clock with str: PINS = 0x103. All lines pulled up; `low` holds lines low from
// outside. For O = B the two sides are swapped in MAPX and MAPY, so every expected number is the same.
struct Relay {
    TB t;
    uint32_t O;
    long c = 0;
    explicit Relay(uint32_t o) : O(o) {}
    void run(const std::vector<uint32_t>& prog, const std::function<uint8_t(long)>& low, int n) {
        t.prog(0, prog);
        t.role(0, ROLE_MID, 3);
        const uint32_t near_map = 0x10u | (0x11u << 5) | (0x14u << 10), far_map = 0x12u | (0x13u << 5) | (0x15u << 10);
        t.mapx(0, O == B ? far_map : near_map);
        t.mapy(0, O == B ? near_map : far_map);
        c = t.now();
        t.stim = [this, low](long z) { t.ext_low = low(z - c); };
        t.start(1);
        t.run(n);
    }
    // everything below in cycles after the run write
    long done(int pc, int nth = 0) const { return t.done(0, pc, 0, nth) < 0 ? -1 : t.done(0, pc, 0, nth) - c; }
    int oe(long k) const { return t.at(c + k).o.uio_oe; }
    int out(long k) const { return t.at(c + k).o.uio_out; }
    const Debug& st(long k) const { return t.st(0, c + k); }
    int near_d(long k) const { return O == B ? st(k).yd : st(k).xd; }
    int far_d(long k) const { return O == B ? st(k).xd : st(k).yd; }
    uint32_t bit_of(uint32_t p) const { return O == B ? BE(p) : AE(p); }
};
// uio bit masks of the bench
enum { NCLK = 1, NDAT = 2, FCLK = 4, FDAT = 8, NPIN2 = 16, FPIN2 = 32 };

static void test_relay_edge() {
    section = "relay, EDGE";
    for (uint32_t O : {A, B}) {
        // c+3 PINS, c+4 BIT: bo = O, data near to far. c+5 DRV: pin 2 far to near. EDGE v = 0 from c+6.
        // The near clock falls in 20 (low to 29), seen in 22 = d. The near data line rises in 20 as well: seen in d.
        // The far clock is held low by the target up to 39, first high in 40, seen in 42.
        // Second part: near data falls in 63. Near clock low again in 80..89. Far pin 2 falls in 25.
        Relay k(O);
        const uint32_t any = O == A ? ANY : B;  // ANY counts as A
        k.run({SET(S_PINS, 0x103), BIT(k.bit_of(1), 0), DRV(O == A ? B : A, 2, 0), EDGE(O, 0, 0, 8), BIT(k.bit_of(1), 0),
               EDGE(O, 0, 1, 12), EDGE(any, 0, 0, 8), HALT},
              [](long z) {
                  int l = 0;
                  if ((z >= 20 && z < 30) || (z >= 80 && z < 90)) l |= NCLK;
                  if (z < 20 || z >= 63) l |= NDAT;
                  if (z < 40) l |= FCLK;
                  if (z >= 25) l |= FPIN2;
                  return static_cast<uint8_t>(l);
              },
              130);
        // before: data 0 forwarded to the far side, clocks not driven
        EXPECT(k.oe(22) & (NCLK | FCLK | NDAT | FDAT), FDAT);
        // Phase 0 ends in d = 22: near clock taken low from 23, far clock released. The data rise seen in 22 is frozen out: the
        // far data stays driven 0.
        EXPECT(k.oe(23) & (NCLK | FCLK | NDAT | FDAT), NCLK | FDAT);
        EXPECT(k.oe(35) & (NCLK | FCLK | NDAT | FDAT), NCLK | FDAT);  // held after the controller let go in 30
        // Pin 2 goes far to near: not frozen. Far falls in 25, seen in 27, near side 0 from 28.
        EXPECT(k.out(27) & NPIN2, NPIN2);
        EXPECT(k.out(28) & NPIN2, 0);
        EXPECT(k.oe(28) & NPIN2, NPIN2);
        // Phase 1 ends in 42 with an event: T = 1 in 43. Phase 2: T = 8 in 50: far clock 0 from 51, done.
        EXPECT(k.st(43).T, 1);
        EXPECT(k.oe(50) & FCLK, 0);
        EXPECT(k.oe(51) & (NCLK | FCLK), NCLK | FCLK);
        EXPECT(k.done(3), 50);
        EXPECT(k.st(51).T, 1);
        // BIT in 51 sets the direction again, forwarding at the end of 52: far data released (1) from 53
        EXPECT(k.oe(52) & FDAT, FDAT);
        EXPECT(k.oe(53) & FDAT, 0);
        // EDGE v = 1 from 52, tgo in 50 + 12 = 62: near clock released from 63, high there, seen in 65: done.
        // The far clock stays low all the time.
        EXPECT(k.oe(62) & NCLK, NCLK);
        EXPECT(k.oe(63) & (NCLK | FCLK), FCLK);
        EXPECT(k.done(5), 65);
        // The near data falls in 63, seen in 65, the cycle of the freeze: never forwarded.
        EXPECT(k.oe(66) & FDAT, 0);
        EXPECT(k.oe(80) & FDAT, 0);
        // Next EDGE v = 0: near low in 80, seen in 82. Far clock released from 83, high there, seen in 85 (event), T = 8 in 93.
        EXPECT(k.oe(82) & (NCLK | FCLK), FCLK);
        EXPECT(k.oe(83) & (NCLK | FCLK), NCLK);
        EXPECT(k.st(86).T, 1);
        EXPECT(k.done(6), 93);
        EXPECT(k.oe(94) & (NCLK | FCLK), NCLK | FCLK);
    }
}

static void test_relay_choice() {
    section = "relay, CHOICE";
    // PINS c+3, BIT c+4 (data near to far), DRV c+5 (clock near to far, so the far side is driven with 1 = not low, d = 1).
    // CHOICE from c+6. The edge comes in 20, seen in d = 22. The target holds the far clock low up to 39: seen high in 42.
    // Event in 42, T = 8 in 50: done. Targets: outcome 0: 4 in 51, outcome 1: 5 in 52, outcome 2: 6 in 52.
    // 5 jumps to 9: osel[0] = 0 there (osel 2), so 10. 6 jumps to 12: osel[0] = 1 (osel 3), so 14.
    for (uint32_t O : {A, B, ANY})
        for (int outcome = 0; outcome < 3; outcome++) {
            Relay k(O);
            k.run({SET(S_PINS, 0x103), BIT(k.bit_of(1), 0), DRV(O, 0, 0), CHOICE(O, 0, 0, 1, 8), JMP(0, 7), JMP(0, 9), JMP(0, 12),
                   EDGE(O, 0, 0, 8), HALT, JMP(15, 11), HALT, HALT, JMP(15, 14), HALT, HALT},
                  [outcome](long z) {
                      int l = 0;
                      if (outcome == 0 && z >= 20 && z < 30) l |= NCLK;
                      if (outcome == 0 && z >= 20) l |= NDAT;  // both fall: the clock counts first
                      if (outcome == 1 && z < 20) l |= NDAT;
                      if (outcome == 2 && z >= 20) l |= NDAT;
                      if (z < 40) l |= FCLK;
                      return static_cast<uint8_t>(l);
                  },
                  80);
            const int data0 = outcome == 1 ? FDAT : 0;  // old data on the far side: 0 only before a rise
            // phase 0
            EXPECT(k.far_d(22) & 3, 3);
            EXPECT(k.near_d(22) & 3, 0);
            EXPECT(k.oe(22) & 15, data0);
            // From 23: near clock taken low only for outcome 0, far clock released, data frozen at the old value.
            EXPECT(k.far_d(23) & 3, 2);
            EXPECT(k.near_d(23) & 3, outcome == 0 ? 1 : 0);
            for (long z : {23, 35, 50}) EXPECT(k.oe(z) & 15, data0 | (outcome == 0 ? NCLK : 0));
            // phase 1 to 2
            EXPECT(k.st(42).T != 1 && k.st(43).T == 1, true);
            // phase 2
            EXPECT(k.done(3), 50);
            EXPECT(k.st(51).T, 1);
            // outcome 0: far clock 0. 1: far data 1 = released. 2: far data 0.
            const int after = outcome == 0 ? NCLK | FCLK : outcome == 1 ? 0 : FDAT;
            EXPECT(k.oe(51) & 15, after);
            EXPECT(k.oe(75) & 15, after);
            EXPECT(k.far_d(51) & 3, outcome == 0 ? 3 : 2);
            EXPECT(k.done(4), outcome == 0 ? 51 : -1);
            // Outcome 0 goes on with a second relay in 53, which must start in phase 0. The chip still holds the near clock low, so
            // the far clock is released from 54, seen high in 56 (event), T = 8 in 64.
            EXPECT(k.done(7), outcome == 0 ? 64 : -1);
            EXPECT(k.done(5), outcome == 1 ? 52 : -1);
            EXPECT(k.done(6), outcome == 2 ? 52 : -1);
            EXPECT(k.done(10), outcome == 1 ? 55 : -1);
            EXPECT(k.done(14), outcome == 2 ? 56 : -1);
        }
}

static void test_relay_timeout() {
    section = "relay, timeout";
    // 0 JMP(tmof) in c+3, 1 PINS c+4, 2 TMO = 40 c+5, 3 BIT c+6, 4 EDGE from c+7. No event so far: T = x - 2.
    // The near clock is low in 20..29, seen in d = 22: phase 1 from 23.
    for (int phase = 1; phase <= 2; phase++) {
        // phase 1: the far clock is held low up to 59: T = 40 in 42.
        // phase 2: the far clock is high: seen in 23, event, ts = 200 never comes, T = 40 in 23 + 40 = 63.
        Relay k(A);
        const long to = phase == 1 ? 42 : 63;
        k.run({JMP(7, 10), SET(S_PINS, 0x103), SET(S_TMO, 40), BIT(AE(1), 0), EDGE(A, 0, 0, phase == 1 ? 8 : 200) | TMO_EN, HALT,
               HALT, HALT, HALT, HALT, EDGE(A, 0, 0, 8), HALT},
              [phase](long z) {
                  int l = 0;
                  if ((z >= 20 && z < 30) || z >= 90) l |= NCLK;
                  if (phase == 1 && z < 60) l |= FCLK;
                  return static_cast<uint8_t>(l);
              },
              130);
        EXPECT(k.st(to).xd, 1);  // the near clock is held
        EXPECT(k.st(to).yd, 2);  // frozen data
        EXPECT(k.st(to).flags, 0);
        EXPECT(k.st(to + 1).xd | k.st(to + 1).yd, 0);
        EXPECT(k.st(to + 1).flags, 0x10);
        EXPECT(k.st(to + 1).T, 1);
        EXPECT(k.done(4), to);
        EXPECT(k.done(0, 1), to + 2);
        // Address 10 is a new relay and starts in phase 0: it waits for the near fall in 90, seen in 92. Far clock high: event in
        // 93, T = 8 in 101.
        EXPECT(k.st(92).xd, 0);
        EXPECT(k.st(93).xd, 1);
        EXPECT(k.st(101).yd, 0);
        EXPECT(k.st(102).yd, 1);
        EXPECT(k.done(10), 101);
    }
}

static void test_relay_owner() {
    section = "relay, bo";
    // EDGE v = 0 by A: a relay takes only X first, far first drives both sides at once.
    // 0: bo = 0 after the start. 1: BIT of B. 2: BIT of B, then frame. 3: BIT of A and B counts as A. 4: the last BIT counts.
    const std::vector<uint32_t> before[5] = {{NOP, NOP},
                                             {BIT(BE(3), 0), NOP},
                                             {BIT(BE(3), 0), SYS(FRAME)},
                                             {BIT(BE(3), 0), BIT(AE(2) | BE(3), 0)},
                                             {BIT(AE(3), 0), BIT(BE(3), 0)}};
    const int far_too[5] = {0, 1, 0, 0, 1};
    for (int i = 0; i < 5; i++) {
        Relay k(A);
        k.run({SET(S_PINS, 0x103), before[i][0], before[i][1], EDGE(A, 0, 0, 0), HALT},
              [](long z) { return static_cast<uint8_t>(z >= 20 ? NCLK : 0); }, 40);
        EXPECT(k.st(23).xd & 1, 1);
        EXPECT(k.st(23).yd & 1, far_too[i]);
        // the relay goes on: far clock high seen in 23, ts = 0 is met in 24
        EXPECT(k.done(3), far_too[i] ? 22 : 24);
        EXPECT(k.st(25).yd & 1, 1);
    }
}

static void test_rules() {
    section = "rules";
    const uint32_t EN = 1u << 21, DENY = 1u << 20;
    for (uint32_t role : {ROLE_A, ROLE_MON, ROLE_MID}) {
        TB t;
        // 1: tag 3, 0x5A, hits the deny rule 5x. 2: tag 4, 0x11 allowed. 3: tag 4, 0x12 not allowed, check only.
        // 4: tag 5 has no rule. 5: tag 3, 0x6A does not hit.
        t.prog(0, {DRV(A, 0, 0), PUSH(3, 4, 0x5A), PUSH(4, 4, 0x11), PUSH(4, 4, 0x12) | (1u << 19), PUSH(5, 4, 0xFF),
                   PUSH(3, 4, 0x6A), PUSH(6, 7), HALT});
        t.role(0, role);
        t.mapx(0, TB::map(0));
        t.wr(TB::reg(0, 3), 0x0078);  // tags 3, 4, 5, 6
        t.wr(TB::reg(0, 8), EN | DENY | (3u << 16) | (0xF0u << 8) | 0x50);
        t.wr(TB::reg(0, 11), EN | (4u << 16) | (0xFFu << 8) | 0x11);
        const long c = t.start(1);
        t.run(20);
        const Rec& v = t.at(c + 4);  // the cycle of the first PUSH
        EXPECT(v.d[0].done, true);
        EXPECT(v.d[0].pc, 1);
        EXPECT(v.o.irq, false);
        EXPECT(t.at(c + 5).o.irq, true);
        const uint32_t bl = role == ROLE_MID ? 0x1000 : 0;  // blocked, old value
        EXPECT(v.d[0].role, role == ROLE_A ? ROLE_MON : role);
        EXPECT(v.d[0].flags, role == ROLE_A ? 0 : role == ROLE_MON ? 0x20 : 0x21);
        EXPECT(t.at(c + 4).o.uio_oe, role == ROLE_A ? 1 : 0);
        EXPECT(t.at(c + 5).o.uio_oe, 0);
        // A is MON after the first hit, so the violation of address 3 sets its alert too
        EXPECT(t.at(c + 6).d[0].flags, role == ROLE_MID ? 0x21 : 0x20);
        EXPECT(t.rd(TB::reg(0, 5)), 0x1235A);  // valid, viol, blocked = 0, tag 3
        EXPECT(t.rd(TB::reg(0, 5)), 0x10411 | bl);
        EXPECT(t.rd(TB::reg(0, 5)), 0x105FF | bl);
        EXPECT(t.rd(TB::reg(0, 5)), 0x1036A | bl);
        // src 7 = {role, blocked, lost, lerr, eop, tmof, CRC = 0}: MON 10000001, MID 11100001
        EXPECT(t.rd(TB::reg(0, 5)), role == ROLE_MID ? 0x116E1 : 0x10681);
        EXPECT(t.rd(TB::reg(0, 5)), 0);
        // the alert keeps irq up until the status register is written
        const long s = t.now();
        t.wr(TB::reg(0, 6), 0);
        t.run(1);
        EXPECT(t.at(s).o.irq, true);
        EXPECT(t.at(s + 1).o.irq, false);
    }
}

static void test_blocked_release() {
    section = "blocked";
    TB t;
    t.prog(0, {SET(S_PINS, 0), DRV(A, 0, 0), TICK(20), PUSH(3, 4, 0), TICK(50, KEEP), SYS(FRAME), HALT});
    t.role(0, ROLE_MID, 1);
    t.mapx(0, TB::map(0));
    t.mapy(0, TB::map(1));
    t.wr(TB::reg(0, 8), (3u << 20) | (3u << 16));  // deny everything with tag 3
    t.ext_en = 1;
    t.ext_v = 0;
    t.start(1);
    t.run(100);
    const long b = t.done(0, 3), fr = t.done(0, 5);
    EXPECT(t.at(b).o.uio_oe, 2);  // still forwarding in the cycle of the PUSH
    bool quiet = true;
    for (long i = b + 1; i <= fr + 1; i++) quiet = quiet && t.at(i).o.uio_oe == 0 && t.at(i).d[0].yv == (i <= fr ? 1 : 0);
    // blocked is 0 from fr+1, the forwarding drive at the end of fr+1 is on the pad in fr+2
    EXPECT(quiet, true);
    EXPECT(t.at(fr + 2).o.uio_oe, 2);
    EXPECT(t.at(fr + 2).d[0].flags, 0xA0);  // halted, alert stays
}

static void test_lost_arbitration() {
    section = "lost arbitration";
    TB t;
    t.prog(0, {SET(S_PINS, 0x001), LOADI(A, 0, 0x40), SYS(TIMER), BIT(AE(0), 2), GET(AE(0) | ARB, 10), BIT(AE(0), 12),
               GET(AE(0) | ARB, 20), PUSH(0, 7), DRV(A, 0, 0), HALT});
    t.role(0, ROLE_A, 1);
    t.mapx(0, TB::map(0));
    t.wr(TB::reg(0, 3), 1);
    t.ext_low = 1;  // somebody else sends 0 all the time
    t.start(1);
    t.run(60);
    const long g1 = t.done(0, 4), g2 = t.done(0, 6);
    EXPECT(t.at(g1).d[0].flags, 0);  // sent 0, saw 0
    EXPECT(t.at(g1).d[0].role, ROLE_A);
    EXPECT(t.at(g2 - 1).d[0].xd, 1);
    EXPECT(t.at(g2).d[0].flags, 0x02);  // sent 1, saw 0
    EXPECT(t.at(g2).d[0].role, ROLE_MON);
    EXPECT(t.at(g2).d[0].xd, 0);
    EXPECT(t.at(g2).d[0].xv, 1);  // idle
    EXPECT(t.at(g2).d[0].r0, 0);  // the committed bit is the one on the line
    EXPECT(t.h.back().d[0].xd, 0);  // DRV as MON only releases
    EXPECT(t.rd(TB::reg(0, 5)), 0x10091);  // {role 2, blocked 0, lost 1, 0, 0, 0, CRC = 0} = 1001 0001
}

static void test_tracking() {
    section = "tracking";
    {
        TB t;
        t.prog(0, {SYS(1u << 6), TICK(K(0)), TICK(5), HALT, NOP});
        t.prog(0, {SET(S_K0, 1000), JMP(0, 10)});
        t.prog(0, {SYS(1u << 6), TICK(K(0)), TICK(5), HALT}, 10);
        t.role(0, ROLE_MON);
        t.mapx(0, TB::map(0));
        const long c = t.now(), x = c + 30;
        t.stim = [&](long z) { t.ext_low = z >= x ? 1 : 0; };
        t.start(1);
        t.run(60);
        EXPECT(t.done(0, 11), x + 2);  // the change is seen in x+2 and ends the TICK
        EXPECT(t.st(0, x + 3).T, 1);
        EXPECT(t.done(0, 12), x + 7);
    }
    {
        // Role A driving the pin itself: its own edge is no track event. The edge is seen at e+4, T just goes on to 20.
        TB t;
        t.prog(0, {DRV(A, 0, 0), SYS(1u << 6), TICK(10), DRV(A, 0, 1), TICK(20), HALT});
        t.mapx(0, TB::map(0));
        t.start(1);
        t.run(60);
        EXPECT(t.done(0, 4), t.done(0, 2) + 20);
    }
}

static void test_two_owners() {
    section = "two owners in one BIT / GET";
    {
        // Full duplex: A sends on pin 0, B on pin 1. LOAD exists once per owner; each core only obeys its own.
        TB t;
        const std::vector<uint32_t> p = {SYS(TIMER), LOADI(A, 0, 0x9C), LOADI(B, 0, 0x35), SET(S_L0, 8),
                                         BIT(AE(0) | BE(1), 6), GET(AE(0) | BE(1), 12), TICK(16, LP(1, 4)), HALT};
        for (uint32_t core = 0; core < 2; core++) {
            t.prog(core, p);
            t.role(core, core);
            t.mapx(core, TB::map(0, 1));
        }
        t.start(3);
        t.run(200);
        for (int core = 0; core < 2; core++) {
            EXPECT(t.h.back().d[core].r0, 0x9C);
            EXPECT(t.h.back().d[core].r1, 0x35);
            EXPECT(t.h.back().d[core].xd, core == 0 ? 1 : 2);  // each drives only its own pin
        }
    }
    {
        // Both owners on pin 0: B's action wins. Role A: B is the other side, so pin 0 is released. Role B: driven.
        for (uint32_t role = 0; role < 2; role++) {
            TB t;
            t.prog(0, {DRV(A, 0, 1), DRV(B, 0, 1), LOADI(role, 0, 0x80), DRV(role, 0, 1), BIT(AE(0) | BE(0), 0), HALT});
            t.role(0, role);
            t.start(1);
            t.run(20);
            EXPECT(t.at(t.done(0, 3)).d[0].xd, 1);
            EXPECT(t.at(t.done(0, 4)).d[0].xd, role == ROLE_A ? 0 : 1);
        }
    }
}

static void test_mid_replace() {
    section = "MID replacement";
    TB t;
    // X = uio0 sends 0 forever. The FIFO item with sel 1 replaces the byte by 0xA5, the next one (sel 0) does not.
    t.prog(0, {SET(S_PINS, 0), DRV(A, 0, 0), LOADF(A, 1), SET(S_L0, 8), SYS(TIMER), BIT(AE(0), 2), GET(AE(0) | FOLD, 8),
               TICK(10, LP(1, 5)), BIT(AE(0) | CRCB, 2), GET(AE(0) | CRCB, 8), LOADF(A, 0), BIT(AE(0), 12), HALT});
    t.role(0, ROLE_MID, 1);
    t.mapx(0, TB::map(0));
    t.mapy(0, TB::map(1));
    t.tx(0, 1, 0xA5);
    t.tx(0, 0, 0xFF);
    t.ext_en = 1;
    t.ext_v = 0;
    t.start(1);
    t.run(140);
    std::string y;
    for (const Rec& r : t.h)
        if (r.d[0].done && r.d[0].pc == 6) y += (r.o.uio_oe == 2) ? ((r.o.uio_out & 2) ? '1' : '0') : 'z';
    EXPECT(y, "10100101");
    EXPECT(t.at(t.done(0, 7, 0, 7)).d[0].r0, 0xA5);  // what went out, not what came in
    // mod[A] = 1: the CRC bit is the chip's own. POLY = 0, so CRC = 0 after the shifts and the bit is 0; the pin is still
    // driven on Y and dir is 0. After LOAD with sel 0, rep = 0: BIT turns to forwarding, first drive one cycle later.
    EXPECT(t.at(t.done(0, 8)).d[0].yd, 1);
    EXPECT(t.rd(TB::reg(0, 6)) >> 24, 0);  // both items popped
    const long s = t.done(0, 11);
    EXPECT(t.at(s).d[0].yd, 1);      // setdir releases only the source side (X)
    EXPECT(t.at(s + 1).d[0].yd, 1);
    EXPECT(t.at(s + 1).d[0].yv, 0);  // now X's 0
}

static void test_timeout() {
    section = "timeout";
    TB t;
    t.prog(0, {JMP(7, 10), SET(S_TMO, 50), SYS(TIMER), EDGE(B, 0, 1, 0, TMO_EN)});
    t.prog(0, {HALT}, 10);
    t.mapx(0, TB::map(0));
    t.pull = 0;
    const long c = t.start(1);
    t.run(80);
    const long e = c + 5;
    EXPECT(t.at(e + 49).d[0].flags, 0);
    EXPECT(t.at(e + 50).d[0].flags, 0x10);
    EXPECT(t.st(0, e + 51).T, 1);
    EXPECT(t.done(0, 0, c + 4), e + 52);  // a jump to address 0
    EXPECT(t.done(0, 10), e + 54);
}

static void test_uo_pins() {
    section = "uo pins";
    TB t;
    // pin 0 -> index 10 = uo[2], pin 1 -> index 12 = uo[4], pin 2 -> index 8 = uo[0], pin 3 -> index 9 = uo[1]
    t.prog(0, {DRV(A, 0, 1), DRV(A, 1, 1), DRV(A, 2, 1), DRV(A, 3, 1), HALT});
    t.mapx(0, 0x10u | 10 | ((0x10u | 12) << 5) | ((0x10u | 8) << 10) | ((0x10u | 9) << 15));
    t.start(1);
    t.run(10);
    EXPECT(t.h.back().o.uo_out, 0x04);  // uo[4] belongs to the gate, uo[1:0] are never writable
    t.wr(0x2003, 2);
    t.run(1);
    EXPECT(t.h.back().o.uo_out, 0x14);
    EXPECT(t.rd(0x2003), 2);
    // A second mapping of uo[2], from a stopped core with idle = 0: the AND gives 0. idle = 1 written in w: v = 1 from w+2.
    t.mapx(1, TB::map(10));
    t.run(1);
    EXPECT(t.h.back().o.uo_out, 0x10);
    const long w = t.now();
    t.role(1, ROLE_A, 1);
    t.run(2);
    EXPECT(t.at(w + 1).o.uo_out, 0x10);
    EXPECT(t.at(w + 2).o.uo_out, 0x14);
}

static void test_bus() {
    section = "bus";
    TB t;
    EXPECT(t.rd(0x2002), 0x424E4331);
    t.prog(1, {0x12345678, 0x9ABCDEF0});
    EXPECT(t.rd(0x0100), 0);  // the word comes one cycle later
    EXPECT(t.rd(0x0101), 0x12345678);
    EXPECT(t.cycle(), 0x9ABCDEF0);
    EXPECT(t.cycle(), 0);
    // TX: ninth item ignored. RX: 17th sets ovf and is lost.
    for (uint32_t i = 0; i < 9; i++) t.tx(1, 0, i);
    t.wr(TB::reg(1, 3), 1);
    t.prog(1, {SET(S_L0, 17), PUSH(0, 4, 0x77), JMP(1, 1), HALT});
    t.role(1, ROLE_MON, 0xA);
    EXPECT(t.rd(TB::reg(1, 0)), 0xA2);
    EXPECT(t.rd(TB::reg(1, 0x50)), 0xA2);  // a[7:4] is ignored
    t.start(2);
    t.run(80);
    // TX 8, RX 16, run, halted, ovf, role 2
    EXPECT(t.rd(TB::reg(1, 6)), (8u << 24) | (16u << 16) | (1u << 15) | (1u << 14) | (1u << 13) | (2u << 5));
    EXPECT(t.rd(0x2000), 2);
    EXPECT(t.rd(TB::reg(1, 5)), 0x10077);
    EXPECT(t.rd(TB::reg(1, 6)) >> 16 & 31, 15);
    t.wr(TB::reg(1, 7), 0);
    t.wr(TB::reg(1, 6), 0);
    EXPECT(t.rd(TB::reg(1, 6)), (1u << 15) | (1u << 14) | (2u << 5));
    t.wr(0x0100, 0x5555AAAA);  // ignored while running
    t.start(0);
    t.rd(0x0100);
    EXPECT(t.cycle(), SET(S_L0, 17));
    // space 2 reg 1: s2 of the inputs, two cycles after the pads
    t.ui = 0xC3;
    t.cycle();
    t.ui = 0;
    t.cycle();
    EXPECT(t.rd(0x2001) >> 8 & 0xFF, 0xC3);
    EXPECT(t.rd(0x2001) >> 8 & 0xFF, 0);
}

static void test_fifo_collisions() {
    section = "same-cycle collisions";
    TB t;
    // T = x - (c+2) up to the TICK in c+22; then each TICK(20) is 20 cycles after the last one.
    t.prog(0, {TICK(20), LOADF(A, 0), TICK(20), PUSH(0, 4, 1), TICK(20), SYS(4), HALT});
    t.wr(TB::reg(0, 3), 1);
    for (uint32_t i = 0; i < 8; i++) t.tx(0, 0, i);
    const long c = t.start(1);
    t.run(22);
    EXPECT(t.now(), c + 23);
    t.tx(0, 0, 0x99);  // c+23: full at the start of the cycle, so dropped although the LOAD pops in the same cycle
    EXPECT(t.at(c + 23).d[0].pc, 1);
    EXPECT(t.rd(TB::reg(0, 6)) >> 24, 7);
    t.run(18);
    EXPECT(t.now(), c + 43);
    t.wr(TB::reg(0, 7), 0);  // c+43: the flush wins over the PUSH
    EXPECT(t.at(c + 43).d[0].pc, 3);
    EXPECT(t.rd(TB::reg(0, 6)) >> 16, 0);
    t.run(18);
    EXPECT(t.now(), c + 63);
    t.wr(TB::reg(0, 6), 0);  // c+63: the alert set by SYS in the same cycle stays
    EXPECT(t.at(c + 63).d[0].pc, 5);
    EXPECT(t.at(c + 63).d[0].flags, 0x20);
    t.wr(TB::reg(0, 6), 0);
    EXPECT(t.h.back().d[0].flags & 0x20, 0);
}

static void test_edge_mid_any() {
    section = "EDGE as MID, ANY";
    // X = uio0, Y = uio1, lines pulled up. An edge in x is seen in x+2; dir is new in x+3, so the first forwarding drive is on
    // the pad in x+4. Falling lines: 1 = X only, 2 = Y only, 3 = both.
    for (int fall = 1; fall <= 3; fall++) {
        TB t;
        t.prog(0, {EDGE(fall == 1 ? 3 : 2, 0, 0, 0), HALT});  // O = 2 and 3 are both ANY
        t.role(0, ROLE_MID, 1);
        t.mapx(0, TB::map(0));
        t.mapy(0, TB::map(1));
        const long x = t.now() + 20;
        t.stim = [&](long z) { t.ext_low = z >= x ? static_cast<uint8_t>(fall) : 0; };
        t.start(1);
        t.run(40);
        EXPECT(t.done(0, 0), x + 2);
        EXPECT(t.st(0, x + 3).T, 1);  // event
        EXPECT(t.at(x + 3).o.uio_oe, 0);
        EXPECT(t.at(x + 4).o.uio_oe, fall == 2 ? 1 : 2);  // Y only: Y to X. Otherwise X wins: X to Y.
        EXPECT(t.at(x + 4).o.uio_out, 0);
    }
    // str = 1, far first (bo = B, ANY counts as A): near(ANY) = X. Y falling alone in x does nothing; X falling in x+10 completes
    // in x+12 and both sides are held.
    TB t;
    t.prog(0, {SET(S_PINS, 0x101), BIT(BE(3), 0), EDGE(ANY, 0, 0, 0), HALT});
    t.role(0, ROLE_MID, 1);
    t.mapx(0, TB::map(0));
    t.mapy(0, TB::map(1));
    const long x = t.now() + 20;
    t.stim = [&](long z) { t.ext_low = static_cast<uint8_t>((z >= x ? 2 : 0) | (z >= x + 10 ? 1 : 0)); };
    t.start(1);
    t.run(50);
    EXPECT(t.done(0, 2), x + 12);
    EXPECT(t.at(x + 12).o.uio_oe, 0);
    EXPECT(t.at(x + 13).o.uio_oe, 3);
    EXPECT(t.at(x + 13).o.uio_out, 0);
}

static void test_choice_mid() {
    section = "CHOICE as MID";
    // Pin 0 = p, pin 1 = q, v = 0. X = uio0, uio1. Y = uio2, uio3. The near side of O = B is Y.
    // Program: 0 CHOICE, 1 / 2 / 3 = outcome 0 / 1 / 2. `before` and `after` are the near side's {q, p}, changing in x.
    struct Case {
        uint32_t O;
        uint8_t before, after;
        int outcome;
    };
    const Case cases[] = {{A, 3, 1, 2}, {A, 1, 3, 1}, {A, 3, 2, 0}, {A, 3, 0, 0},  // both fall: p counts first
                          {B, 3, 1, 2}, {B, 1, 3, 1}, {B, 3, 2, 0}, {3, 3, 1, 2}};
    for (const Case& k : cases) {
        TB t;
        t.prog(0, {CHOICE(k.O, 0, 0, 1, 0), HALT, HALT, HALT});
        t.role(0, ROLE_MID, 3);
        t.mapx(0, TB::map(0, 1));
        t.mapy(0, TB::map(2, 3));
        const int lo = k.O == B ? 2 : 0;
        const long c = t.now(), x = c + 20;
        t.stim = [&](long z) {
            t.ext_en = static_cast<uint8_t>(3 << lo);
            t.ext_v = static_cast<uint8_t>((z < x ? k.before : k.after) << lo);
        };
        t.start(1);
        t.run(40);
        const uint8_t other = static_cast<uint8_t>(3 << (2 - lo));
        // setdir in c+3, dir in c+4, forwarding on the pads in c+5
        EXPECT(t.at(c + 4).o.uio_oe, 0);
        EXPECT(t.at(c + 5).o.uio_oe, other);
        EXPECT(t.at(c + 5).o.uio_out, k.before << (2 - lo));
        EXPECT(t.done(0, 0), x + 2);
        for (int o = 0; o < 3; o++) EXPECT(t.done(0, 1 + o), o != k.outcome ? -1 : o == 0 ? x + 3 : x + 4);
        EXPECT(t.at(x + 2).o.uio_out, k.before << (2 - lo));
        EXPECT(t.at(x + 3).o.uio_out, k.after << (2 - lo));
        EXPECT(t.st(0, x + 3).T, 1);
    }
    {
        // str[0] = od[0] = 1, far first (bo = B): p is not forwarded; outcome 0 holds it low on both sides. q (pushed to 1 on X) is forwarded.
        TB t;
        t.prog(0, {SET(S_PINS, 0x101), BIT(BE(3), 0), CHOICE(A, 0, 0, 1, 0), HALT, HALT, HALT});
        t.role(0, ROLE_MID, 3);
        t.mapx(0, TB::map(0, 1));
        t.mapy(0, TB::map(2, 3));
        const long x = t.now() + 20;
        t.stim = [&](long z) { t.ext_low = z >= x && z < x + 2 ? 1 : 0; };
        t.start(1);
        t.run(40);
        EXPECT(t.done(0, 2), x + 2);
        EXPECT(t.done(0, 3), x + 3);
        EXPECT(t.at(x + 2).o.uio_oe, 0x8);
        EXPECT(t.at(x + 3).o.uio_oe, 0xD);
        EXPECT(t.at(x + 3).o.uio_out, 0x8);
        EXPECT(t.h.back().o.uio_oe, 0xD);  // still held after the controller let go
    }
    {
        // str[0] = 1, v = 1, p already 1: outcome 0 at once (c+4), and p is not driven on either side. 10(7)
        TB t;
        t.prog(0, {SET(S_PINS, 0x100), CHOICE(A, 0, 1, 1, 0), HALT, HALT, HALT});
        t.role(0, ROLE_MID, 3);
        t.mapx(0, TB::map(0, 1));
        t.mapy(0, TB::map(2, 3));
        const long c = t.start(1);
        t.run(20);
        EXPECT(t.done(0, 1), c + 4);
        EXPECT(t.done(0, 2), c + 5);
        EXPECT(t.h.back().o.uio_oe, 0x8);
    }
    {
        // Timeout: T = x - (c+2), so T = 20 in c+22. Everything is released from c+23, address 0 runs in c+24.
        TB t;
        t.prog(0, {JMP(7, 10), SET(S_TMO, 20), CHOICE(A, 0, 0, 1, 0) | TMO_EN});
        t.prog(0, {HALT}, 10);
        t.role(0, ROLE_MID, 3);
        t.mapx(0, TB::map(0, 1));
        t.mapy(0, TB::map(2, 3));
        const long c = t.start(1);
        t.run(40);
        EXPECT(t.at(c + 22).o.uio_oe, 0xC);
        EXPECT(t.at(c + 21).d[0].flags, 0);
        EXPECT(t.at(c + 22).d[0].flags, 0x10);
        EXPECT(t.at(c + 23).o.uio_oe, 0);
        EXPECT(t.done(0, 0, c + 4), c + 24);
        EXPECT(t.done(0, 10), c + 26);
        EXPECT(t.h.back().o.uio_oe, 0);  // dir = 0: no forwarding any more
    }
}

static void test_load_rev() {
    section = "LOAD rev";
    const uint32_t REV = 1u << 23;
    {
        // 0x2C = 0010 1100, reversed 0011 0100 = 0x34. `val` is never reversed. sel 1 and isel 1 show in JMP osel[0].
        TB t;
        t.prog(0, {LOADF(A, 1, 1), JMP(15, 4), HALT, HALT, LOADI(A, 0, 0x2C) | REV, JMP(15, 3), LOADF(A, 0, 1) | f(1, 8) | 0x2C,
                   JMP(15, 9), HALT, LOADF(B, 1, 1), HALT});
        t.tx(0, 1, 0x2C);
        t.start(1);
        t.run(30);
        EXPECT(t.at(t.done(0, 0)).d[0].O, 0x34);
        EXPECT(t.done(0, 4) > 0, true);                    // osel = 1 from the item
        EXPECT(t.at(t.done(0, 4)).d[0].O, 0x2C);           // imm
        EXPECT(t.done(0, 6) > 0, true);                    // osel = 0 from isel
        EXPECT(t.at(t.done(0, 6)).d[0].O, 0x2C);           // FIFO empty, wait = 0: val, isel
        EXPECT(t.done(0, 10), t.done(0, 9) + 1);           // B's LOAD does nothing for A, even with wait = 1
        EXPECT(t.done(0, 9), t.done(0, 7) + 2);            // osel = 1 from isel
    }
    {
        // MID, O = 3 (ANY counts as A), rev. O = 0x34 with rep = 1, ro = A, mod[A] = 1:
        // the byte of A (pin 0) and the CRC of A (pin 1) are the chip's own, driven on Y in the same cycle as the BIT.
        // B (pin 2) is not replaced: setdir, and the forwarding drive on X one cycle later.
        TB t;
        t.prog(0, {LOADF(3, 0, 1), BIT(AE(0), 0), BIT(AE(1) | CRCB, 0), BIT(BE(2), 0), HALT});
        t.role(0, ROLE_MID);
        t.tx(0, 1, 0x2C);
        const long c = t.start(1);
        t.run(10);
        EXPECT(t.at(c + 3).d[0].O, 0x34);
        EXPECT(t.at(c + 4).d[0].yd, 1);
        EXPECT(t.at(c + 5).d[0].yd, 3);
        EXPECT(t.at(c + 6).d[0].xd, 0);
        EXPECT(t.at(c + 7).d[0].xd, 4);
        EXPECT(t.at(c + 7).d[0].yd, 3);
    }
}

static void test_sys_l1() {
    section = "SYS [11] to [13]";
    // MON with nothing mapped: lx = idle, so pin 1 (idle 1) reads 1 and pin 0 reads 0. r0 = 1 1011 0111 = 0x1B7 from A's bits,
    // r1 = 1 0101 1100 = 0x15C from B's.
    std::vector<uint32_t> p;
    for (int i = 8; i >= 0; i--) p.push_back(GET(AE(bit(0x1B7, i)) | BE(bit(0x15C, i)), 0));
    const uint32_t R0 = 1u << 11, R1 = 1u << 12, LOW4 = 1u << 13;
    for (uint32_t w : {R0, R0 | LOW4, R1, R1 | LOW4, R0 | R1, R0 | CLR_R}) p.push_back(SYS(w));
    p.push_back(HALT);
    TB t;
    t.prog(0, p);
    t.role(0, ROLE_MON, 2);
    const long c = t.start(1);
    t.run(30);
    EXPECT(t.at(c + 11).d[0].r0, 0x1B7);  // ninth GET
    EXPECT(t.at(c + 11).d[0].r1, 0x15C);
    const int want[6] = {0xB7, 0x07, 0x5C, 0x0C, 0x5C /* [12] wins */, 0xB7 /* the old r0 */};
    for (int i = 0; i < 6; i++) EXPECT(t.at(c + 12 + i).d[0].L1, want[i]);
    EXPECT(t.at(c + 17).d[0].r0, 0);
    EXPECT(t.at(c + 17).d[0].r1, 0);
}

static void test_jr() {
    section = "JR";
    TB t;
    // r0 = 0 after reset: (0 & F0) = (val & F0)
    t.prog(0, {JR(0, 0, 0xF0, 3, 0x0F), HALT, HALT, JR(0, 0, 0xF0, 6, 0x10), JR(1, 1, 0xFF, 6, 0x01), HALT, HALT});
    const long c = t.start(1);
    t.run(20);
    EXPECT(t.done(0, 0), c + 3);
    EXPECT(t.done(0, 3), c + 5);  // jumped
    EXPECT(t.done(0, 4), c + 6);  // not equal: no jump
    EXPECT(t.done(0, 6), c + 8);  // not equal, inverted: jump
}

static const uint32_t LISTEN = 1u << 15, SOLO = 1u << 21, TAKE = 0x10;

static void test_sys_new() {
    section = "SYS [15] [17] [18]";
    {
        // L1 := O, masked with [13], wins over [12] and [11]. r0 = r1 = 0.
        TB t;
        const uint32_t O1 = 1u << 17, LOW4 = 1u << 13, R0R1 = 3u << 11;
        t.prog(0, {LOADI(A, 0, 0xB7), SYS(O1), SYS(O1 | LOW4), SYS(O1 | R0R1), SYS(R0R1), HALT});
        const long c = t.start(1);
        t.run(12);
        const int want[4] = {0xB7, 0x07, 0xB7, 0};
        for (int i = 0; i < 4; i++) EXPECT(t.at(c + 4 + i).d[0].L1, want[i]);
    }
    {
        // T = x - (c+2): the TICK ends in c+12 with TC := 10. In c+13 K0 := TC takes the old TC (10), while the timer event of
        // the same instruction makes TC := 1. The next TICK waits K0 = 10 from c+13.
        TB t;
        t.prog(0, {TICK(10), SYS((1u << 18) | TIMER), PUSH(0, 5), TICK(K(0)), HALT});
        t.wr(TB::reg(0, 3), 1);
        const long c = t.start(1);
        t.run(40);
        EXPECT(t.done(0, 0), c + 12);
        EXPECT(t.done(0, 3), c + 23);
        EXPECT(t.rd(TB::reg(0, 5)), 0x10001);
    }
    {
        // listen as MID in c+10: forwarding stops, all pins released, role MON. frame later gives MID back, but dir is 0.
        TB t;
        t.prog(0, {DRV(A, 0, 0), TICK(7), SYS(LISTEN), TICK(4), SYS(FRAME), HALT});
        t.role(0, ROLE_MID, 1);
        t.mapx(0, TB::map(0));
        t.mapy(0, TB::map(1));
        const long c = t.start(1);
        t.run(40);
        EXPECT(t.done(0, 1), c + 9);
        EXPECT(t.done(0, 2), c + 10);
        EXPECT(t.st(0, c + 10).yd, 1);
        EXPECT(t.st(0, c + 11).yd, 0);
        EXPECT(t.st(0, c + 11).yv, 1);
        EXPECT(t.st(0, c + 11).role, ROLE_MON);
        EXPECT(t.h.back().d[0].role, ROLE_MID);
        EXPECT(t.h.back().d[0].yd, 0);
    }
    {
        // frame and listen together: the flags are cleared, the role is MON
        TB t;
        t.prog(0, {DRV(A, 0, 0), PUSH(3, 4, 0), SYS(FRAME | LISTEN), HALT});
        t.role(0, ROLE_MID);
        t.wr(TB::reg(0, 8), (3u << 20) | (3u << 16));
        const long c = t.start(1);
        t.run(10);
        EXPECT(t.at(c + 4).d[0].flags, 0x21);
        EXPECT(t.at(c + 5).d[0].flags, 0x20);
        EXPECT(t.at(c + 5).d[0].role, ROLE_MON);
    }
}

static void test_drv_solo() {
    section = "DRV solo";
    for (uint32_t role : {ROLE_A, ROLE_B, ROLE_MID}) {
        TB t;
        // Everybody waits for T = 20 in c+22. Then only A drives pin 0; B keeps pin 1; MID sets no direction.
        t.prog(0, {DRV(B, 1, 1, 0), DRV(A, 0, 1, 20) | SOLO, DRV(A, 1, 1) | SOLO, DRV(A, 1, 1), NOP, HALT});
        t.role(0, role);
        const long c = t.start(1);
        t.run(40);
        EXPECT(t.done(0, 1), c + 22);
        const Debug& a = t.st(0, c + 24);  // after both solo instructions
        const Debug& z = t.h.back().d[0];
        EXPECT(a.xd, role == ROLE_A ? 3 : role == ROLE_B ? 2 : 1 << 1);  // MID: DRV(B) without solo forwards Y to X on pin 1
        EXPECT(a.yd, 0);
        // without solo: B releases pin 1, MID turns pin 1 to X -> Y
        EXPECT(z.xd, role == ROLE_A ? 3 : 0);
        EXPECT(z.yd, role == ROLE_MID ? 2 : 0);
    }
}

// Takeover bench. X: pins 0, 1, 2 = uio0, uio1, uio4. Y: pins 0, 1, 2 = uio2, uio3, uio5. idle = 0011.
// Pins 0 and 1 are forwarded X to Y, pin 2 Y to X. The outside holds uio0 = 1, uio5 = 1 and uio1 = 0, which rises in b-2, so
// lx[1] = 1 for the first time in b. b is the cycle of the violating PUSH: SET c+3, DRV c+4..c+6, TICK ends with T = 20 in c+22,
// PUSH in c+23 = b. The body starts at address 6 in b+1. Y lines are pulled up; `y_low` holds them low.
struct Take {
    TB t;
    long b = 0;
    std::function<uint8_t(long)> y_low;  // argument: cycle - b
    void run(const std::vector<uint32_t>& body, uint32_t pins, int n) {
        t.prog(0, {SET(S_PINS, pins), DRV(A, 0, 0), DRV(A, 1, 0), DRV(B, 2, 0), TICK(20), PUSH(3, 4, 0)});
        t.prog(0, body, 6);
        t.role(0, ROLE_MID, 3);
        t.mapx(0, 0x10u | (0x11u << 5) | (0x14u << 10));
        t.mapy(0, 0x12u | (0x13u << 5) | (0x15u << 10));
        t.wr(TB::reg(0, 3), 8);
        t.wr(TB::reg(0, 8), (3u << 20) | (3u << 16));  // deny all of tag 3
        b = t.now() + 23;
        t.stim = [this](long z) {
            t.ext_en = 0x23;
            t.ext_v = z >= b - 2 ? 0x23 : 0x21;
            t.ext_low = y_low ? y_low(z - b) : uint8_t(0);
        };
        t.start(1);
        t.run(n);
    }
    long done(int pc) const { return t.done(0, pc) < 0 ? -1 : t.done(0, pc) - b; }  // relative to b
    const Debug& st(long k) const { return t.st(0, b + k); }
};

static void test_takeover() {
    section = "takeover";
    {
        Take k;
        // uio2 (Y pin 0) is pulled low from b+10, uio3 (Y pin 1) from b+15. X stays at 1 all the time.
        k.y_low = [](long z) { return static_cast<uint8_t>((z >= 10 ? 4 : 0) | (z >= 15 ? 8 : 0)); };
        k.run({DRV(A, 1, 1), DRV(B, 0, 0), EDGE(B, 0, 0, 0), GET(BE(0), 0), JMP(12, 13), HALT, HALT,     // 6..12
               JMP(12, 11, 1u << 20), LOADI(A, 0, 0x40), BIT(AE(1), 0), GET(AE(1), 0), BIT(AE(1), 0),    // 13..17
               GET(AE(1) | ARB, 0), GET(AE(0) | DIFF, 0), SYS(FRAME), DRV(A, 0, 0), HALT},               // 18..22
              TAKE, 80);
        EXPECT(k.done(5), 0);
        // before: role MID; Y pins 0, 1 driven with 1, 0; X pin 2 driven with 1
        EXPECT(k.st(0).role, ROLE_MID);
        EXPECT(k.st(0).yd, 3);
        EXPECT(k.st(0).yv & 3, 1);
        EXPECT(k.st(0).xd, 4);
        // after: party A, X released, Y as it was. lx[1] = 1 in b is not forwarded. The pins are not held released.
        EXPECT(k.st(1).role, ROLE_A);
        EXPECT(k.st(1).flags, 0x21);
        EXPECT(k.st(1).xd, 0);
        EXPECT(k.st(1).xv, 3);
        EXPECT(k.st(1).yd, 3);
        EXPECT(k.st(1).yv & 3, 1);
        EXPECT(k.t.at(k.b + 1).o.uio_oe, 0x0C);
        EXPECT(k.t.at(k.b + 1).o.uio_out, 0x04);
        // me(A) drives Y; B's DRV releases on Y
        EXPECT(k.st(2).yd, 3);
        EXPECT(k.st(2).yv & 3, 3);
        EXPECT(k.st(2).xd, 0);
        EXPECT(k.st(3).yd, 2);
        // waits for Y pin 0: low in b+10, seen in b+12
        EXPECT(k.done(8), 12);
        EXPECT(k.st(14).r1, 0);  // GET in b+13 reads Y pin 0 = 0 (X pin 0 is 1)
        EXPECT(k.done(10), 14);
        EXPECT(k.done(13), 16);  // JMP 12 side 0 is the physical X: 1, jump
        EXPECT(k.done(14), 17);  // side 1 is Y: 0, no jump
        EXPECT(k.st(19).yv & 2, 0);  // BIT in b+18 sends O[7] = 0 on Y
        EXPECT(k.st(20).r0, 0);      // GET reads back yv (xv is 1)
        EXPECT(k.st(20).O, 0x81);
        EXPECT(k.st(21).yv & 2, 2);
        // arbitration in b+21: sent 1, Y pin 1 is held low: lost, released on Y. X would have shown 1.
        EXPECT(k.st(21).role, ROLE_A);
        EXPECT(k.st(22).role, ROLE_MON);
        EXPECT(k.st(22).flags, 0x23);
        EXPECT(k.st(22).yd, 0);
        EXPECT(k.st(23).flags, 0x2B);  // both Y pins 0: eop
        EXPECT(k.st(23).r0, 0);        // MON with fy = 1 reads Y
        // frame in b+23: MID again with fy = 0; DRV in b+24 sets dir, forwarding drives Y at the end of b+25
        EXPECT(k.st(24).role, ROLE_MID);
        EXPECT(k.st(24).flags, 0x20);
        EXPECT(k.st(25).yd, 0);
        EXPECT(k.st(26).yd, 1);
    }
    {
        // take = 0: the plain block. Everything is released and stays so.
        Take k;
        k.run({DRV(A, 1, 1), HALT}, 0, 40);
        EXPECT(k.st(1).role, ROLE_MID);
        EXPECT(k.st(1).flags, 0x21);
        EXPECT(k.st(1).yd | k.st(1).xd | k.st(3).yd | k.st(3).xd, 0);
    }
    {
        // open-drain EDGE waits for its readback on Y. uio3 is held low up to b+9, high in b+10, seen in b+12.
        Take k;
        k.y_low = [](long z) { return static_cast<uint8_t>(z < 10 ? 8 : 0); };
        k.run({EDGE(A, 1, 1, 0), HALT}, TAKE | 3, 60);
        EXPECT(k.done(6), 12);
    }
    section = "takeover, CHOICE";
    {
        // B's CHOICE in b+1 releases Y pins 0 and 1. Pin 1 was driven 0, so its line rises in b+2, seen in b+4: q rose, pc+2.
        Take k;
        k.run({CHOICE(B, 0, 0, 1, 0), HALT, HALT, HALT}, TAKE, 60);
        EXPECT(k.st(2).yd, 0);
        EXPECT(k.done(6), 4);
        EXPECT(k.done(7), -1);
        EXPECT(k.done(8), 6);
        EXPECT(k.done(9), -1);
    }
    {
        // A's CHOICE with osel 2 on an open-drain pin 1: drives q on Y in b+2, line held low up to b+9, seen high in b+12.
        Take k;
        k.y_low = [](long z) { return static_cast<uint8_t>(z < 10 ? 8 : 0); };
        k.run({LOADI(A, 2, 0), CHOICE(A, 0, 0, 1, 0), HALT, HALT, HALT}, TAKE | 3, 60);
        EXPECT(k.done(7), 12);
        EXPECT(k.st(13).xd, 0);
        EXPECT(k.st(13).yd, 3);
        EXPECT(k.done(9), 14);
    }
    section = "takeover, tracking";
    {
        // Track pin 1 on Y. Timer event in b+1. The core's own rise (DRV in b+2, seen in b+5) is no track event, so the TICK
        // ends in b+11. After the release in b+12 the outside pulls uio3 low in b+30: seen in b+32.
        Take k;
        k.y_low = [](long z) { return static_cast<uint8_t>(z >= 30 ? 8 : 0); };
        k.run({SYS((1u << 6) | (1u << 8) | TIMER), DRV(A, 1, 1), TICK(10), DRV(A, 1, 2), TICK(200), HALT}, TAKE, 60);
        EXPECT(k.done(8), 11);
        EXPECT(k.done(10), 32);
        EXPECT(k.st(33).T, 1);
    }
    section = "takeover, second violation";
    {
        // PUSH in b+1 as party A: MON, released on Y. The status write in b+40 clears alert. The TICK ends 60 cycles after the
        // event in b-1, so in b+59; PUSH in b+60 as MON with fy = 1 sets alert like any MON.
        Take k;
        k.run({PUSH(3, 4, 0), TICK(60), PUSH(3, 4, 0), HALT}, TAKE, 39);
        EXPECT(k.st(1).yd, 3);
        EXPECT(k.st(2).yd, 0);
        EXPECT(k.st(2).yv & 3, 3);
        EXPECT(k.st(2).role, ROLE_MON);
        k.t.run(static_cast<int>(k.b + 40 - k.t.now()));
        k.t.wr(TB::reg(0, 6), 0);
        k.t.run(40);
        EXPECT(k.st(41).flags, 0x01);
        EXPECT(k.done(8), 60);
        EXPECT(k.st(60).flags, 0x01);
        EXPECT(k.st(61).flags, 0x21);
        EXPECT(k.st(61).role, ROLE_MON);
        EXPECT(k.t.rd(TB::reg(0, 5)), 0x12300);  // viol, blocked = 0 before the takeover
        EXPECT(k.t.rd(TB::reg(0, 5)), 0x13300);
        EXPECT(k.t.rd(TB::reg(0, 5)), 0x13300);
    }
    section = "takeover, ends";
    {
        // listen in b+1: role MON, all pins released on both sides; blocked is not cleared.
        Take k;
        k.run({SYS(LISTEN), HALT}, TAKE, 40);
        EXPECT(k.st(2).role, ROLE_MON);
        EXPECT(k.st(2).yd | k.st(2).xd, 0);
        EXPECT(k.st(2).yv & 3, 3);
        EXPECT(k.st(2).flags & 1, 1);
    }
    {
        // frame in b+1 while fy = 1: section 4's hold needs fy = 0, so Y keeps its pins: 10(4).
        Take k;
        k.run({SYS(FRAME), HALT}, TAKE, 40);
        EXPECT(k.st(2).role, ROLE_MID);
        EXPECT(k.st(2).flags, 0x20);
        EXPECT(k.st(2).yd, 3);
    }
    {
        // A core start clears fy: after a restart as role A, DRV drives side X again.
        Take k;
        k.run({HALT}, TAKE, 40);
        EXPECT(k.t.h.back().d[0].role, ROLE_A);
        k.t.start(0);
        k.t.run(4);
        k.t.prog(0, {DRV(A, 0, 1), HALT});
        k.t.role(0, ROLE_A, 3);
        k.t.start(1);
        k.t.run(10);
        EXPECT(k.t.h.back().d[0].xd, 1);
        EXPECT(k.t.h.back().d[0].yd, 0);
    }
}

int main() {
    test_run_start_and_jump();
    test_stop();
    test_timer();
    test_loop();
    test_open_drain_edge();
    test_choice();
    test_line_codes();
    test_crc();
    test_mid_forward();
    test_far_first();
    test_relay_edge();
    test_relay_choice();
    test_relay_timeout();
    test_relay_owner();
    test_rules();
    test_blocked_release();
    test_lost_arbitration();
    test_tracking();
    test_two_owners();
    test_mid_replace();
    test_timeout();
    test_uo_pins();
    test_bus();
    test_jr();
    test_fifo_collisions();
    test_edge_mid_any();
    test_choice_mid();
    test_load_rev();
    test_sys_l1();
    test_sys_new();
    test_drv_solo();
    test_takeover();
    std::printf("%d checks, %d failed\n", checks, fails);
    return fails != 0;
}
