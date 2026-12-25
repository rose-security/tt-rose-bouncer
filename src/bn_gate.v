/*
 * The gate: a filter between an SPI controller and a flash chip (docs/SPEC.md section 9).
 * It decides on the controller's own clock, before the clock pulse that would complete a forbidden command.
 *
 * A hostile controller can send signals that no data sheet allows: spikes on cs_n or sck, or a mosi that changes together with sck.
 * If the gate and the flash read such a signal differently, they no longer talk about the same command. So:
 *  1. mosi goes through one latch, and the gate and the flash both see only what this latch holds.
 *  2. Everything else runs on ck, which is sck a little later: at that time the latch and every decision are finished.
 *  3. A frame starts only after clk has seen cs_n high for a while, so the flash has seen the pause too.
 *  4. A pulse that is too short, and a bit that is not steady before ck, stop the frame until the next pause.
 * formal/gate.v proves for every possible waveform that the flash never holds a complete forbidden command.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
`ifdef FORMAL
  `define BN_TIMED
`elsif BN_GATE_TIMING
  `define BN_TIMED
`elsif BN_BEHAV_ICG
`else
  `define BN_TIMED
`endif

/* N delay cells in a row. q[i] is the output of cell i. */
module bn_taps #(parameter N = 1) (input wire d, output wire [N-1:0] q);
`ifdef FORMAL
  reg [N-1:0] w;                                       // one step of time per cell
  always @($global_clock) w <= {w, d};
  assign q = w;
`else
  wire [N:0] w;
  assign w[0] = d;
  assign q = w[N:1];
  genvar i;
  generate
    for (i = 0; i < N; i = i + 1) begin : g
`ifdef BN_GATE_TIMING
      assign #0.4 w[i+1] = w[i];                       // simulation with time: a shorter pulse does not come through
`elsif BN_BEHAV_ICG
      assign w[i+1] = w[i];
`else
      (* keep *) sg13cmos5l_dlygate4sd3_1 dly (.A(w[i]), .X(w[i+1]));
`endif
    end
  endgenerate
`endif
endmodule
module bn_dly #(parameter N = 1) (input wire d, output wire q);
  wire [N-1:0] w;
  bn_taps #(N) u_t (.d(d), .q(w));
  assign q = w[N-1];
endmodule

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

/* `kp`: set for the rest of the frame when a pulse was not seen. A module of its own, because its data is a clock (see bouncer.sdc). */
module bn_kp (input wire ck, input wire rst_n, input wire seen, input wire soon, output wire kp);
`ifdef BN_TIMED
  wire s;
`ifdef BN_BEHAV_ICG
  assign s = seen;
`else
  (* keep *) sg13cmos5l_buf_1 dly (.A(seen), .X(s));   // the clock as data. Instances named dly are not changed by the layout tools
`endif
  wire d = kp | soon | ~s;
`else
  wire d = kp | soon;                                  // without time the pulse is not there yet at its own edge
`endif
`ifdef BN_BEHAV_ICG
  reg q; always @(posedge ck or negedge rst_n) if (!rst_n) q <= 1'b0; else q <= d;
  assign kp = q;
`elsif BN_GATE_TIMING
  reg q; always @(posedge ck or negedge rst_n) if (!rst_n) q <= 1'b0; else q <= #0.1 d;
  assign kp = q;
`else
  (* keep *) sg13cmos5l_dfrbpq_1 ff (.CLK(ck), .D(d), .RESET_B(rst_n), .Q(kp));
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

`ifdef FORMAL
/* What the chip needs time for: after a change (chg) the result can be anything for L steps. */
module bn_slow #(parameter L = 1) (input wire chg, input wire d, output wire q);
  (* anyseq *) wire any;
  reg [L-1:0] h = 0;
  always @($global_clock) h <= {h, chg};
  wire [L:0] all = {h, chg};
  assign q = |all[L-1:0] ? any : d;
endmodule
`endif

