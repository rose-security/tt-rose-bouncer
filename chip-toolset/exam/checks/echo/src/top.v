// A chip that is only a bundle of wires: the host moves the wires of the language itself, and sees them. SPDX-License-Identifier: Apache-2.0
//   ui[3:0] level for uio[3:0], ui[7:4] = 1: drive it.   uo[3:0] = uio[3:0], uo[7:4] = ui[3:0]
module tt_um_echo (input wire [7:0] ui_in, output wire [7:0] uo_out, input wire [7:0] uio_in, output wire [7:0] uio_out, output wire [7:0] uio_oe, input wire ena, input wire clk, input wire rst_n);
  assign uio_out = {4'd0, ui_in[3:0]}; assign uio_oe = {4'd0, ui_in[7:4]}; assign uo_out = {ui_in[3:0], uio_in[3:0]};
  wire unused = &{uio_in, ena, clk, rst_n};
endmodule
