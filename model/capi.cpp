// C ABI over model.hpp, for Python ctypes. Everything is uint32_t so that arrays are plain c_uint32 arrays.
//
// in  (6 words):  we, re, addr, wdata, ui_in, uio_in
// out (5 words):  uo_out, uio_out, uio_oe, irq, bus_rdata
// dbg (15 words): done, pc, T, r0, r1, O, L0, L1, CRC, role, flags, xd, xv, yd, yv
//                 flags = halted[7] ovf[6] alert[5] tmof[4] eop[3] lerr[2] lost[1] blocked[0]
#include "model.hpp"

#include <new>

using bouncer::Debug;
using bouncer::In;
using bouncer::Model;
using bouncer::Out;

namespace {
constexpr uint32_t IN_WORDS = 6, OUT_WORDS = 5, DBG_WORDS = 15;

void put_out(const Out& o, uint32_t* w) {
    w[0] = o.uo_out;
    w[1] = o.uio_out;
    w[2] = o.uio_oe;
    w[3] = o.irq;
    w[4] = o.bus_rdata;
}

void put_dbg(const Debug& d, uint32_t* w) {
    const uint32_t v[DBG_WORDS] = {d.done, d.pc, d.T,    d.r0,    d.r1, d.O,  d.L0, d.L1,
                                   d.CRC,  d.role, d.flags, d.xd, d.xv, d.yd, d.yv};
    for (uint32_t i = 0; i < DBG_WORDS; i++) w[i] = v[i];
}

void step_one(Model& m, const uint32_t* in, uint32_t* out) {
    In i;
    i.bus_we = in[0] != 0;
    i.bus_re = in[1] != 0;
    i.bus_addr = static_cast<uint16_t>(in[2] & 0x7FFF);
    i.bus_wdata = in[3];
    i.ui_in = static_cast<uint8_t>(in[4]);
    i.uio_in = static_cast<uint8_t>(in[5]);
    Out o;
    m.step(i, o);
    if (out) put_out(o, out);
}
}  // namespace

#define API extern "C" __attribute__((visibility("default")))

// NULL if ncores is not 1..16
API void* bm_create(int ncores) {
    try {
        return new Model(ncores);
    } catch (...) {
        return nullptr;
    }
}
API void bm_destroy(void* h) { delete static_cast<Model*>(h); }
API void bm_reset(void* h) { static_cast<Model*>(h)->reset(); }
API int bm_ncores(void* h) { return static_cast<Model*>(h)->NCORES; }

// Pads and irq of the current cycle without stepping (out[4] = 0). For test benches that loop pads back.
API void bm_peek(void* h, uint32_t* out) { put_out(static_cast<Model*>(h)->outputs(), out); }

API void bm_step(void* h, const uint32_t* in, uint32_t* out) { step_one(*static_cast<Model*>(h), in, out); }

// n cycles. in: n*6 words. out: n*5 words or NULL. dbg: n*ncores*15 words or NULL (cycle, then core, then field).
API void bm_step_n(void* h, uint32_t n, const uint32_t* in, uint32_t* out, uint32_t* dbg) {
    Model& m = *static_cast<Model*>(h);
    for (uint32_t c = 0; c < n; c++) {
        step_one(m, in, out);
        in += IN_WORDS;
        if (out) out += OUT_WORDS;
        if (dbg)
            for (int k = 0; k < m.NCORES; k++, dbg += DBG_WORDS) put_dbg(m.debug(k), dbg);
    }
}

// Returns 0, or -1 if there is no such core.
API int bm_debug(void* h, int core, uint32_t* dbg) {
    const Model& m = *static_cast<Model*>(h);
    if (core < 0 || core >= m.NCORES) return -1;
    put_dbg(m.debug(core), dbg);
    return 0;
}
