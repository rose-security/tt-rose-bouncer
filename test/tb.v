`default_nettype none
`timescale 1ns / 1ps

/* This testbench just instantiates the module and makes some convenient wires
   that can be driven / tested by the cocotb test.py.
*/
module tb ();

  // Dump the signals to a FST file. You can view it with gtkwave or surfer.
  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end

  // Wire up the inputs and outputs:
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  wire [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  // The eight bidirectional pins are real wires with a weak pull-up. ext_oe / ext_out: somebody else drives them too.
  wire [7:0] bus;
  reg  [7:0] ext_oe, ext_out;
  genvar i;
  generate for (i = 0; i < 8; i = i + 1) begin : g_bus
    pullup (bus[i]);
    assign bus[i] = uio_oe[i] ? uio_out[i] : 1'bz;
    assign bus[i] = ext_oe[i] ? ext_out[i] : 1'bz;
  end endgenerate
  assign uio_in = bus;

  tt_um_rose_security_bouncer user_project (
      .ui_in  (ui_in),    // Dedicated inputs
      .uo_out (uo_out),   // Dedicated outputs
      .uio_in (uio_in),   // IOs: Input path
      .uio_out(uio_out),  // IOs: Output path
      .uio_oe (uio_oe),   // IOs: Enable path (active high: 0=input, 1=output)
      .ena    (ena),      // enable - goes high when design is selected
      .clk    (clk),      // clock
      .rst_n  (rst_n)     // not reset
  );

endmodule
