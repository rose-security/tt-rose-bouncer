// SPDX-License-Identifier: Apache-2.0
// The outer frame that Tiny Tapeout wants. Put your chip inside.
`default_nettype none
module tt_um_my_chip (
    input  wire [7:0] ui_in, output wire [7:0] uo_out,
    input  wire [7:0] uio_in, output wire [7:0] uio_out, output wire [7:0] uio_oe,   // oe: 1 = this pin is an output now
    input  wire ena, input wire clk, input wire rst_n
);
  // two flip-flops for every input from outside
  reg [15:0] s1, s2; always @(posedge clk) begin s1 <= {uio_in, ui_in}; s2 <= s1; end
  assign uo_out = s2[7:0]; assign uio_out = 8'd0; assign uio_oe = 8'd0;
  wire _unused = &{1'b0, ena, rst_n, s2[15:8]};
endmodule
