// Rose Bouncer reference model: cycle-exact, written from docs/SPEC.md only (sections 1 to 7).
//
// Left out: host SPI port (section 8) and the gate's filter (section 9). The gate mode register only decides whether
// cores may write uo[7:4]; the gate log is always empty.
//
// One call of step() is one clk cycle. Every next value is computed from the current state `s` and written into the
// next state `n`; the two are swapped at the end. "AMBIG n" marks a place where the spec leaves a choice open (the numbers
// have gaps: the missing ones were settled in the spec). "10(n)" refers to the numbered points of section 10.
#pragma once

#include <array>
#include <cstdint>
#include <stdexcept>
#include <utility>
#include <vector>

namespace bouncer {

struct In {
    bool bus_we = false;
    bool bus_re = false;
    uint16_t bus_addr = 0;  // 15 bits: {space[2:0], a[11:0]}
    uint32_t bus_wdata = 0;
    uint8_t ui_in = 0;
    uint8_t uio_in = 0;
};

struct Out {
    uint8_t uo_out = 0;
    uint8_t uio_out = 0;
    uint8_t uio_oe = 0;
    bool irq = false;
    uint32_t bus_rdata = 0;
};

// Per core values for comparison. `done` and `pc` describe the cycle just stepped, the rest is the state after it.
struct Debug {
    bool done = false;  // an instruction completed in this cycle
    uint8_t pc = 0;     // its address (0 if done = 0)
    uint16_t T = 0, r0 = 0, r1 = 0;
    uint8_t O = 0, L0 = 0, L1 = 0;
    uint32_t CRC = 0;
    uint8_t role = 0;
    uint8_t flags = 0;  // = status[14:7]: halted[7] ovf[6] alert[5] tmof[4] eop[3] lerr[2] lost[1] blocked[0]
    uint8_t xd = 0, xv = 0, yd = 0, yv = 0;
};

enum : uint8_t { ROLE_A = 0, ROLE_B = 1, ROLE_MON = 2, ROLE_MID = 3 };
enum : int { X = 0, Y = 1 };
enum : unsigned { OWN_A = 0, OWN_B = 1 };  // 2 and 3 = ANY

inline constexpr uint32_t bits(uint32_t w, int hi, int lo) { return (w >> lo) & ((1u << (hi - lo + 1)) - 1u); }
inline constexpr bool bit(uint32_t w, int i) { return ((w >> i) & 1u) != 0; }
inline constexpr uint8_t with_bit(uint8_t w, int i, bool b) {
    return static_cast<uint8_t>((w & ~(1u << i)) | (static_cast<unsigned>(b) << i));
}
inline constexpr uint8_t rev8(uint8_t b) {
    uint8_t r = 0;
    for (int i = 0; i < 8; i++) r = with_bit(r, 7 - i, bit(b, i));
    return r;
}

// Section 7: TX 8 entries, RX 16 entries.
template <int DEPTH>
struct Fifo {
    std::array<uint16_t, DEPTH> buf{};
    uint8_t rd = 0;
    uint8_t count = 0;
    bool empty() const { return count == 0; }
    bool full() const { return count == DEPTH; }
    uint16_t front() const { return buf[rd]; }
    void pop() {
        rd = static_cast<uint8_t>((rd + 1) % DEPTH);
        count--;
    }
    void push(uint16_t item) {
        buf[static_cast<size_t>((rd + count) % DEPTH)] = item;
        count++;
    }
    void clear() { rd = count = 0; }
};

// Section 2, with the reset values of the table.
struct Core {
    // sequencing (section 3)
    bool run = false;
    bool starting = false;  // the cycle after the run write: the state is reset at the end of it
    uint8_t pc = 0;
    uint8_t bubble = 0;  // empty cycles left before pc executes

    uint8_t role = 0;
    uint16_t T = 0;
    uint8_t pc_cnt = 0;
    uint16_t TC = 0;
    uint16_t r0 = 0, r1 = 0;
    uint8_t O = 0, osel = 0;
    bool rep = false;
    uint8_t ro = 0;
    std::array<bool, 2> mod{};
    std::array<uint8_t, 2> L{};
    std::array<uint16_t, 4> K{};
    uint16_t TMO = 0xFFFF;
    uint8_t PRE = 0;
    uint32_t CRC = 0, POLY = 0;
    uint16_t LTAB = 0;
    uint8_t LCFG = 0;
    uint16_t PINS = 0;
    bool lpb = false, lv = false;
    uint8_t runlen = 0;  // "run" in the spec (run length), renamed: `run` is the host's run bit
    uint8_t cb = 0;
    bool stf = false;
    bool trk = false;
    uint8_t tp = 0;
    uint8_t bo = 0;   // section 4, relay: owner of the last BIT
    uint8_t ph = 0;   // section 4, relay: phase
    bool fy = false;  // "facing Y"
    bool lost = false, lerr = false, eop = false, tmof = false, blocked = false, alert = false, ovf = false,
         halted = false;
    bool late = false;   // section 3, strict: a marked instruction started late
    bool broken = false; // section 4, guard: start again in this cycle
    std::array<bool, 4> moved{};  // section 4, guard: this pin changed on X since the last EDGE or CHOICE was done
    bool fresh = true;   // the instruction at pc has not executed a cycle yet
    std::array<uint8_t, 2> d{}, v{};  // [X] = xd, xv  [Y] = yd, yv, one bit per logical pin
    std::array<uint8_t, 4> dir{}, blank{};
    std::array<uint8_t, 2> lprev{};  // lxp, lyp

    // LCFG fields
    uint8_t stuffN() const { return LCFG & 7; }
    bool stype() const { return bit(LCFG, 3); }
    bool toggle() const { return bit(LCFG, 4); }
    bool crcinv() const { return bit(LCFG, 5); }
    bool ipb() const { return bit(LCFG, 6); }
    bool ilv() const { return bit(LCFG, 7); }
    // PINS fields
    bool od(int p) const { return bit(PINS, p); }
    bool take() const { return bit(PINS, 4); }
    bool str(int p) const { return bit(PINS, 8 + p); }
    bool guard(int p) const { return bit(PINS, 12 + p); }

    size_t own_side() const { return fy ? Y : X; }  // section 2: E, the own side of roles A, B and MON

