// A small model of the IHP memory for simulation, one port. Copy it for another size: change the name, A and D.   SPDX-License-Identifier: Apache-2.0
`ifdef SIM
module RM_IHPSG13_1P_256x16_c2_bm_bist #(parameter A = 8, D = 16) (
    input wire A_CLK, A_MEN, A_WEN, A_REN, input wire [A-1:0] A_ADDR, input wire [D-1:0] A_DIN, input wire A_DLY, output reg [D-1:0] A_DOUT, input wire [D-1:0] A_BM,
    input wire A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN, A_BIST_REN, input wire [A-1:0] A_BIST_ADDR, input wire [D-1:0] A_BIST_DIN, A_BIST_BM);
  reg [D-1:0] mem [0:(1 << A) - 1];
  wire [D-1:0] w = (mem[A_ADDR] & ~A_BM) | (A_DIN & A_BM);
  always @(posedge A_CLK) if (A_MEN) begin if (A_WEN) mem[A_ADDR] <= w; if (A_REN) A_DOUT <= A_WEN ? w : mem[A_ADDR]; end
endmodule
`endif