/* Latch, open while gn = 0. */
module bn_latn (input wire gn, input wire d, input wire rst_n, output wire q);
`ifdef FORMAL
  // the proof: a latch that was open for less than two steps, or whose data moved in the last step, can hold anything
  (* anyseq *) wire any;
  reg h = 0, d1 = 0, d2 = 0, gl = 1; reg [1:0] o = 0;
  always @($global_clock) begin
    d1 <= d; d2 <= d1; gl <= gn; o <= gn ? 2'd0 : o[1] ? o : o + 2'd1;
    if (!rst_n) h <= 1'b0; else if (gn & ~gl) h <= q;
  end
  assign q = !rst_n ? 1'b0 : !gn ? d : gl ? h : (o[1] && d1 == d2) ? d1 : any;
`elsif BN_BEHAV_ICG
  reg l;
  /* verilator lint_off LATCH */
  always @* if (!rst_n) l = 1'b0; else if (!gn) l = d;
  /* verilator lint_on LATCH */
  assign q = l;
`else
  (* keep *) sg13cmos5l_dllrq_1 lat (.D(d), .GATE_N(gn), .RESET_B(rst_n), .Q(q));
`endif
endmodule

module bn_gate #(parameter D = 6, parameter H = 3, parameter K = 8, parameter T = 4, parameter J = 5) (
    input  wire         clk,
    input  wire         rst_n,
    // configuration (clk domain, only changed while the gate is closed)
    input  wire         filter_on,      // mode = 1
    input  wire         map_shift,
    input  wire [31:0]  map_din,
    input  wire [31:0]  chk_cmd,
    input  wire [3:0]   chk_en,
    input  wire [15:0]  region,
    input  wire         fine,           // region: 1 = address bits 21:18, 0 = bits 23:20
    // controller side
    input  wire         cs_n, sck, mosi,
    output wire         miso_o,
    // flash side
    output wire         cs_o, sck_o, mosi_o,
    output wire         act,            // a frame passes, or could start now
    input  wire         miso,
    // log (clk domain)
    output wire         log_push,
    output wire [9:0]   log_data
`ifdef FORMAL
    , output wire [13:0] peek           // the proof looks at the counters
`endif
);
  // allow map: 256-bit shift register, 32 bits per write
`ifdef FORMAL
  (* keep *) wire [255:0] allow = ~(256'd1 << map_din[7:0]);   // the proof: all commands but one, which can be any
`else
  reg [255:0] allow;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) allow <= 256'd0;
    else if (map_shift) allow <= {allow[223:0], map_din};