    bool due() const { return stuffN() != 0 && runlen >= stuffN(); }  // section 5, BIT
    bool ltab(bool pb, bool db, unsigned chip) const {
        return bit(LTAB, static_cast<int>((static_cast<unsigned>(pb) << 3) | (static_cast<unsigned>(db) << 2) | chip));
    }
    uint16_t ts(uint32_t f) const {  // section 3
        return bit(f, 8) ? static_cast<uint16_t>(K[f & 3] >> bits(f, 3, 2)) : static_cast<uint16_t>(f & 0xFF);
    }
};

// Section 7, space 1.
struct HostRegs {
    uint8_t role = 0;
    bool chain = false;             // reports go to the next core's TX FIFO
    uint8_t idle = 0;               // idle[3:0]
    std::array<uint32_t, 2> map{};  // [X] = MAPX, [Y] = MAPY
    uint16_t tagen = 0;
    std::array<uint32_t, 4> rule{};  // {en[21], deny[20], tag[19:16], mask[15:8], value[7:0]}
};

struct Model {
    explicit Model(int ncores = 4) : NCORES(ncores) {
        if (ncores < 1 || ncores > 16) throw std::invalid_argument("NCORES must be 1..16");
        prog_.resize(static_cast<size_t>(ncores));
        dbg_.resize(static_cast<size_t>(ncores));
        reset();
    }

    const int NCORES;

    // AMBIG 1: the spec gives no reset value for the program memory. It is 0 after construction and kept by reset().
    void reset() {
        s_ = State{};
        s_.c.resize(static_cast<size_t>(NCORES));
        n_ = s_;
        for (auto& x : dbg_) x = Debug{};
    }

    // Pads and irq of the current cycle. They depend on registers only, so a test bench can read them first and then
    // feed the pads back through step() in the same cycle.
    Out outputs() const {
        Out o;
        pads(o);
        return o;
    }

    void step(const In& in, Out& out) {
        out = Out{};
        pads(out);
        out.bus_rdata = read_data(in, out);
        clock_edge(in, out.uo_out);
    }

    const Debug& debug(int core) const { return dbg_.at(static_cast<size_t>(core)); }

private:
    struct PerCore {
        Core core;
        HostRegs h;
        Fifo<8> tx;   // {sel[9:8], data[7:0]}
        Fifo<16> rx;  // {viol[13], blocked[12], tag[11:8], data[7:0]}
        bool cv = false;   // section 7, chain: an item on its way to the next core
        uint16_t cd = 0;
    };
    struct State {
        uint8_t s1_ui = 0, s2_ui = 0, s1_uio = 0, s2_uio = 0, u1 = 0, u2 = 0;  // section 1
        std::vector<PerCore> c;
        uint8_t gate_mode = 0;    // space 2 reg 3
        uint32_t gate_check = 0;  // space 2 reg 5, storage only
        uint32_t gate_region = 0; // space 2 reg 6, storage only
        bool prog_rd = false;     // a space 0 read happened in the previous cycle
        uint32_t prog_word = 0;
    };
    // FIFO traffic between one core and its FIFOs in one cycle
    struct Io {
        bool tx_avail = false;
        uint16_t tx_item = 0;
        bool rx_full = false;
        bool tx_pop = false;
        bool rx_push = false;
        uint16_t rx_item = 0;
    };
    // what the instruction did in this cycle
    struct Result {
        bool done = false;
        bool jump = false;
        uint8_t target = 0;
        bool event = false;
        bool tc_only = false;  // TC := T without an event (keep)
        bool timeout = false;
        int own = -1;          // pin that the instruction itself drives on the far side in this cycle (end of a relayed CHOICE)
    };

    State s_, n_;
    std::vector<std::array<uint32_t, 256>> prog_;
    std::vector<Debug> dbg_;

    // ---------------------------------------------------------------- section 2, pads
    void pads(Out& o) const {
        uint8_t oe = 0, out_and = 0xFF, uo_mapped = 0, uo_and = 0xFF;
        for (const PerCore& pc : s_.c) {
            for (int side = X; side <= Y; side++) {
                for (int p = 0; p < 4; p++) {
                    const uint32_t m = bits(pc.h.map[static_cast<size_t>(side)], 5 * p + 4, 5 * p);
                    if (!bit(m, 4)) continue;  // en = 0
                    const int i = static_cast<int>(m & 15);
                    const bool d = bit(pc.core.d[static_cast<size_t>(side)], p);
                    const bool v = bit(pc.core.v[static_cast<size_t>(side)], p);
                    if (i < 8) {
                        const bool en = pc.core.od(p) ? (d && !v) : d;
                        if (en) oe = with_bit(oe, i, true);
                        if (!(v || !en)) out_and = with_bit(out_and, i, false);
                    } else {
                        // "over all cores": a stopped core counts too, with v = idle
                        uo_mapped = with_bit(uo_mapped, i - 8, true);
                        if (!v) uo_and = with_bit(uo_and, i - 8, false);
                    }
                }
            }
        }
        o.uio_oe = oe;
        o.uio_out = out_and & oe;

        // section 1: cores never write uo[1:0], and uo[7:4] only in gate mode 2
        const uint8_t writable = s_.gate_mode == 2 ? 0xFC : 0x0C;
        o.irq = irq();
        o.uo_out = static_cast<uint8_t>((uo_mapped & uo_and & writable) | (o.irq ? 2 : 0));
    }

    // section 7, irq (gate log always empty)
    bool irq() const {
        for (const PerCore& pc : s_.c)
            if (pc.core.alert || !pc.rx.empty()) return true;
        return false;
    }

    // ---------------------------------------------------------------- section 7, reads
    uint32_t read_data(const In& in, const Out& o) const {
        const uint32_t space = bits(in.bus_addr, 14, 12), a = bits(in.bus_addr, 11, 0);
        // AMBIG 3: rdata is 0 when nothing is being returned, and for a program word of a running core. If a space 1/2 read is
        // in the cycle after a space 0 read, the space 1/2 read wins.
        if (in.bus_re && space == 1) return read_core_reg(a);
        if (in.bus_re && space == 2) return read_global_reg(a, o);
        return s_.prog_rd ? s_.prog_word : 0;
    }

    // Space 1 address {core[3:0], 4'b0, reg[3:0]}, a[7:4] is ignored.
    bool core_reg_addr(uint32_t a, size_t& core, unsigned& reg) const {
        core = bits(a, 11, 8);
        reg = bits(a, 3, 0);
        return core < static_cast<size_t>(NCORES);
    }

    uint32_t read_core_reg(uint32_t a) const {
        size_t k;
        unsigned reg;
        if (!core_reg_addr(a, k, reg)) return 0;
        const PerCore& pc = s_.c[k];
        const Core& c = pc.core;
        switch (reg) {
            // AMBIG 5: registers listed without "write" or "read" (0-3, 8-11) can be read back; 4 and 7 read 0.
            case 0: return (uint32_t(pc.h.idle) << 4) | (uint32_t(pc.h.chain) << 2) | pc.h.role;
            case 1: return pc.h.map[X];
            case 2: return pc.h.map[Y];
            case 3: return pc.h.tagen;
            case 5: return pc.rx.empty() ? 0 : (1u << 16) | pc.rx.front();
            // role is the live role, held while stopped like all other core state
            case 6: return (uint32_t(pc.tx.count) << 24) | (uint32_t(pc.rx.count) << 16) | (uint32_t(c.run) << 15) |
                           (uint32_t(flags(c)) << 7) | (uint32_t(c.role) << 5) | (uint32_t(c.late) << 4);
            case 8: case 9: case 10: case 11: return pc.h.rule[reg - 8];
            case 13: return pc.rx.count < 2 ? 0 : (1u << 16) | pc.rx.buf[(pc.rx.rd + 1) % 16];
            default: return 0;
        }
    }

