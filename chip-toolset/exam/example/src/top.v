// The example of the exam: a fixed serial line (8N1). It cannot be programmed, so it gets points for one language only.
// Host: ui0 = data, ui1 = clock, ui2 = "use the 18 bits", ui3 = "I have the byte". uo = received byte, uio6 = send buffer full, uio7 = byte received. Wire: uio0.
// SPDX-License-Identifier: Apache-2.0
`default_nettype none
module tt_um_example (input wire [7:0] ui_in, output wire [7:0] uo_out, input wire [7:0] uio_in, output wire [7:0] uio_out, output wire [7:0] uio_oe, input wire ena, input wire clk, input wire rst_n);
  reg [2:0] ck, us, tk; reg [1:0] di, rx; reg [17:0] sh; reg [15:0] div, tn, rn; reg talk;
  reg [9:0] ts; reg [3:0] tb, rb; reg [7:0] buf_, rs, rd; reg full, have;
  always @(posedge clk) begin ck <= {ck[1:0], ui_in[1]}; us <= {us[1:0], ui_in[2]}; tk <= {tk[1:0], ui_in[3]}; di <= {di[0], ui_in[0]}; rx <= {rx[0], uio_in[0]}; end
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin sh <= 0; div <= 16'hFFFF; talk <= 0; ts <= 10'h3FF; tb <= 0; tn <= 0; full <= 0; have <= 0; rb <= 0; rn <= 0; buf_ <= 0; rs <= 0; rd <= 0; end
    else begin
      if (ck[2:1] == 2'b01) sh <= {sh[16:0], di[1]};
      if (us[2:1] == 2'b01) begin if (sh[17]) begin div <= sh[15:0]; talk <= sh[16]; end else begin buf_ <= sh[7:0]; full <= 1; end end
      if (tb == 0) begin if (full && talk) begin ts <= {1'b1, buf_, 1'b0}; tb <= 10; tn <= div; full <= 0; end end                     // send
      else if (tn == 0) begin ts <= {1'b1, ts[9:1]}; tb <= tb - 1; tn <= div; end else tn <= tn - 1;
      if (tk[2:1] == 2'b01) have <= 0;
      if (rb == 0) begin if (!talk && !rx[1]) begin rb <= 10; rn <= {1'b0, div[15:1]}; end end                                       // hear: the middle of every bit
      else if (rn == 0) begin rn <= div; rb <= rb - 1; if (rb > 1) rs <= {rx[1], rs[7:1]}; if (rb == 2) begin rd <= {rx[1], rs[7:1]}; have <= 1; end end else rn <= rn - 1;
    end
  assign uo_out = rd; assign uio_out = {have, full, 5'd0, ts[0] | (tb == 0)}; assign uio_oe = {2'b11, 5'd0, talk};
  wire unused = &{ena, ui_in[7:4], uio_in[7:1]};
endmodule
