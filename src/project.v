/*
 * Bouncer: a protocol chip where one program plays every role, and a gate that filters flash commands
 * on the controller's own clock. Top level, see docs/SPEC.md.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
module tt_um_rose_security_bouncer (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  // reset: asserted at once, released on clk
  reg [1:0] rs;
  always @(posedge clk or negedge rst_n) if (!rst_n) rs <= 2'b00; else rs <= {rs[0], 1'b1};
  wire rn = rs[1];

  wire        we, rp, re, miso_h, irq, map_shift, log_push;
  wire [14:0] addr;
  wire [31:0] wdata, rdata, map_din, chk_cmd;
  wire [2:0]  hs;
  wire [1:0]  gmode;
  wire [3:0]  chk_en;
  wire [15:0] region;
  wire [9:0]  log_data;
  wire [7:0]  uo;

  bn_host u_host (.clk(clk), .rst_n(rn), .cs_n(hs[0]), .sck(hs[1]), .mosi(hs[2]), .miso(miso_h),
      .we(we), .rp(rp), .re(re), .addr(addr), .wdata(wdata), .rdata(rdata));

  bn_cluster #(.N(4)) u_cl (.clk(clk), .rst_n(rn), .bus_we(we), .bus_rp(rp), .bus_re(re), .bus_addr(addr), .bus_wdata(wdata),
      .bus_rdata(rdata), .ui_in(ui_in), .uio_in(uio_in), .host_s(hs), .uo(uo), .uio_out(uio_out), .uio_oe(uio_oe), .irq(irq),
      .gmode(gmode), .map_shift(map_shift), .map_din(map_din), .chk_cmd(chk_cmd), .chk_en(chk_en), .region(region),
      .log_push(log_push), .log_data(log_data), .uo_pad(uo_out));

  wire g_miso, g_cs, g_sck, g_mosi;
  bn_gate u_gate (.clk(clk), .rst_n(rn), .filter_on(gmode == 2'd1), .map_shift(map_shift), .map_din(map_din),
      .chk_cmd(chk_cmd), .chk_en(chk_en), .region(region), .cs_n(ui_in[3]), .sck(ui_in[4]), .mosi(ui_in[5]), .miso_o(g_miso),
      .cs_o(g_cs), .sck_o(g_sck), .mosi_o(g_mosi), .miso(ui_in[6]), .log_push(log_push), .log_data(log_data));

  wire off = (gmode == 2'd2);            // the cores own uo[7:4]
  assign uo_out[0] = miso_h;
  assign uo_out[1] = irq;
  assign uo_out[3:2] = uo[3:2];
  assign uo_out[4] = off ? uo[4] : g_cs;
  assign uo_out[5] = off ? uo[5] : g_sck;
  assign uo_out[6] = off ? uo[6] : g_mosi;
  assign uo_out[7] = off ? uo[7] : g_miso;
  wire _unused = &{1'b0, ena, uo[1:0], 1'b0};
endmodule
`default_nettype wire
