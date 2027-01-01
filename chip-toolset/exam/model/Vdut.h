// The examinee's model, dressed up as the chip. It needs model/model.hpp with:
//   struct Model { uint8_t uo_out, uio_out, uio_oe; Model(uint32_t seed); void clock(uint8_t ui_in, uint8_t uio_in, bool rst_n); };
// clock() is one rising clock edge. The three outputs change only there. seed: fill all registers with random values from it.   SPDX-License-Identifier: Apache-2.0
#pragma once
#include "verilated.h"
#include "model.hpp"
struct Vdut {
  uint8_t ui_in = 0, uio_in = 0, ena = 1, rst_n = 1, clk = 0, uo_out = 0, uio_out = 0, uio_oe = 0; bool was = false; Model m;
  explicit Vdut(VerilatedContext* c) : m(c->seed = c->seed * 1664525u + 1013904223u) { out(); }
  void out() { uo_out = m.uo_out; uio_out = m.uio_out; uio_oe = m.uio_oe; }
  void eval() { if (clk && !was) { m.clock(ui_in, uio_in, rst_n); out(); } was = clk; }
  void final() {}
};