    uint32_t read_global_reg(uint32_t a, const Out& o) const {
        switch (a) {
            case 0: {
                uint32_t mask = 0;
                for (size_t k = 0; k < s_.c.size(); k++) mask |= uint32_t(s_.c[k].core.run) << k;
                return mask;
            }
            case 1: return (uint32_t(s_.u2) << 24) | (uint32_t(o.uio_oe) << 16) | (uint32_t(s_.s2_ui) << 8) | s_.s2_uio;
            case 2: return 0x424E4331;
            case 3: return s_.gate_mode;
            case 5: return s_.gate_check;
            case 6: return s_.gate_region;
            default: return 0;  // 7: gate log pop, always empty
        }
    }

    static uint8_t flags(const Core& c) {
        return static_cast<uint8_t>((c.halted << 7) | (c.ovf << 6) | (c.alert << 5) | (c.tmof << 4) | (c.eop << 3) |
                                    (c.lerr << 2) | (c.lost << 1) | (c.blocked << 0));
    }

    // ---------------------------------------------------------------- the clock edge
    void clock_edge(const In& in, uint8_t uo_pad) {
        const State& s = s_;
        State& n = n_;
        n = s;

        const uint32_t space = bits(in.bus_addr, 14, 12), a = bits(in.bus_addr, 11, 0);
        size_t bus_core = 0;
        unsigned bus_reg = 0;
        const bool core_reg = space == 1 && core_reg_addr(a, bus_core, bus_reg);

        // section 1
        n.s1_ui = in.ui_in;
        n.s2_ui = s.s1_ui;
        n.s1_uio = in.uio_in;
        n.s2_uio = s.s1_uio;
        n.u1 = uo_pad;
        n.u2 = s.u1;

        for (size_t k = 0; k < s.c.size(); k++) {
            const PerCore& sc = s.c[k];
            PerCore& nc = n.c[k];
            const bool we = in.bus_we && core_reg && bus_core == k;
            const bool re = in.bus_re && core_reg && bus_core == k;

            // A flag that is set in the same cycle stays set, so the clear goes first.
            if (we && bus_reg == 6) nc.core.alert = nc.core.ovf = false;

            Io io;
            io.tx_avail = !sc.tx.empty();
            io.tx_item = sc.tx.empty() ? uint16_t(0) : sc.tx.front();
            io.rx_full = sc.rx.full() && !sc.h.chain;
            const PerCore& before = s.c[(k + s.c.size() - 1) % s.c.size()];
            const PerCore& after = s.c[(k + 1) % s.c.size()];

            const std::array<uint8_t, 2> l = {pin_values(sc.h.map[X], sc.h.idle), pin_values(sc.h.map[Y], sc.h.idle)};
            Result r;
            if (sc.core.starting) {
                // section 3: run write in c, this is c+1. Reset at the end of it: T = 0 in c+2, address 0 executes in c+3.
                nc.core = Core{};
                nc.core.run = true;
                nc.core.role = sc.h.role;
                nc.core.v = {sc.h.idle, sc.h.idle};
                nc.core.bubble = 1;  // c+2
            } else if (sc.core.run) {
                r = core_cycle(sc.core, nc.core, sc.h, prog_[k], l, io);
            } else {
                // section 3, run = 0: every pin follows release, all other state is held
                nc.core.d = {0, 0};
                nc.core.v = {sc.h.idle, sc.h.idle};
            }
            nc.core.lprev = l;  // lxp, lyp: updated every cycle

            // FIFOs. 10(3): full and empty are judged at the start of the cycle, and a flush wins over a push.
            if (io.tx_pop) nc.tx.pop();
            if (before.cv) {   // a chain item wins over a host write
                if (!sc.tx.full()) nc.tx.push(before.cd);
            } else if (we && bus_reg == 4 && !sc.tx.full()) {
                nc.tx.push(static_cast<uint16_t>(in.bus_wdata & 0x3FF));
            }
            if (sc.cv && after.tx.full() && sc.core.run && !sc.core.starting) nc.core.ovf = true;
            if (re && bus_reg == 5 && !sc.rx.empty()) nc.rx.pop();
            nc.cv = io.rx_push && sc.h.chain && bits(io.rx_item, 13, 12) == 0;
            nc.cd = static_cast<uint16_t>(io.rx_item & 0x3FF);   // the two low bits of the label become the kind
            if (io.rx_push && !sc.h.chain) nc.rx.push(io.rx_item);
            if (we && bus_reg == 7) {
                nc.tx.clear();
                nc.rx.clear();
            }

            if (we) switch (bus_reg) {
                    case 0:
                        nc.h.role = in.bus_wdata & 3;
                        nc.h.chain = bit(in.bus_wdata, 2);
                        nc.h.idle = static_cast<uint8_t>(bits(in.bus_wdata, 7, 4));
                        break;
                    case 1: nc.h.map[X] = in.bus_wdata & 0xFFFFF; break;
                    case 2: nc.h.map[Y] = in.bus_wdata & 0xFFFFF; break;
                    case 3: nc.h.tagen = static_cast<uint16_t>(in.bus_wdata); break;
                    case 8: case 9: case 10: case 11: nc.h.rule[bus_reg - 8] = in.bus_wdata & 0x3FFFFF; break;
                    default: break;
                }

            // section 3, run bit: only a 0 to 1 change starts the core
            if (in.bus_we && space == 2 && a == 0) {
                const bool run = bit(in.bus_wdata, static_cast<int>(k));
                nc.core.starting = run && !sc.core.run;
                nc.core.run = run;
            }

            Debug& g = dbg_[k];
            const Core& c = nc.core;
            g.done = r.done;
            g.pc = r.done ? sc.core.pc : uint8_t(0);
            g.T = c.T;
            g.r0 = c.r0;
            g.r1 = c.r1;
            g.O = c.O;
            g.L0 = c.L[0];
            g.L1 = c.L[1];
            g.CRC = c.CRC;
            g.role = c.role;
            g.flags = flags(c);
            g.xd = c.d[X];
            g.xv = c.v[X];
            g.yd = c.d[Y];
            g.yv = c.v[Y];
        }

        // section 7, space 0. 10(9): reads and writes need run = 0.
        const size_t pk = bits(a, 11, 8);
        const bool prog_ok = space == 0 && pk < s.c.size() && !s.c[pk].core.run;
        n.prog_rd = in.bus_re && space == 0;
        n.prog_word = prog_ok ? prog_[pk][a & 0xFF] : 0;
        if (in.bus_we && prog_ok) prog_[pk][a & 0xFF] = in.bus_wdata;

        // section 7, space 2 (4 = allow map, left out)
        if (in.bus_we && space == 2) {
            if (a == 3) n.gate_mode = in.bus_wdata & 3;
            if (a == 5) n.gate_check = in.bus_wdata;
            if (a == 6) n.gate_region = in.bus_wdata & 0x1FFFFF;
        }

        std::swap(s_, n_);
    }

