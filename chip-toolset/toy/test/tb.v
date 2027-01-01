// Test of the toy chip against a second description of what it should do. SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
module tb;
  reg clk = 0, rst_n = 0; reg [7:0] ui = 0; wire [7:0] uo, uio, oe; integer i, bad = 0, seed; reg [7:0] h [0:8]; reg [15:0] cnt, sum, x;
  tt_um_toy dut (.ui_in(ui), .uo_out(uo), .uio_in(8'd0), .uio_out(uio), .uio_oe(oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));
  always #10 clk = ~clk;
  initial begin
    if (!$value$plusargs("seed=%d", seed)) seed = 1;
    for (i = 0; i < 9; i = i + 1) h[i] = 0; cnt = 0; sum = 0;
    repeat (3) @(negedge clk); rst_n = 1;
    for (i = 0; i < 2000; i = i + 1) begin
      ui = $random(seed); x = {h[1], h[0]} ^ cnt; @(negedge clk);
      sum = sum + x; cnt = cnt + 1; {h[7], h[6], h[5], h[4], h[3], h[2], h[1], h[0]} = {h[6], h[5], h[4], h[3], h[2], h[1], h[0], ui};
      if (uo !== (sum[15:8] ^ h[7]) || uio !== cnt[15:8] || oe !== {8{ui[0]}}) begin bad = bad + 1; if (bad < 4) $display("FAIL clock %0d: out %h, want %h", i, uo, sum[15:8] ^ h[7]); end
    end
    if (bad == 0) $display("ok"); else $display("%0d clocks wrong", bad); $finish;
  end
endmodule
