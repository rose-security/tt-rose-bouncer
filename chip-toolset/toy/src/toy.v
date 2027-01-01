// Toy chip: only there to try the tools. SPDX-License-Identifier: Apache-2.0
`default_nettype none
module tt_um_toy (input wire [7:0] ui_in, output wire [7:0] uo_out, input wire [7:0] uio_in, output wire [7:0] uio_out, output wire [7:0] uio_oe, input wire ena, input wire clk, input wire rst_n);
  reg [15:0] cnt; reg [63:0] sh; reg [15:0] sum;
  always @(posedge clk) if (!rst_n) begin cnt <= 0; sh <= 0; sum <= 0; end
    else begin cnt <= cnt + 1'b1; sh <= {sh[55:0], ui_in}; sum <= sum + (sh[15:0] ^ cnt); end
  assign uo_out = sum[15:8] ^ sh[63:56]; assign uio_out = cnt[15:8]; assign uio_oe = {8{ui_in[0]}};
  wire _unused = &{1'b0, ena, uio_in};
endmodule