    // section 2, logical pins: lx or ly for all four pins. ui[6:3] can be read in every gate mode: 10(10).
    uint8_t pin_values(uint32_t map, uint8_t idle) const {
        uint8_t r = 0;
        for (int p = 0; p < 4; p++) {
            const uint32_t m = bits(map, 5 * p + 4, 5 * p);
            const int i = static_cast<int>(m & 15);
            const bool b = !bit(m, 4) ? bit(idle, p) : i < 8 ? bit(s_.s2_uio, i) : bit(s_.s2_ui, i - 8);
            r = with_bit(r, p, b);
        }
        return r;
    }

    // section 3, strict: the mark that forbids a late start. In EDGE it only counts for the owner.
    static bool is_strict(const Core& s, uint32_t w) {
        switch (bits(w, 31, 28)) {
            case 1: return bit(w, 17) && ((s.role == ROLE_A && bits(w, 27, 26) == OWN_A) || (s.role == ROLE_B && bits(w, 27, 26) == OWN_B));
            case 2: return bit(w, 17);
            case 3: return bit(w, 15);
            case 4: return bit(w, 12);
            case 11: return bit(w, 20);
            default: return false;
        }
    }

    // ---------------------------------------------------------------- one cycle of a core with run = 1, from c+2 on
    static Result core_cycle(const Core& s, Core& n, const HostRegs& h, const std::array<uint32_t, 256>& prog,
                             const std::array<uint8_t, 2>& l, Io& io) {
        // section 6, tracking.
        // AMBIG 13: src(previous cycle) is lxp or lyp, chosen by the current dir[tp] or fy.
        bool track = false;
        if (s.trk && !s.halted) {
            const size_t side = s.role != ROLE_MID ? s.own_side() : s.dir[s.tp] == 2 ? size_t(Y) : size_t(X);
            const bool changed = bit(l[side] ^ s.lprev[side], s.tp);
            const bool suppressed = (s.role == ROLE_A || s.role == ROLE_B) && bit(s.d[side], s.tp);
            track = changed && !suppressed;
        }

        Result r;
        if (s.bubble != 0) {
            n.bubble = static_cast<uint8_t>(s.bubble - 1);
        } else if (!s.halted) {
            if (s.fresh && is_strict(s, prog[s.pc]) && s.T > s.ts(bits(prog[s.pc], 8, 0))) n.late = true;
            r = execute(s, n, h, prog[s.pc], l, io, track);
            n.fresh = r.done;
            if (r.done) {
                n.pc = r.jump ? r.target : static_cast<uint8_t>(s.pc + 1);  // wraps at 256
                n.bubble = r.jump ? 1 : 0;
            }
        }

        // section 4, forwarding: only pins whose dir the instruction left alone. Also while halted and in bubbles: 10(1).
        if (s.role == ROLE_MID) {
            for (int p = 0; p < 4; p++) {
                const size_t i = static_cast<size_t>(p);
                if (s.dir[i] == 0 || n.dir[i] != s.dir[i] || p == r.own) continue;
                const size_t src = s.dir[i] == 1 ? X : Y, dst = 1 - src;
                if (s.blank[i] != 0) {
                    n.blank[i] = static_cast<uint8_t>(s.blank[i] - 1);
                    release(h, n, dst, p);
                } else {
                    drive(n, dst, p, bit(l[src], p));
                }
            }
        }
        // section 4, guard. Everybody but A judges what happens on X
        const bool restart = s.broken && !s.halted;
        bool hit = false;
        if (s.role != ROLE_A && !s.halted) {
            const auto resting = [&](uint8_t levels, int p) { return bit(levels, p) == bit(h.idle, p); };
            const auto changed = [&](int p) { return bit(l[X], p) != bit(s.lprev[X], p); };
            const bool quiet = s.guard(0) && resting(l[X], 0) && resting(s.lprev[X], 0);
            const uint32_t w = s.bubble == 0 ? prog[s.pc] : 0;  // 0 is a SYS that does nothing: looks at nothing
            const unsigned op = bits(w, 31, 28), o = bits(w, 27, 26);
            const int p = static_cast<int>(bits(w, 25, 24)), q = static_cast<int>(bits(w, 20, 19));
            const bool frame = op == 0 && bit(w, 1) && s.guard(0);
            const bool first = bit(l[s.role == ROLE_MID ? near(o) : s.own_side()], p) == bit(w, 23);  // CHOICE: p has its value
            for (int g = 0; g < 4; g++) {
                if (!s.guard(g)) continue;
                const bool seen = frame || (o != OWN_B && (((op == 1 || op == 5) && g == p) || (op == 5 && g == q && !first)));
                if (changed(g) && !seen && (g == 0 || !quiet)) hit = true;                                                  // rule 1
                if (g != 0 && s.guard(0) && !resting(l[X], 0) && resting(s.lprev[X], 0) && !resting(l[X], g)) hit = true;  // rule 2
            }
            if (s.role == ROLE_MID && bits(s.PINS, 15, 12) != 0 && op == 4 && bit(w, 27) && s.T >= s.ts(bits(w, 8, 0))) {   // rule 3
                const int d = static_cast<int>(bits(w, 26, 25));
                if (s.dir[static_cast<size_t>(d)] == 1 && (changed(d) || s.moved[static_cast<size_t>(d)])) hit = true;
            }
        }
        if (hit && s.role == ROLE_MID) n.blocked = n.alert = true;
        n.broken = hit;
        for (int p = 0; p < 4; p++) {
            const bool now = bit(l[X], p) != bit(s.lprev[X], p);
            const unsigned op = s.bubble == 0 && !s.halted ? bits(prog[s.pc], 31, 28) : 0;
            const bool judged = (op == 1 || op == 5) && r.done && !r.timeout;
            n.moved[static_cast<size_t>(p)] = now || (!judged && s.moved[static_cast<size_t>(p)]);
        }
        if (restart) {  // as a timeout: one cycle after the hit
            release_all(h, n);
            n.ph = 0;
            if (s.bubble == 0 && bits(prog[s.pc], 31, 28) == 5) n.osel = s.osel;  // 10(11)
            n.tmof = true;
            n.pc = 0;
            n.bubble = 1;
            n.fresh = true;
        }
        // section 4, blocked. In the cycle where `frame` clears it, pins are still released if fy = 0: 10(4).
        if ((s.blocked || n.blocked) && h.role == ROLE_MID && !s.fy && !n.fy) {
            release_side(h, n, X);
            release_side(h, n, Y);
        }

        // section 3, strict: one cycle after the late start
        if (s.late && !s.halted) {
            release_all(h, n);
            n.halted = n.alert = true;
        }

        // section 3, timer. It goes on while halted: 10(2).
        const bool event = r.event || track || restart;
        if (event || r.tc_only) n.TC = s.T;
        if (event) {
            n.T = s.PRE == 0 ? 1 : 0;
            n.pc_cnt = s.PRE == 0 ? 0 : 1;
        } else if (s.pc_cnt == s.PRE) {
            n.pc_cnt = 0;
            n.T = s.T == 0xFFFF ? uint16_t(0xFFFF) : static_cast<uint16_t>(s.T + 1);
        } else {
            n.pc_cnt = static_cast<uint8_t>(s.pc_cnt + 1);
        }
        return r;
    }

