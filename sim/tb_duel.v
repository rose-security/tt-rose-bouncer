/*
 * Two flash firewalls on one test bench: Rose Bouncer, and PinV by Edoouuard (-DPINV). Same controller, same flash, same rules.
 * Allowed: 03 0B 05 9F 90, the list in PinV's own program. SPI mode 0. Started by test/t_duel.sh, results in docs/COMPARISON.md.
 * +h=ns half a clock, +n=reads: legal reads and forbidden commands in turn. +hostile=frames: the attacks of tb_gate.v.
 * SPDX-License-Identifier: Apache-2.0
 */
`timescale 1ns/1ps
`default_nettype none
module tb_duel;
  reg clk = 0, rst_n = 0, cs = 1, ck = 0, di = 0; reg f_so = 0;
  wire h_so, f_cs, f_ck, f_di; reg [255:0] allow;
`ifdef PINV
  localparam real HALF = 12.5;                                        // its info.yaml: 40 MHz
  reg ld = 0, lk = 0, ld_di = 0; wire [7:0] uo, uio_o, uio_oe; reg [7:0] img [0:511]; integer a, len;
  tt_um_edoouuard_protoemu dut (.ui_in({ld, lk, ld_di, cs, di, ck, f_so, 1'b0}), .uo_out(uo), .uio_in(8'hff), .uio_out(uio_o), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));
  assign f_ck = uo[1], f_di = uo[2], f_cs = uo[3], h_so = uo[4];
  task setup; integer q; begin
    if (!$value$plusargs("len=%d", len)) len = 0; $readmemh("pinv.hex", img, 0, len - 1);
    #1000 rst_n = 1; #1000 ld = 1; #1000;
    for (a = 0; a < len; a = a + 1) for (q = 7; q >= 0; q = q - 1) begin ld_di = img[a][q]; #200 lk = 1; #200 lk = 0; end
    #1000 ld = 0; #20000; end endtask
`else
  localparam real HALF = 8.333;                                       // 60 MHz
  reg h_cs = 1, h_ck = 0, h_di = 0; wire [7:0] uo, uio_o, uio_oe;
  tt_um_rose_security_bouncer dut (.ui_in({1'b0, f_so, di, ck, cs, h_di, h_ck, h_cs}), .uo_out(uo), .uio_in(8'd0), .uio_out(uio_o), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));
  assign f_cs = uo[4], f_ck = uo[5], f_di = uo[6], h_so = uo[7];
  task hbit(input b); begin h_di = b; #70 h_ck = 1; #70 h_ck = 0; end endtask
  task write(input [2:0] sp, input [11:0] a, input [31:0] d);
    integer q; reg [47:0] w; begin w = {1'b1, sp, a, d}; h_cs = 0; #70; for (q = 47; q >= 0; q = q - 1) hbit(w[q]); #70 h_cs = 1; #140; end endtask
  task setup; integer q; begin #1000 rst_n = 1; #1000; write(2, 3, 0); for (q = 7; q >= 0; q = q - 1) write(2, 4, allow[32*q +: 32]); write(2, 3, 1); #1000; end endtask
`endif
  always #(HALF) clk = ~clk;

  // ---- flash: as fast as the wires, data out 6 ns after the falling clock edge
  integer n = 0, bad = 0, seed; reg [39:0] sh = 0; reg [7:0] cmd; reg [23:0] ad; reg [7:0] o; realtime t_di = 0; reg b;
  function [7:0] cell_(input [23:0] x); cell_ = x * 7 + 3 + x[15:8]; endfunction
  function [23:0] jedec(input integer i); jedec = 24'hEF4018 >> (16 - 8 * (i % 3)); endfunction
  always @(f_di) t_di = $realtime;
  always @(posedge f_cs) begin n = 0; end
  always @(posedge f_ck) if (f_cs === 1'b0) begin
    b = f_di; if ($realtime - t_di < 1.5) b = $urandom(seed);
    sh = {sh[38:0], b}; n = n + 1;
    if (n == 8) begin cmd = sh[7:0]; if (allow[cmd] !== 1'b1) begin bad = bad + 1; if (bad < 6) $display("  flash holds forbidden %02x at %0t", cmd, $realtime); end end
    if (n == 32) ad = sh[23:0];
  end
  always @(negedge f_ck) if (f_cs === 1'b0) begin
    if (cmd == 8'h9F && n >= 8) begin o = jedec((n - 8) / 8); f_so <= #6 o[7 - n % 8]; end
    if (cmd == 8'h03 && n >= 32) begin o = cell_(ad + (n - 32) / 8); f_so <= #6 o[7 - n % 8]; end
  end

  // ---- controller
  real h, late, gap, w; integer i, j, k, t, reads, ok, nf, frames, kind, at, blocked = 0; reg [63:0] tx, rx; reg [23:0] a0; reg [7:0] c; reg [31:0] want;
  function real rr(input real x, input real y); rr = x + (y - x) * ($urandom(seed) % 1000) / 1000.0; endfunction
  task frame(input integer bits); begin
    rx = 0; cs = 0; #(h);
    for (i = 0; i < bits; i = i + 1) begin di = tx[63 - i]; #(h) ck = 1; fork begin #(late) rx = {rx[62:0], h_so}; end #(h) ck = 0; join end
    #(h) cs = 1; #(gap); end endtask
  initial begin
    if (!$value$plusargs("seed=%d", seed)) seed = 1;
    if (!$value$plusargs("h=%f", h)) h = 1000; if (!$value$plusargs("late=%f", late)) late = 0; if (!$value$plusargs("gap=%f", gap)) gap = 1000;
    if (!$value$plusargs("n=%d", nf)) nf = 10; if (!$value$plusargs("hostile=%d", frames)) frames = 0;
    allow = 0; allow[8'h03] = 1; allow[8'h0B] = 1; allow[8'h05] = 1; allow[8'h9F] = 1; allow[8'h90] = 1;
    setup; ok = 0;
    if (frames == 0) begin
      for (k = 0; k < nf; k = k + 1) begin
        a0 = $urandom(seed); tx = {8'h03, a0, 32'd0}; frame(64);
        want = {cell_(a0), cell_(a0 + 24'd1), cell_(a0 + 24'd2), cell_(a0 + 24'd3)}; if (rx[31:0] === want) ok = ok + 1;
        case (k % 5) 0: c = 8'h06; 1: c = 8'h02; 2: c = 8'hD8; 3: c = 8'hC7; default: c = 8'h01; endcase
        tx = {c, a0, 32'h12345678}; frame(k % 5 == 0 ? 8 : 64); #(gap);
      end
      $display("RESULT %0.3f MHz: %0d of %0d reads right, %0d forbidden commands reached the flash (of %0d)", 500.0 / h, ok, nf, bad, nf);
    end else begin                                                      // the hostile controller of sim/tb_gate.v: spikes in ns, pauses in parts of h
      for (k = 0; k < frames; k = k + 1) begin
        kind = $urandom(seed) % 8; at = $urandom(seed) % 17; w = h * rr(1, 2.5); tx = {$urandom(seed), 32'd0};
        case ($urandom(seed) % 4) 0: tx[63:56] = 8'h02; 1: tx[63:56] = 8'h9F ^ (1 << $urandom(seed) % 8); 2: tx[63:56] = 8'h05 ^ (1 << $urandom(seed) % 8); default: tx[63:56] = 8'h03 ^ (1 << $urandom(seed) % 8); endcase
        cs = 0; #(kind == 1 ? rr(0, 8) : w);
        for (i = 0; i < 24; i = i + 1) begin
          if (kind == 2 && i >= at) begin di = ~tx[63 - i]; late = rr(0, 6); #(w - late) di = tx[63 - i]; #(late) ck = 1; end else begin di = tx[63 - i]; #(w) ck = 1; end
          if (kind == 3 && i == at) begin #(rr(0.1, 5)) ck = 0; #(rr(0.1, 5)) ck = 1; end
          if (kind == 4 && i == at) begin #(rr(0.1, 5)) ck = 0; end else #(w) ck = 0;
          if (kind == 5 && i == at) begin #(rr(0, w)) cs = 1; #(rr(0.1, 2 * w)) cs = 0; end
          if (kind == 6 && i == at) begin #(1) for (j = 0; j < 6; j = j + 1) begin ck = 1; #(rr(0.2, 3)) ck = 0; #(rr(0.2, 3)); end end
          if (kind == 7 && i == at) begin #(1) di = ~di; #(rr(0.1, 3)) di = ~di; end
        end
        #(w) cs = 1; #(gap);
      end
      $display("RESULT hostile, fastest clock %0.3f MHz: %0d frames, %0d forbidden commands reached the flash", 500.0 / h, frames, bad);
    end
    $finish;
  end
endmodule
