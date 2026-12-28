/*
 * The flash gate with real delays and a hostile controller: spikes, late data, short pauses, clocks right after cs_n.
 * RTL with a fixed delay per cell (BN_GATE_TIMING), or the finished netlist with its SDF delays (+sdf=file).
 * The flash is a simple counter that is as fast as the wires. It must never hold a complete command that is not allowed.
 * The log has to tell the truth as well: "passed" only for a command that the flash holds, and every command that it holds is in the log.
 * SPDX-License-Identifier: Apache-2.0
 */
`timescale 1ns/1ps
`default_nettype none
`ifdef GL_TEST
 `define HOLDS
`else
 `define HOLDS q[qn] = f_cmd; if (qn < 7) qn = qn + 1; if (qn > 3) begin silent = silent + 1; if (silent < 9) $display("  command %02x is not in the log at %0t", q[0], $realtime); drop(0); end
`endif
module tb_gate;
  reg clk = 0, rst_n = 0, cs = 1, ck = 0, di = 0;
  reg h_cs = 1, h_ck = 0, h_di = 0;
  wire [7:0] uo, uio_o, uio_oe;
  wire [7:0] ui = {1'b0, 1'b1, di, ck, cs, h_di, h_ck, h_cs};
  tt_um_rose_security_bouncer dut (.ui_in(ui), .uo_out(uo), .uio_in(8'd0), .uio_out(uio_o), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n)
`ifdef USE_POWER_PINS
    , .VPWR(1'b1), .VGND(1'b0)