    // section 2: Release and Drive.
    // AMBIG 25: a new idle value written while the core runs reaches an undriven pin only when something releases that pin
    // again (v := idle is an action, not a level). While run = 0 it follows idle all the time.
    static void release(const HostRegs& h, Core& n, size_t side, int p) {
        n.d[side] = with_bit(n.d[side], p, false);
        n.v[side] = with_bit(n.v[side], p, bit(h.idle, p));
    }
    static void release_side(const HostRegs& h, Core& n, size_t side) {
        for (int p = 0; p < 4; p++) release(h, n, side, p);
    }
    static void drive(Core& n, size_t side, int p, bool b) {
        n.d[side] = with_bit(n.d[side], p, true);
        n.v[side] = with_bit(n.v[side], p, b);
    }

    // section 4
    static size_t near(unsigned O) { return O == OWN_B ? Y : X; }
    static size_t far(unsigned O) { return 1 - near(O); }
    static void setdir(const HostRegs& h, const Core& s, Core& n, int p, unsigned O) {
        const size_t i = static_cast<size_t>(p);
        const uint8_t nw = near(O) == X ? 1 : 2;
        if (s.dir[i] == nw) return;
        n.dir[i] = nw;
        const size_t src = near(O);
        release(h, n, src, p);
        n.blank[i] = bit(s.d[src], p) ? 3 : 0;
    }
    static void own_drive(const HostRegs& h, Core& n, int p, unsigned O, bool b) {
        const size_t i = static_cast<size_t>(p);
        n.dir[i] = 0;
        n.blank[i] = 0;
        drive(n, far(O), p, b);
        release(h, n, near(O), p);
    }
    static void release_all(const HostRegs& h, Core& n) {  // all pins on both sides, dir := 0, blank := 0
        release_side(h, n, X);
        release_side(h, n, Y);
        n.dir = {};
        n.blank = {};
    }