`endif

  // ---------------------------------------------------------- pause between frames
  // hi[2]: cs_n has been high for three edges of clk without a break. It falls with cs_n, and id[8:0] follow, one delay cell after the other.
  wire hrst_n = rst_n & cs_n;
  reg [2:0] hi;
  always @(posedge clk or negedge hrst_n) if (!hrst_n) hi <= 3'd0; else hi <= {hi[1:0], 1'b1};
  // Order at the start of a frame: the counters are released, then sck may pass, then the check "first clock too soon" ends.
  wire [8:0] id;
  bn_taps #(9) u_di (.d(hi[2]), .q(id));
  wire idle = id[1], idle1 = id[3], idle2 = id[5], idle3 = id[8];

  // act: this frame may pass, or could start now. It opens last, when everything is reset (all of id is high).
  // A break of cs_n that was too short closes it, and then cs_n to the flash stays high.
  bn_lat u_act (.g(cs_n), .d(filter_on & (&id[8:1])), .rst_n(rst_n), .q(act));

  // ---------------------------------------------------------- the delayed clock, and one look at mosi
  // ck = sck D delay cells later. ct: one to K cells after that. H: how many cells the data is held after ck falls. T: how long it must be steady.
  // The numbers come from the proof: it holds while (the latch closes) + (a decision is made) takes less than D cells. tools/gate_sta.py checks that in the layout.
  wire [D-1:0] cd;
  wire [K+2:0] ct;
  bn_taps #(D) u_dc (.d(sck), .q(cd));
  wire ck = cd[D-1];
  bn_taps #(K + 3) u_dw (.d(ck), .q(ct));

  // m1 is what the gate and the flash see. The latch closes with sck and opens some cells after ck has fallen:
  // a very short pulse still finds its data at the flash.
  wire shut = sck | (|cd) | (|ct[H-1:0]);
  wire m1;
  wire [T-1:0] mt;
`ifdef FORMAL
  reg [3:0] shut_d = 4'hF; always @($global_clock) shut_d <= {shut_d, shut};
  bn_latn u_m (.gn(shut_d[`GC - 1]), .d(mosi), .rst_n(rst_n), .q(m1));        // the proof: the latch hears about it GC steps later
`else
  bn_latn u_m (.gn(shut), .d(mosi), .rst_n(rst_n), .q(m1));
`endif
  bn_taps #(T) u_dm (.d(m1), .q(mt));
  // ml: the same for the ordinary logic. The layout tool may put buffers there, but not on m1, which feeds cells that it must not touch.
`ifdef BN_BEHAV_ICG
  wire ml = m1;
`else
  wire ml;
  generate if (1) begin : u_ml (* keep *) sg13cmos5l_buf_2 dly (.A(m1), .X(ml)); end endgenerate
`endif

  // low: ck has been low for K cells. Only then the clock switch lets a pulse pass, so what comes through is never a fast row of pulses.
  // high: ck was high for some cells before it fell. The counters hear that a little later than it happens: J is the first cell that is
  // old enough to show only what was before.
  // steady: m1 has not moved during the last T cells.
`ifdef BN_TIMED
  wire nck;
`ifdef BN_BEHAV_ICG
  assign nck = ~ck;
`else
  generate if (1) begin : u_nck (* keep *) sg13cmos5l_inv_1 dly (.A(ck), .Y(nck)); end endgenerate         // the clock as data, see bouncer.sdc
`endif
  wire low_look = nck & ~(|ct[K-1:0]), high_look = &ct[K+2:J];
  wire steady_look = (ml & (&mt)) | ~(ml | (|mt));
`else
  wire low_look = 1'b1, high_look = 1'b1, steady_look = 1'b1;       // a simulation without time knows no short pulses
`endif

  // ---------------------------------------------------------- controller clock domain
  // The counters run on ckf, two delay cells and a clock tree later than ck: by then a pulse that passed the clock switch can be seen on the
  // flash's wire. In the proof: GF steps later.
`ifdef FORMAL
  wire ckf; bn_dly #(`GF) u_lag (.d(ck), .q(ckf));
`elsif BN_GATE_TIMING
  wire ckf; bn_dly #(3) u_lag (.d(ck), .q(ckf));       // in simulations with time: 1.2 ns
`elsif BN_BEHAV_ICG
  wire ckf = ck;
`else
  wire ckl, ckf;                                       // the clock tree of the counters, built by hand
  bn_dly #(2) u_lag (.d(ck), .q(ckl));
  generate if (1) begin : u_ckf (* keep *) sg13cmos5l_buf_8 dly (.A(ckl), .X(ckf)); end endgenerate
`endif
  wire frst_n = rst_n & ~idle1;                        // a new frame starts from reset
  wire krst_n = rst_n & ~idle;
  reg [2:0] n;
  reg [6:0] sr;
  reg       got_cmd, got_adr, ok, kn;
  wire      kp;

  // allow[cmd]: the first 5 bits pick 8 entries, a clock later the next 2 bits pick a pair of them, and the late bit picks one of the two.
  // The same for the commands with a checked address.
  reg  [7:0] row;
  wire [1:0] pair_row = row[{sr[1:0], 1'b0} +: 2];
`ifdef FORMAL
  wire [1:0] pair = {{sr, 1'b1} != map_din[7:0], {sr, 1'b0} != map_din[7:0]};       // the proof: what the two steps give. Task `same` proves it
`else
  wire [1:0] pair = pair_row;
`endif
  wire cmd_look = m1 ? pair[1] : pair[0];
  wire [3:0] same = chk_en & {sr == chk_cmd[31:25], sr == chk_cmd[23:17], sr == chk_cmd[15:9], sr == chk_cmd[7:1]};
  wire [3:0] lsb  = {chk_cmd[24], chk_cmd[16], chk_cmd[8], chk_cmd[0]};
  wire hit1 = |(same & lsb), hit0 = |(same & ~lsb);
  wire hit_look = m1 ? hit1 : hit0;
  // at the 16th bit the address bits 23:17 are in sr
  wire adr_look = region[fine ? sr[4:1] : sr[6:3]];
  wire cmd_ok, hit, adr_ok, low_ok, high_ok, steady;
`ifdef FORMAL
  // the proof: a decision takes GL steps after its bit has changed, and GS steps after a clock pulse has changed the counters.
  // `low_ok` has one step: it closes the clock switch right after a pulse.
  reg m1_was = 0, ckf_was = 0, frst_was = 0, low_was = 0, high_was = 0, steady_was = 0;
  always @($global_clock) begin m1_was <= m1; ckf_was <= ckf; frst_was <= frst_n; low_was <= low_look; high_was <= high_look; steady_was <= steady_look; end
  wire new_bit = m1 != m1_was, new_count = (ckf & ~ckf_was) | (frst_n != frst_was);
  wire cmd_1, hit_1, adr_1;
  bn_slow #(`GL) u_s0 [2:0] (.chg(new_bit), .d({cmd_look, hit_look, adr_look}), .q({cmd_1, hit_1, adr_1}));
  wire cmd_2, hit_2, adr_2;
  bn_slow #(`GS) u_s1 [2:0] (.chg(new_count), .d({cmd_1, hit_1, adr_1}), .q({cmd_2, hit_2, adr_2}));
  // each proof leaves the other one's decisions open: they can be anything at any time
  (* anyseq *) wire [2:0] free;
`ifdef COMMAND
  assign {cmd_ok, hit, adr_ok} = {cmd_2, free[1:0]};
`elsif ADDRESS
  assign {cmd_ok, hit, adr_ok} = {free[2], hit_2, adr_2};
`elsif LOOSE
  assign {cmd_ok, hit, adr_ok} = free;
`else
  assign {cmd_ok, hit, adr_ok} = {cmd_2, hit_2, adr_2};
`endif
  bn_slow #(1)   u_s3 (.chg(low_look != low_was), .d(low_look), .q(low_ok));
  bn_slow #(`GL) u_s4 (.chg(high_look != high_was), .d(high_look), .q(high_ok));
  bn_slow #(`GL) u_s5 (.chg(steady_look != steady_was), .d(steady_look), .q(steady));
`else
  assign {cmd_ok, hit, adr_ok, low_ok, high_ok, steady} = {cmd_look, hit_look, adr_look, low_look, high_look, steady_look};
`endif
  wire last   = (n == 3'd7);
  wire judging = ~(got_cmd & got_adr);
  wire late   = judging & ~steady;

  always @(posedge ckf or negedge frst_n) begin
    if (!frst_n) begin
      n <= 3'd0; sr <= 7'd0; got_cmd <= 1'b0; got_adr <= 1'b0; ok <= 1'b0; row <= 8'd0;
    end else if (!got_cmd) begin
      n <= n + 3'd1; sr <= {sr[5:0], ml};
      if (n == 3'd5) row <= allow[{sr[4:0], 3'd0} +: 8];
      if (last) begin got_cmd <= 1'b1; ok <= cmd_ok; got_adr <= ~hit; end
    end else if (!got_adr) begin
      n <= n + 3'd1; sr <= {sr[5:0], ml};
      if (last) begin got_adr <= 1'b1; ok <= ok & adr_ok; end
    end
  end

  // Every pulse that the gate counts has to be seen on the flash's own clock wire. If it is not there, for whatever reason, or if it was so short
  // that the flash may have missed it, nothing more passes until the next pause.
  // kp: the pulse was not there, or it came too soon after cs_n. kn: it was too short.
  bn_kp u_kp (.ck(ckf), .rst_n(krst_n), .seen(sck_o), .soon(idle3), .kp(kp));
  always @(negedge ckf or negedge krst_n) if (!krst_n) kn <= 1'b0; else if (~high_ok) kn <= 1'b1;
`ifdef FORMAL
  reg k_was = 0; always @($global_clock) k_was <= kp | kn;
  wire kill; bn_slow #(`GL) u_s6 (.chg((kp | kn) != k_was), .d(kp | kn), .q(kill));
`else
  wire kill = kp | kn;
`endif

`ifdef FORMAL
  assign peek = {act, kp | kn, got_cmd, got_adr, n, sr};
`endif
  // may the next clock pulse reach the flash? The late bit comes last: both answers (en_b[0] if it is a 0, en_b[1] if it is a 1) are made
  // before it is there, and it only has to pick one, in a cell of its own.
  wire [1:0] next_b = !got_cmd ? {2{~last}} | pair : {2{ok & (got_adr | ~last | adr_look)}};
`ifdef BN_TIMED
  wire [1:0] held   = {&mt, ~(|mt)};
`else
  wire [1:0] held   = 2'b11;
`endif
  wire [1:0] en_b   = {2{act & ~idle2}} & next_b & ({2{~judging}} | held);
`ifdef FORMAL
  // The proof uses the same decision, written so that every part can take its time. Task `same` proves that both forms are equal.
  wire next_look = !got_cmd ? (~last | cmd_ok) : ok & (got_adr | ~last | adr_ok);
  wire next_ok; bn_slow #(`GS) u_s7 (.chg(new_count), .d(next_look), .q(next_ok));
  wire en = act & ~idle2 & ~kill & low_ok & ~late & next_ok;
`ifdef SAME
  always @* if (!got_cmd && n == 3'd6) a_row6: assert (row == allow[{sr[5:1], 3'd0} +: 8]);
  always @* if (!got_cmd && n == 3'd7) a_row7: assert (row == allow[{sr[6:2], 3'd0} +: 8] && pair_row == pair);
  always @* a_same: assert ((low_look & ~(kp | kn) & (m1 ? en_b[1] : en_b[0])) ==
    (act & ~idle2 & ~(kp | kn) & low_look & ~(judging & ~steady_look) & (!got_cmd ? (~last | cmd_look) : ok & (got_adr | ~last | adr_look))));
`endif
`else
  wire pick;
`ifdef BN_BEHAV_ICG
  assign pick = m1 ? en_b[1] : en_b[0];
`else
  generate if (1) begin : u_pick (* keep *) sg13cmos5l_mux2_1 dly (.A0(en_b[0]), .A1(en_b[1]), .S(m1), .X(pick)); end endgenerate
`endif
  wire en = low_look & ~(kp | kn) & pick;                              // what has to act within a cell or three comes last
`endif
  bn_icg u_icg (.ck(ck), .en(en), .q(sck_o));
  assign cs_o   = ~act | cs_n;
  // not cut off with act: at the end of a frame the flash may still be reading the last bit
`ifdef BN_BEHAV_ICG
  assign mosi_o = m1;
`else
  (* keep *) sg13cmos5l_buf_4 u_mo (.A(m1), .X(mosi_o));       // keeps the load of the output away from the latch and its delay cells
`endif
  assign miso_o = ~act | miso;

  // ---------------------------------------------------------- log: data waits, a toggle crosses to clk
  reg [7:0] lcmd;
  reg       lbad, tg_c, tg_a;
  always @(posedge ckf or negedge rst_n) begin
    if (!rst_n) begin lcmd <= 8'd0; lbad <= 1'b0; tg_c <= 1'b0; tg_a <= 1'b0; end
    else if (act & ~idle2 & ~kill & ~late) begin
      if (!got_cmd & last) begin lcmd <= {sr, ml}; lbad <= ~cmd_ok; tg_c <= ~tg_c; end
      if (got_cmd & !got_adr & last & ok & ~adr_ok) tg_a <= ~tg_a;
    end
  end
  // stuck: the controller goes on, but its frame was stopped for bad timing. Not reported before the gate has opened once.
  // sk hears several signals of the other clock that change together, so there can be a spike of 0.1 ns: only two equal samples in a row count.
  reg [2:0] sc, sa;
  reg [3:0] sk;
  reg       act_s, opened;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin sc <= 3'd0; sa <= 3'd0; sk <= 4'd0; act_s <= 1'b0; opened <= 1'b0; end
    else begin
      sc <= {sc[1:0], tg_c}; sa <= {sa[1:0], tg_a};
      act_s <= act; opened <= filter_on & (opened | act_s);
      sk <= {sk[2:0], opened & ~cs_n & (~act | (kp | kn) & ~(got_cmd & ~ok))};      // a forbidden frame has its own entry
    end
  wire ev_c = sc[2] ^ sc[1], ev_a = sa[2] ^ sa[1], ev_k = sk[1] & sk[2] & ~sk[3];
  assign log_push = ev_c | ev_a | ev_k;
  assign log_data = {ev_c ? {1'b0, lbad} : ev_a ? 2'd2 : 2'd3, lcmd};
endmodule
`default_nettype wire
