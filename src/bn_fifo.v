/* Small register FIFO. An item written in cycle c can be read from c+1. SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module bn_fifo #(parameter W = 8, parameter LG = 3) (
    input  wire         clk, rst_n, clr,
    input  wire         push,
    input  wire [W-1:0] din,
    input  wire         pop,
    input  wire         nx,        // 1: show the item after the first one
    output wire [W-1:0] dout,
    output wire         ne,
    output wire         full,
    output wire [LG:0]  count
);
  reg [W-1:0] mem [0:(1<<LG)-1];
  reg [LG:0] wp, rp;
  assign count = wp - rp;
  assign ne    = (wp != rp);
  assign full  = count[LG];
  wire [LG-1:0] ra = rp[LG-1:0] + {{(LG-1){1'b0}}, nx};
  assign dout  = mem[ra];
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin wp <= 0; rp <= 0; end
    else if (clr) begin wp <= 0; rp <= 0; end
    else begin
      if (push & ~full) wp <= wp + 1'b1;
      if (pop & ne)     rp <= rp + 1'b1;
    end
  end
  always @(posedge clk) if (push & ~full) mem[wp[LG-1:0]] <= din;
endmodule
`default_nettype wire