    // ---------------------------------------------------------------- section 5
    static Result execute(const Core& s, Core& n, const HostRegs& h, uint32_t w, const std::array<uint8_t, 2>& l, Io& io,
                          bool track) {
        Result r;
        const uint8_t lx = l[X], ly = l[Y];  // physical sides
        const size_t E = s.own_side();       // where section 5 says "X" for an endpoint, it means side E
        const uint8_t le = l[E];
        const bool tgo = s.T >= s.ts(bits(w, 8, 0));
        const bool endpoint = s.role != ROLE_MID;
        const auto me = [&](unsigned O) { return (s.role == ROLE_A && O == OWN_A) || (s.role == ROLE_B && O == OWN_B); };
        const auto complete = [&] { r.done = true; };
        const auto jump = [&](unsigned target) {
            r.done = true;
            r.jump = true;
            r.target = static_cast<uint8_t>(target);
        };
        // Loop rule. Completes the instruction. which: 1 = L0, 2 = L1, else no loop.
        // lp = 0 or 3 does nothing, stf keeps its value: 10(5).
        const auto loop_rule = [&](unsigned which, unsigned tgt) {
            if (which != 1 && which != 2) return complete();
            const size_t i = which - 1;
            if (s.stf) {
                n.stf = false;
                return jump(tgt);
            }
            if (s.L[i] == 1) {
                n.L[i] = 0;
                return complete();
            }
            n.L[i] = static_cast<uint8_t>(s.L[i] - 1);
            return jump(tgt);
        };
        // "On done" of EDGE and TICK
        const auto done_keep_loop = [&] {
            if (bit(w, 20)) r.tc_only = true;
            else r.event = true;
            loop_rule(bits(w, 19, 18), bits(w, 16, 9));
        };
        // Timeout of EDGE and CHOICE. AMBIG 20: it is reported as a completed instruction in the debug values.
        const auto timeout = [&] {
            if (!bit(w, 21) || r.done || s.T < s.TMO) return;
            release_all(h, n);
            n.ph = 0;
            n.osel = s.osel;     // only EDGE and CHOICE have a timeout, and only CHOICE sets osel: 10(11)
            n.tmof = true;
            r.event = true;
            r.timeout = true;
            jump(0);
        };

        // Section 4, relay: str[p] = 1 and the data came from the clock's side (bo = O, ANY counts as A)
        const auto is_relay = [&](int p, unsigned O) { return s.str(p) && s.bo == (O == OWN_B ? OWN_B : OWN_A); };
        // freeze: all other pins forwarded from near to far. Their drivers keep d and v: the instruction does not touch them, and
        // the changed dir stops the forwarding of this cycle.
        const auto freeze = [&](int p, unsigned O) {
            const uint8_t near_to_far = near(O) == X ? 1 : 2;
            for (int i = 0; i < 4; i++) {
                const size_t k = static_cast<size_t>(i);
                if (i == p || s.dir[k] != near_to_far) continue;
                n.dir[k] = 0;
                n.blank[k] = 0;
            }
        };
        // end of phase 0: the edge was taken on the near side, now let the far clock run
        const auto relay_taken = [&](int p, unsigned O) {
            release(h, n, far(O), p);
            n.dir[static_cast<size_t>(p)] = 0;
            freeze(p, O);
            n.ph = 1;
        };
        // phase 1: wait for the far clock to be high
        const auto relay_far_high = [&](int p, unsigned O) {
            if (!bit(l[far(O)], p)) return;
            n.ph = 2;
            r.event = true;
        };

        switch (bits(w, 31, 28)) {
            case 0: {  // SYS
                bool waits = false;
                if (bit(w, 0)) n.halted = true;
                if (bit(w, 1)) {  // frame
                    n.role = h.role;
                    n.fy = false;
                    n.bo = 0;
                    n.lost = n.lerr = n.eop = n.tmof = n.stf = n.rep = false;
                    waits = h.role != ROLE_A && s.guard(0) && bit(l[X] ^ h.idle, 0);  // section 4, guard: rule 4
                    n.blocked = waits && h.role == ROLE_MID;
                    n.mod = {};
                }
                if (bit(w, 2)) n.alert = true;
                if (bit(w, 3)) n.r0 = 0;
                if (bit(w, 4)) n.r1 = 0;
                if (bit(w, 5)) {  // line init
                    n.lpb = s.ipb();
                    n.lv = s.ilv();
                    n.runlen = 0;
                    n.stf = false;
                    n.cb = 0;
                }
                if (bit(w, 6)) {
                    n.trk = true;
                    n.tp = static_cast<uint8_t>(bits(w, 9, 8));
                }
                if (bit(w, 7)) n.trk = false;
                if (bit(w, 10)) release_all(h, n);
                if (bit(w, 15)) {  // listen: after frame, so it wins for role
                    n.role = ROLE_MON;
                    n.fy = false;
                    release_all(h, n);
                }
                const uint8_t m = bit(w, 13) ? 0x0F : 0xFF;
                if (bit(w, 11)) n.L[1] = static_cast<uint8_t>(s.r0 & m);
                if (bit(w, 12)) n.L[1] = static_cast<uint8_t>(s.r1 & m);
                if (bit(w, 17)) n.L[1] = static_cast<uint8_t>(s.O & m);
                if (bit(w, 18)) n.K[0] = s.TC;
                if (bit(w, 16)) n.CRC = (s.CRC << 1) ^ ((bit(s.CRC, 31) != ((s.r0 & 1) != 0)) ? s.POLY : 0);
                if (bit(w, 14)) r.event = true;
                if (!waits) complete();
                break;
            }

            case 1: {  // EDGE
                const unsigned O = bits(w, 27, 26);
                const int p = static_cast<int>(bits(w, 25, 24));
                const size_t pi = static_cast<size_t>(p);
                const bool v = bit(w, 23), rdy = bit(w, 22);
                const bool nearv = bit(l[near(O)], p), farv = bit(l[far(O)], p);
                bool done = false;
                if (me(O)) {
                    if (tgo && (!rdy || io.tx_avail)) {
                        drive(n, E, p, v);
                        done = !(s.od(p) && v) || bit(le, p);
                    }
                } else if (endpoint) {
                    release(h, n, E, p);
                    done = bit(le, p) == v;
                } else if (!s.str(p)) {
                    if (O == OWN_A || O == OWN_B) {
                        setdir(h, s, n, p, O);
                        // the near side only counts once it is the source and its wire had time to rise
                        done = nearv == v && s.dir[pi] == (near(O) == 0 ? 1 : 2) && s.blank[pi] == 0;
                    } else if (bit(lx, p) == v) {
                        setdir(h, s, n, p, OWN_A);
                        done = true;
                    } else if (bit(ly, p) == v) {
                        setdir(h, s, n, p, OWN_B);
                        done = true;
                    }
                } else if (is_relay(p, O)) {
                    if (v) {
                        if (tgo) {
                            release(h, n, near(O), p);
                            n.dir[pi] = 0;
                            if (nearv) {
                                freeze(p, O);
                                done = true;
                            }
                        }
                    } else if (s.ph == 0) {
                        if (!nearv) {
                            drive(n, near(O), p, false);
                            relay_taken(p, O);
                        }
                    } else if (s.ph == 1) {
                        relay_far_high(p, O);
                    } else if (tgo) {
                        drive(n, far(O), p, false);
                        done = true;
                    }
                } else if (!v) {  // far first
                    if (!nearv) {
                        drive(n, X, p, false);
                        drive(n, Y, p, false);
                        n.dir[pi] = 0;
                        done = true;
                    }
                } else if (tgo) {  // far first
                    release(h, n, far(O), p);
                    n.dir[pi] = 0;
                    if (farv) {
                        release(h, n, near(O), p);
                        if (nearv) done = true;
                    }
                }
                if (done) {
                    n.ph = 0;
                    done_keep_loop();
                }
                timeout();
                break;
            }

            case 2:  // TICK
                if (tgo || track) done_keep_loop();
                break;

            case 3: {  // BIT
                if (!tgo) break;
                const bool line = bit(w, 21), diff = bit(w, 18), crc = bit(w, 17), raw = bit(w, 16);
                const unsigned chip = bits(w, 20, 19);
                bool db = crc ? bit(s.CRC, 31) != s.crcinv() : bit(s.O, 7);
                if (line && !raw && s.due()) db = s.stype() ? false : !s.lpb;
                bool val = db;
                if (line) {
                    const bool c = s.ltab(s.lpb, db, chip);
                    val = s.toggle() ? s.lv != c : c;
                }
                // One action per pin. If A's and B's pins overlap (also through p^1), only B's action happens there: 10(6).
                struct Act {
                    bool on = false;
                    unsigned O = 0;
                    bool b = false;
                };
                std::array<Act, 4> act{};
                const auto name = [&](unsigned O, unsigned p) {
                    act[p] = Act{true, O, val};
                    if (diff) act[p ^ 1] = Act{true, O, !val};
                };
                if (bit(w, 27)) name(OWN_A, bits(w, 26, 25));
                if (bit(w, 24)) name(OWN_B, bits(w, 23, 22));
                // AMBIG 28: "A if ae, else B" is taken literally: a BIT with neither ae nor be sets bo = B.
                if (!endpoint) n.bo = bit(w, 27) ? OWN_A : OWN_B;
                for (int p = 0; p < 4; p++) {
                    const Act& a = act[static_cast<size_t>(p)];
                    if (!a.on) continue;
                    if (me(a.O)) drive(n, E, p, a.b);
                    else if (endpoint) release(h, n, E, p);
                    else if (own(s, a.O, crc)) own_drive(h, n, p, a.O, a.b);
                    else setdir(h, s, n, p, a.O);
                }
                complete();
                break;
            }

            case 4:  // GET
                if (!tgo) break;
                get(s, n, h, w, l, me);
                complete();
                break;

            case 5: {  // CHOICE
                const unsigned O = bits(w, 27, 26);
                const int p = static_cast<int>(bits(w, 25, 24)), q = static_cast<int>(bits(w, 20, 19));
                const bool v = bit(w, 23);
                int outcome = -1;
                if (me(O)) {
                    if (tgo) {
                        const int pin = s.osel < 2 ? p : q;
                        const bool b = s.osel < 2 ? v : s.osel == 2;
                        drive(n, E, pin, b);
                        if (!(b && s.od(pin)) || bit(le, pin)) outcome = s.osel < 2 ? 0 : s.osel == 2 ? 1 : 2;
                    }
                } else {
                    const size_t side = endpoint ? E : near(O);
                    int seen = -1;
                    if (bit(l[side], p) == v) seen = 0;
                    else if (bit(l[side], q) && !bit(s.lprev[side], q)) seen = 1;
                    else if (!bit(l[side], q) && bit(s.lprev[side], q)) seen = 2;
                    const bool relay = !endpoint && !v && is_relay(p, O);
                    if (!relay) outcome = seen;
                    if (relay) {
                        if (s.ph == 0) {
                            if (seen >= 0) {
                                n.osel = seen == 0 ? 0 : seen == 1 ? 2 : 3;
                                if (seen == 0) drive(n, near(O), p, false);
                                relay_taken(p, O);
                            }
                        } else if (s.ph == 1) {
                            relay_far_high(p, O);
                        } else if (tgo) {
                            if (s.osel < 2) drive(n, far(O), p, false);
                            else { drive(n, far(O), q, s.osel == 2); r.own = q; }
                            outcome = s.osel < 2 ? 0 : s.osel == 2 ? 1 : 2;
                        }
                    } else if (endpoint) {
                        release(h, n, E, p);
                        release(h, n, E, q);
                    } else {
                        setdir(h, s, n, q, O);
                        if (!s.str(p)) setdir(h, s, n, p, O);
                        // str[p] = 1, v = 1 and outcome 0: completes and drives nothing: 10(7)
                        if (s.str(p) && outcome == 0 && !v) {
                            drive(n, X, p, false);
                            drive(n, Y, p, false);
                            n.dir[static_cast<size_t>(p)] = 0;
                        }
                    }
                }
                if (outcome >= 0) {
                    n.ph = 0;
                    r.event = true;
                    if (outcome == 0) complete();
                    else jump(s.pc + 1u + static_cast<unsigned>(outcome));
                }
                timeout();
                break;
            }

            case 6: {  // LOAD
                const unsigned O = bits(w, 27, 26);
                const bool imm = bit(w, 25), wait = bit(w, 24), rev = bit(w, 23);
                const uint8_t raw_data = static_cast<uint8_t>(io.tx_item & 0xFF);
                const uint8_t data = rev ? rev8(raw_data) : raw_data;
                const uint8_t sel = static_cast<uint8_t>(bits(io.tx_item, 9, 8));
                if (me(O)) {
                    if (!imm && io.tx_avail) {
                        io.tx_pop = true;
                        n.O = data;
                        n.osel = sel;
                    } else if (!imm && wait) {
                        break;  // stall
                    } else {
                        n.O = static_cast<uint8_t>(bits(w, 7, 0));
                        n.osel = static_cast<uint8_t>(bits(w, 9, 8));
                    }
                } else if (!endpoint) {
                    n.rep = false;
                    if (!imm && io.tx_avail) {
                        io.tx_pop = true;
                        if (sel == 1) {
                            const unsigned owner = O == OWN_B ? OWN_B : OWN_A;  // ANY counts as A
                            n.rep = true;
                            n.ro = static_cast<uint8_t>(owner);
                            n.O = data;
                            n.mod[owner] = true;
                        }
                    }
                }
                complete();
                break;
            }

            case 7:  // PUSH
                push(s, n, h, w, io);
                complete();
                break;

            case 8: {  // JMP
                const unsigned cond = bits(w, 27, 24), tgt = bits(w, 16, 9);
                if (cond == 1 || cond == 2) {
                    if (!bit(w, 23)) loop_rule(cond, tgt);
                    else if (s.L[cond - 1] == 1) jump(tgt);  // inv: only a test, nothing is counted, stf is kept
                    else complete();
                    break;
                }
                const int p = static_cast<int>(bits(w, 22, 21));
                bool t = false;
                switch (cond) {
                    case 0: t = true; break;
                    case 3: t = s.CRC == 0; break;
                    case 4: t = s.lost; break;
                    case 5: t = s.lerr; break;
                    case 6: t = s.eop; break;
                    case 7: t = s.tmof; break;
                    case 8: t = io.tx_avail; break;
                    case 9: t = s.role == ROLE_A; break;
                    case 10: t = s.role == ROLE_B; break;
                    case 11: t = s.TC >= s.ts(bits(w, 8, 0)); break;
                    case 12:  // physical sides, not E
                        t = bit(bit(w, 20) ? ly : lx, p); break;
                    case 13: t = s.blocked; break;
                    case 14: t = s.due(); break;
                    case 15: t = bit(s.osel, 0); break;
                    default: break;
                }
                if (t != bit(w, 23)) jump(tgt);
                else complete();
                break;
            }

            case 9: {  // JR
                const uint32_t mask = bits(w, 24, 17), val = bits(w, 7, 0);
                const uint32_t reg = (bit(w, 27) ? s.r1 : s.r0) & 0xFFu;
                const bool t = (reg & mask) == (val & mask);
                if (t != bit(w, 26)) jump(bits(w, 16, 9));
                else complete();
                break;
            }

            case 10:  // SET
                set(s, n, bits(w, 27, 24), static_cast<uint16_t>(w & 0xFFFF));
                complete();
                break;

            case 11: {  // DRV
                if (!tgo) break;
                const unsigned O = bits(w, 27, 26), a = bits(w, 23, 22);
                const int p = static_cast<int>(bits(w, 25, 24));
                const bool solo = bit(w, 21);
                if (me(O) && a < 2) drive(n, E, p, a == 1);
                else if (me(O)) release(h, n, E, p);
                else if (solo) {}  // only the wait
                else if (endpoint) release(h, n, E, p);
                else setdir(h, s, n, p, O);
                complete();
                break;
            }

            default:  // every op not listed is a NOP
                complete();
                break;
        }
        return r;
    }

