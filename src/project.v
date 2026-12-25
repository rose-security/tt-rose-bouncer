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

  wire        we, rp, re, miso_h, map_shift, log_push;
  wire [14:0] addr;
  wire [31:0] wdata, rdata_c, rdata_e, map_din, chk_cmd;
  wire [15:0]  pins;
  wire         e_req, e_we, e_gnt, armed, irq_c, irq_e;
  wire [9:0]   e_addr;
  wire [31:0]  e_wd, e_rd;
  wire [351:0] rules;
  wire [3:0]   pass, refuse;
  wire [5:0]   eo, eown;
  wire [2:0]  hs;
  wire [1:0]  gmode;
  wire [3:0]  chk_en;
  wire [15:0] region;
  wire        fine;
  wire [9:0]  log_data;
  wire [7:0]  uo;

  // ui[4] is the flash clock and an RMII data pin. The layout tools do not repair hold times in a clock net, so its data branch gets its delay here.
  wire rxd1;
  bn_dly #(2) u_rxd1 (.d(ui_in[4]), .q(rxd1));

  // ui_in[5] goes to the flash gate and to the ordinary logic. Each has its own buffer right at the pin: the ordinary logic (Ethernet) may need a delay for its hold
  // time, and the layout tool would put it in front of both. The gate has no time for that.
  wire mosi_g, in5;
`ifdef BN_BEHAV_ICG
  assign mosi_g = ui_in[5];
  assign in5    = ui_in[5];
`else
  generate if (1) begin : u_in5g (* keep *) sg13cmos5l_buf_2 dly (.A(ui_in[5]), .X(mosi_g)); end endgenerate
  generate if (1) begin : u_in5  (* keep *) sg13cmos5l_buf_2 dly (.A(ui_in[5]), .X(in5)); end endgenerate
`endif

  bn_host u_host (.clk(clk), .rst_n(rn), .cs_n(hs[0]), .sck(hs[1]), .mosi(hs[2]), .miso(miso_h),
      .we(we), .rp(rp), .re(re), .addr(addr), .wdata(wdata), .rdata(rdata_c | rdata_e));

  bn_cluster #(.N(4)) u_cl (.clk(clk), .rst_n(rn), .bus_we(we), .bus_rp(rp), .bus_re(re), .bus_addr(addr), .bus_wdata(wdata),
      .bus_rdata(rdata_c), .ui_in({ui_in[7:6], in5, rxd1, ui_in[3:0]}), .uio_in(uio_in), .host_s(hs), .uo(uo), .uio_out(uio_out), .uio_oe(uio_oe), .irq(irq_c),
      .gmode(gmode), .map_shift(map_shift), .map_din(map_din), .chk_cmd(chk_cmd), .chk_en(chk_en), .region(region), .fine(fine),
      .log_push(log_push), .log_data(log_data), .uo_pad(uo_out),
      .pins(pins), .eng_req(e_req), .eng_we(e_we), .eng_addr(e_addr), .eng_wdata(e_wd), .eng_gnt(e_gnt), .eng_rdata(e_rd), .all_rules(rules),
      .armed(armed), .pass(pass), .refuse(refuse));

  // Ethernet, its firewall, and the guard that checks programs
  bn_eth u_eth (.clk(clk), .rst_n(rn), .bus_we(we), .bus_addr(addr), .bus_wdata(wdata), .bus_rdata(rdata_e),
      .pin_s({pins[0], pins[15:11]}), .pin_a({uio_in[0], ui_in[7:6], in5, rxd1, ui_in[3]}), .po(eo), .po_own(eown),
      .m_req(e_req), .m_we(e_we), .m_addr(e_addr), .m_wdata(e_wd), .m_gnt(e_gnt), .m_rdata(e_rd),
      .rules(rules), .refuse(refuse), .armed(armed), .pass(pass), .irq(irq_e));
  reg irq;                                // from a flip-flop: no spikes for a controller that waits for the edge
  always @(posedge clk or negedge rn) if (!rn) irq <= 1'b0; else irq <= irq_c | irq_e;

  wire g_miso, g_cs, g_sck, g_mosi, g_act;
  bn_gate u_gate (.clk(clk), .rst_n(rn), .filter_on(gmode == 2'd1), .map_shift(map_shift), .map_din(map_din),
      .chk_cmd(chk_cmd), .chk_en(chk_en), .region(region), .fine(fine), .act(g_act), .cs_n(ui_in[3]), .sck(ui_in[4]), .mosi(mosi_g), .miso_o(g_miso),
      .cs_o(g_cs), .sck_o(g_sck), .mosi_o(g_mosi), .miso(ui_in[6]), .log_push(log_push), .log_data(log_data));

  wire off = (gmode == 2'd2) & ~g_act;   // the cores own uo[7:4], but not before the running frame has ended
  assign uo_out[0] = miso_h;
  assign uo_out[1] = irq;
  assign uo_out[2] = eown[0] ? eo[0] : uo[2];
  assign uo_out[3] = eown[1] ? eo[1] : uo[3];
  assign uo_out[4] = eown[2] ? eo[2] : off ? uo[4] : g_cs;
  assign uo_out[5] = eown[3] ? eo[3] : off ? uo[5] : g_sck;
  assign uo_out[6] = eown[4] ? eo[4] : off ? uo[6] : g_mosi;
  assign uo_out[7] = eown[5] ? eo[5] : off ? uo[7] : g_miso;
  wire _unused = &{1'b0, ena, uo[1:0], 1'b0};
endmodule
`default_nettype wire
