/*
 * A recording for the web page (docs/demo): "erase all" (C7) at 50 MHz through the flash gate, first forbidden, then allowed.
 * tools/page.py runs it, as Verilog with 0.4 ns per delay cell. Times in 0.01 ns.
 * SPDX-License-Identifier: Apache-2.0
 */
`timescale 1ns/10ps
`default_nettype none
module tb_demo;
  reg clk = 0, rst_n = 0, on = 0, sh = 0, cs = 1, ck = 0, di = 0, rec = 0, ok = 0;
  reg [31:0] w = 0; wire [7:0] cmd = 8'hC7;
  wire f_cs, f_ck, f_di, c_do;
  always #8.33 clk = ~clk;
  bn_gate dut (.clk(clk), .rst_n(rst_n), .filter_on(on), .map_shift(sh), .map_din(w), .chk_cmd(32'd0), .chk_en(4'd0), .region(16'hFFFF), .fine(1'b0), .act(),
    .cs_n(cs), .sck(ck), .mosi(di), .miso_o(c_do), .cs_o(f_cs), .sck_o(f_ck), .mosi_o(f_di), .miso(1'b1), .log_push(), .log_data());

  realtime t0; integer i, r;
  always @(ck)   if (rec) $display("computer %0d %0d %b", ok, $rtoi(($realtime - t0) * 100 + 0.5), ck);
  always @(f_ck) if (rec) $display("memory %0d %0d %b", ok, $rtoi(($realtime - t0) * 100 + 0.5), f_ck);

  initial begin
    #100 rst_n = 1; #200;
    for (r = 0; r < 2; r = r + 1) begin
      ok = r; on = 0; w = {32{ok}}; @(negedge clk) sh = 1; repeat (8) @(negedge clk); sh = 0; on = 1; #200;       // the table: all commands forbidden, or all allowed
      t0 = $realtime; rec = 1; cs = 0;
      for (i = 7; i >= 0; i = i - 1) begin di = cmd[i]; #10 ck = 1; #10 ck = 0; end
      #10 cs = 1; #20 rec = 0; #200;
    end
    $finish;
  end
endmodule
`default_nettype wire