    // BIT and GET, MID: does the core replace the bits of owner O?
    static bool own(const Core& s, unsigned O, bool crc) { return crc ? s.mod[O] : (s.rep && s.ro == O); }

    template <class Me>
    static void get(const Core& s, Core& n, const HostRegs& h, uint32_t w, const std::array<uint8_t, 2>& l, const Me& me) {
        const bool ae = bit(w, 27), be = bit(w, 24);
        if (!ae && !be) return;
        const int ap = static_cast<int>(bits(w, 26, 25)), bp = static_cast<int>(bits(w, 23, 22));
        const bool line = bit(w, 21), diff = bit(w, 18), crcx = bit(w, 17), raw = bit(w, 16), lst = bit(w, 15),
                   fold = bit(w, 14), arb = bit(w, 13);
        const int chip = static_cast<int>(bits(w, 20, 19));

        const size_t E = s.own_side();
        const auto b = [&](unsigned O, int p) -> bool {
            if (me(O)) {
                if (!arb) return bit(s.v[E], p);
                if (bit(l[E], p) != bit(s.v[E], p)) {
                    n.lost = true;
                    n.role = ROLE_MON;
                    release_side(h, n, E);
                }
                return bit(l[E], p);
            }
            if (s.role != ROLE_MID) return bit(l[E], p);
            return own(s, O, crcx) ? bit(s.v[far(O)], p) : bit(l[near(O)], p);
        };
        // both bits are checked for a lost arbitration, also when line = 1: 10(8)
        const bool bA = ae ? b(OWN_A, ap) : false;
        const bool bB = be ? b(OWN_B, bp) : false;
        const unsigned o1 = ae ? OWN_A : OWN_B;
        const bool b1 = ae ? bA : bB;
        const int p1 = ae ? ap : bp;

        if (diff) {
            const uint8_t shown = l[s.role == ROLE_MID ? near(o1) : E];
            if (!bit(shown, p1) && !bit(shown, p1 ^ 1)) n.eop = true;
        }

        const auto shift = [](uint16_t r, bool x) { return static_cast<uint16_t>((r << 1) | (x ? 1 : 0)); };
        bool commit = false, cbit = false;
        if (!line) {
            if (ae) n.r0 = shift(s.r0, bA);
            if (be) n.r1 = shift(s.r1, bB);
            n.stf = false;
            commit = true;
            cbit = b1;
        } else {
            const bool c = s.toggle() ? b1 != s.lv : b1;
            n.lv = b1;
            const uint8_t q = with_bit(s.cb, chip, c);
            n.cb = q;
            if (!lst) return;
            bool m0 = true, m1 = true;
            for (int i = 0; i <= chip; i++) {
                m0 = m0 && s.ltab(s.lpb, false, static_cast<unsigned>(i)) == bit(q, i);
                m1 = m1 && s.ltab(s.lpb, true, static_cast<unsigned>(i)) == bit(q, i);
            }
            const bool dec = m1;
            if (!m0 && !m1) n.lerr = true;
            n.lpb = dec;
            if (!raw && s.due()) {  // a stuff bit; the lpb in the check is the previous data bit
                n.stf = true;
                n.runlen = s.stype() ? 0 : 1;
                if (dec != (s.stype() ? false : !s.lpb)) n.lerr = true;
            } else {
                n.stf = false;
                const uint8_t inc = s.runlen == 7 ? uint8_t(7) : static_cast<uint8_t>(s.runlen + 1);
                if (raw) n.runlen = 0;
                else if (s.stype()) n.runlen = dec ? inc : 0;
                else n.runlen = (s.runlen != 0 && dec == s.lpb) ? inc : 1;
                if (o1 == OWN_A) n.r0 = shift(s.r0, dec);
                else n.r1 = shift(s.r1, dec);
                commit = true;
                cbit = dec;
            }
        }
        if (commit) {
            if (!crcx) n.O = static_cast<uint8_t>((s.O << 1) | 1);
            if (fold) {
                const bool x = crcx ? cbit != s.crcinv() : cbit;
                const bool fb = bit(s.CRC, 31) != x;
                n.CRC = (s.CRC << 1) ^ (fb ? s.POLY : 0);
            }
        }
    }

