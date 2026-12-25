/*
 * The gate: a filter between an SPI controller and a flash chip (docs/SPEC.md section 9).
 * It decides on the controller's own clock. In the signal paths there is no flip-flop:
 * sck passes one clock-gate cell, the other three wires only pass multiplexers.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

/* Clock gate: q = ck while en was 1 at the end of the low phase. */
module bn_icg (input wire ck, input wire en, output wire q);
`ifdef BN_BEHAV_ICG
  reg l;
  /* verilator lint_off LATCH */
  always @* if (!ck) l = en;
  /* verilator lint_on LATCH */
  assign q = ck & l;
`else
  (* keep *) sg13cmos5l_lgcp_1 icg (.CLK(ck), .GATE(en), .GCLK(q));
`endif
endmodule

/* Latch, open while g = 1. */
module bn_lat (input wire g, input wire d, input wire rst_n, output wire q);
`ifdef BN_BEHAV_ICG
  reg l;
  /* verilator lint_off LATCH */
  always @* if (!rst_n) l = 1'b0; else if (g) l = d;
  /* verilator lint_on LATCH */
  assign q = l;
`else
  (* keep *) sg13cmos5l_dlhrq_1 lat (.D(d), .GATE(g), .RESET_B(rst_n), .Q(q));
`endif
endmodule

module bn_gate (
    input  wire         clk,
    input  wire         rst_n,
    // configuration (clk domain, only changed while the gate is closed)
    input  wire         filter_on,      // mode = 1
    input  wire         map_shift,
    input  wire [31:0]  map_din,
    input  wire [31:0]  chk_cmd,
    input  wire [3:0]   chk_en,
    input  wire [15:0]  region,
    // controller side
    input  wire         cs_n, sck, mosi,
    output wire         miso_o,
    // flash side
    output wire         cs_o, sck_o, mosi_o,
    input  wire         miso,
    // log (clk domain)
    output wire         log_push,
    output wire [9:0]   log_data
);
  // allow map: 256-bit shift register, 32 bits per write
  reg [255:0] allow;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) allow <= 256'd0;
    else if (map_shift) allow <= {allow[223:0], map_din};

  // The filter only switches on or off between frames.
  wire act;
  bn_lat u_act (.g(cs_n), .d(filter_on), .rst_n(rst_n), .q(act));

  // ---------------------------------------------------------- controller clock domain
  wire frst_n = rst_n & ~cs_n;          // a new frame starts from reset
  reg [2:0] n;
  reg [6:0] sr;
  reg       got_cmd, got_adr, ok;
  wire [7:0] cmd = {sr, mosi};

  // allow[cmd]: the 7 early bits pick a pair, the late bit picks one of the two
  wire [1:0] pair = allow[{sr, 1'b0} +: 2];
  wire cmd_ok = mosi ? pair[1] : pair[0];
  wire hit = (chk_en[0] & (cmd == chk_cmd[7:0]))   | (chk_en[1] & (cmd == chk_cmd[15:8])) |
             (chk_en[2] & (cmd == chk_cmd[23:16])) | (chk_en[3] & (cmd == chk_cmd[31:24]));
  // at the 16th bit the top four address bits are in sr[6:3]
  wire adr_ok = region[sr[6:3]];
  wire last   = (n == 3'd7);

  always @(posedge sck or negedge frst_n) begin
    if (!frst_n) begin
      n <= 3'd0; sr <= 7'd0; got_cmd <= 1'b0; got_adr <= 1'b0; ok <= 1'b0;
    end else if (!got_cmd) begin
      n <= n + 3'd1; sr <= {sr[5:0], mosi};
      if (last) begin got_cmd <= 1'b1; ok <= cmd_ok; got_adr <= ~hit; end
    end else if (!got_adr) begin
      n <= n + 3'd1; sr <= {sr[5:0], mosi};
      if (last) begin got_adr <= 1'b1; ok <= ok & adr_ok; end
    end
  end

  // may the next clock pulse reach the flash?
  wire next_ok = !got_cmd ? (~last | cmd_ok) : ok & (got_adr | ~last | adr_ok);
  wire en = act & frst_n & next_ok;
  bn_icg u_icg (.ck(sck), .en(en), .q(sck_o));
  assign cs_o   = ~act | cs_n;
  assign mosi_o = act & mosi;
  assign miso_o = ~act | miso;

  // ---------------------------------------------------------- log: data waits, a toggle crosses to clk
  reg [7:0] lcmd;
  reg       lbad, tg_c, tg_a;
  always @(posedge sck or negedge rst_n) begin
    if (!rst_n) begin lcmd <= 8'd0; lbad <= 1'b0; tg_c <= 1'b0; tg_a <= 1'b0; end
    else if (act & ~cs_n) begin
      if (!got_cmd & last) begin lcmd <= cmd; lbad <= ~cmd_ok; tg_c <= ~tg_c; end
      if (got_cmd & !got_adr & last & ok & ~adr_ok) tg_a <= ~tg_a;
    end
  end
  reg [2:0] sc, sa;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin sc <= 3'd0; sa <= 3'd0; end
    else begin sc <= {sc[1:0], tg_c}; sa <= {sa[1:0], tg_a}; end
  wire ev_c = sc[2] ^ sc[1], ev_a = sa[2] ^ sa[1];
  assign log_push = ev_c | ev_a;
  assign log_data = {ev_c ? {1'b0, lbad} : 2'd2, lcmd};
endmodule
`default_nettype wire