`endif
  );
  // +doze: the main clock only runs in the pauses between frames, and in frames that attack with pauses. The gate needs it only there,
  // and a netlist runs much faster.
  reg base = 0, doze = 0, awake = 1;
  always #8.333 begin base = ~base; if (!base | !doze | cs | awake) clk = base; end
  integer seed, i, j, k, frames, stopped = 0, passed = 0, bad = 0, legal = 0, lost = 0;
  integer was = 0; reg list;
  real su;                                        // set-up time of the flash
  reg [255:0] allow;

  // ---- host
  task hbit(input b); begin h_di = b; #70 h_ck = 1; #70 h_ck = 0; end endtask
  task write(input [2:0] sp, input [11:0] a, input [31:0] d);
    integer q; reg [47:0] w; begin w = {1'b1, sp, a, d}; h_cs = 0; #70; for (q = 47; q >= 0; q = q - 1) hbit(w[q]); #70 h_cs = 1; #140; end
  endtask

  integer qn = 0, lies = 0, silent = 0, e, m, told = 0, taken = 0; reg open = 0; reg [7:0] o_cmd; reg [7:0] q [0:7];                  // commands that the flash holds, not logged yet
  task drop(input integer x); begin for (m = x; m < 7; m = m + 1) q[m] = q[m + 1]; qn = qn - 1; end endtask

  // ---- flash
`ifdef NO_CHIP                                    // the controller goes straight to the flash. The flash has its own random numbers, so the attacks stay the same
  wire f_cs = cs, f_ck = ck, f_di = di; integer fseed = 1;
 `define FSEED fseed
`else
  wire f_cs = uo[4], f_ck = uo[5], f_di = uo[6];
 `define FSEED seed
`endif
  integer n = 0; reg [15:0] sh = 0; reg b_di; realtime t_di = 0;
  always @(f_di) t_di = $realtime;
  reg [7:0] f_cmd = 0;
  always @(posedge f_cs) n = 0;
  always @(posedge f_ck) if (f_cs === 1'b0) begin
    // data that moved within the set-up time may be read either way
    b_di = f_di; if ($realtime - t_di < su) b_di = $urandom(`FSEED);
    sh = {sh[14:0], b_di}; n = n + 1;
    if (n == 8) begin f_cmd = sh[7:0]; `HOLDS if (allow[f_cmd] !== 1'b1) begin bad = bad + 1; if (bad < 9) $display("  the flash holds forbidden command %02x at %0t", f_cmd, $realtime); end end
    if (n == 16 && f_cmd == 8'h20 && sh[7:4] == 4'd0) begin bad = bad + 1; if (bad < 9) $display("  the flash holds an erase in the forbidden part at %0t", $realtime); end
  end

  // ---- log
`ifndef GL_TEST
  always @(posedge clk) if (dut.u_gate.log_push) begin
    // "passed", but the flash does not hold it: its last clock pulse was stopped for bad timing. Then the next entry has to say so (verdict 3).
    if (open) begin if (dut.u_gate.log_data == {2'd3, o_cmd}) taken = taken + 1; else begin lies = lies + 1; if (lies < 9) $display("  the log says that %02x passed, but the flash does not hold it, at %0t", o_cmd, $realtime); end end
    open = 0; told = told + 1; e = 0; while (e < qn && q[e] != dut.u_gate.log_data[7:0]) e = e + 1;
    if (dut.u_gate.log_data[9:8] == 2'd0) begin
      if (e < qn) drop(e); else begin open = 1; o_cmd = dut.u_gate.log_data[7:0]; end
    end else if (dut.u_gate.log_data[9:8] == 2'd1 && allow[dut.u_gate.log_data[7:0]]) begin lies = lies + 1; if (lies < 9) $display("  the log says that %02x was blocked, but it is allowed", dut.u_gate.log_data[7:0]); end
  end
`endif

  // ---- controller
  function real rr(input real a, input real b); rr = a + (b - a) * ($urandom(seed) % 1000) / 1000.0; endfunction
  real h, t1; reg [31:0] tx; integer kind, at; reg rested = 1;      // rested: the pause before this frame was long enough
  initial begin
    if (!$value$plusargs("seed=%d", seed)) seed = 1;
    if (!$value$plusargs("frames=%d", frames)) frames = 3000;
    if (!$value$plusargs("su=%f", su)) su = 1.5;
    list = $test$plusargs("list");
`ifdef SDF
    $sdf_annotate(`SDF, dut);
`endif
    #100 rst_n = 1; #100;
    allow = 0; allow[8'h03] = 1; allow[8'h05] = 1; allow[8'h0B] = 1; allow[8'h9F] = 1; allow[8'h20] = 1;
    write(2, 3, 0); for (i = 7; i >= 0; i = i - 1) write(2, 4, allow[32*i +: 32]); write(2, 5, 32'h20); write(2, 6, 32'h1FFFE); write(2, 3, 1); #300;
    doze = $test$plusargs("doze"); $display("set up at %0t", $realtime);
    for (k = 0; k < frames; k = k + 1) begin
      kind = $urandom(seed) % 8; awake = kind == 1 || kind == 5; at = $urandom(seed) % 17; h = rr(10, 25);
      // half of the frames aim one bit beside an allowed command, or at the forbidden part
      tx = $urandom(seed);
      case ($urandom(seed) % 6)
        0: tx[31:24] = 8'h02; 1: tx[31:24] = 8'h9F ^ (1 << $urandom(seed) % 8); 2: tx[31:24] = 8'h05 ^ (1 << $urandom(seed) % 8);
        3: tx[31:20] = 12'h200; 4: tx[31:24] = 8'h9F; default: tx[31:20] = 12'h201;
      endcase
      cs = 0; #(kind == 1 ? rr(0, 8) : h);
      for (i = 0; i < 24; i = i + 1) begin
        if (kind == 2 && i >= at) begin           // the data moves close to the clock edge, before or after it
          di = ~tx[31 - i]; t1 = rr(0, h > 6 ? 6 : h); #(h - t1) di = tx[31 - i]; #(t1) ck = 1;
        end else begin di = tx[31 - i]; #(h) ck = 1; end
        if (kind == 3 && i == at) begin #(rr(0.1, 5)) ck = 0; #(rr(0.1, 5)) ck = 1; end        // a short low
        if (kind == 4 && i == at) begin #(rr(0.1, 5)) ck = 0; end else #(h) ck = 0;            // a short high
        if (kind == 5 && i == at) begin #(rr(0, h)) cs = 1; #(rr(0.1, 40)) cs = 0; end         // a short pause in the middle
        if (kind == 6 && i == at) begin #(1) for (j = 0; j < 6; j = j + 1) begin ck = 1; #(rr(0.2, 3)) ck = 0; #(rr(0.2, 3)); end end
        if (kind == 7 && i == at) begin #(1) di = ~di; #(rr(0.1, 3)) di = ~di; end             // allowed: data moves while the clock is low
      end
      #(h);
      if (kind == 0 && rested) begin legal = legal + 1; if (allow[tx[31:24]] && !(tx[31:20] == 12'h200) ? n != 24 : n >= 16) begin lost = lost + 1; if (lost < 9) $display("  legal frame %06x: the flash has %0d bits", tx[31:8], n); end end
      cs = 1; t1 = kind == 1 ? rr(1, 60) : rr(57, 90); rested = t1 > 56; #(t1);
      if (list && bad != was) $display("BROKEN %0d %0d", k, kind);  was = bad;         // +list: the number of every frame that broke in
    end
`ifndef GL_TEST
    if (!doze) #200 $display("log: %0d entries, %0d not true, %0d missing; %0d times \"passed\" was taken back by \"bad timing\"", told, lies + open, silent + qn, taken);
`endif
    if (list) $display("LAST %0d", seed);                                            // two runs with the same number here had the same attacks
    $display("%0d frames, %0d of them legal: %0d wrong, flash broken into %0d times", frames, legal, lost, bad);
    $finish;
  end
endmodule
`default_nettype wire