    static void push(const Core& s, Core& n, const HostRegs& h, uint32_t w, Io& io) {
        const uint32_t tag = bits(w, 27, 24);
        uint8_t b = 0;
        switch (bits(w, 23, 21)) {
            case 0: b = static_cast<uint8_t>(s.r0); break;
            case 1: b = static_cast<uint8_t>(s.r0 >> 8); break;
            case 2: b = static_cast<uint8_t>(s.r1); break;
            case 3: b = static_cast<uint8_t>(s.r1 >> 8); break;
            case 4: b = static_cast<uint8_t>(bits(w, 7, 0)); break;
            case 5: b = static_cast<uint8_t>(s.TC); break;
            case 6: b = static_cast<uint8_t>(s.TC >> 8); break;
            default:
                b = static_cast<uint8_t>((s.role << 6) | (s.blocked << 5) | (s.lost << 4) | (s.lerr << 3) | (s.eop << 2) |
                                         (s.tmof << 1) | (s.CRC == 0 ? 1 : 0));
        }
        if (bit(w, 20)) b = rev8(b);

        // Rules
        bool deny_hit = false, allow_tag = false, allow_hit = false;
        for (uint32_t rule : h.rule) {
            const uint32_t mask = bits(rule, 15, 8), value = bits(rule, 7, 0);
            if (!bit(rule, 21) || bits(rule, 19, 16) != tag) continue;
            const bool match = (b & mask) == (value & mask);
            if (bit(rule, 20)) {
                deny_hit = deny_hit || match;
            } else {
                allow_tag = true;
                allow_hit = allow_hit || match;
            }
        }
        const bool viol = deny_hit || (allow_tag && !allow_hit);
        if (viol) {
            if (s.role == ROLE_A || s.role == ROLE_B) {
                n.role = ROLE_MON;
                release_side(h, n, s.own_side());
            } else if (s.role == ROLE_MID) {
                n.blocked = true;
                n.alert = true;
                if (s.take()) {  // takeover: side Y keeps d and v; dir := 0 also stops the forwarding of this cycle
                    n.role = ROLE_A;
                    n.fy = true;
                    n.dir = {};
                    n.blank = {};
                    release_side(h, n, X);
                }
            } else {
                n.alert = true;
            }
        }
        if (!bit(w, 19) && bit(h.tagen, static_cast<int>(tag))) {
            if (io.rx_full) {
                n.ovf = true;
            } else {
                io.rx_push = true;
                io.rx_item = static_cast<uint16_t>((viol << 13) | (s.blocked << 12) | (tag << 8) | b);
            }
        }
    }

    static void set(const Core& s, Core& n, uint32_t dst, uint16_t val) {
        switch (dst) {
            case 0: case 1: case 2: case 3: n.K[dst] = val; break;
            case 4: n.TMO = val; break;
            case 5: n.PRE = static_cast<uint8_t>(val); break;
            case 6: n.L[0] = static_cast<uint8_t>(val); break;
            case 7: n.L[1] = static_cast<uint8_t>(val); break;
            case 8: n.CRC = (uint32_t(val) << 16) | (s.CRC & 0xFFFF); break;
            case 9: n.CRC = (s.CRC & 0xFFFF0000) | val; break;
            case 10: n.POLY = (uint32_t(val) << 16) | (s.POLY & 0xFFFF); break;
            case 11: n.POLY = (s.POLY & 0xFFFF0000) | val; break;
            case 12: n.LTAB = val; break;
            case 13: n.LCFG = static_cast<uint8_t>(val); break;
            case 14: n.PINS = val; break;
            default: break;  // 15 nothing
        }
    }
};

}  // namespace bouncer
