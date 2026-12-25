/* 256 x 32 program memory: one IHP SRAM macro. SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
module bn_mem (
    input  wire        clk,
    input  wire        en,
    input  wire        we,
    input  wire [7:0]  addr,
    input  wire [31:0] d,
    output wire [31:0] q
);
`ifdef BN_BEHAV_MEM
  reg [31:0] mem [0:255];
  reg [31:0] qr;
  always @(posedge clk) if (en) begin
    if (we) mem[addr] <= d; else qr <= mem[addr];
  end
  assign q = qr;
`else
  RM_IHPSG13_1P_256x32_c2_bm_bist sram (
      .A_CLK(clk), .A_MEN(en), .A_WEN(we), .A_REN(~we), .A_ADDR(addr), .A_DIN(d), .A_DLY(1'b1), .A_DOUT(q),
      .A_BM(32'hFFFF_FFFF), .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0),
      .A_BIST_REN(1'b0), .A_BIST_ADDR(8'd0), .A_BIST_DIN(32'd0), .A_BIST_BM(32'd0));
`endif
endmodule
`default_nettype wire
