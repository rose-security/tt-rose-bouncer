/*
 * Bouncer core: one program, four roles (A, B, listen, middle).
 * Written from docs/SPEC.md; section numbers below refer to it.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module bn_core (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        run,          // level, from the RUN register
    // program memory (synchronous read, output holds while men = 0)
    output wire        men,
    output wire [7:0]  maddr,
    input  wire [31:0] mq,
    // host configuration
    input  wire [1:0]  cfg_role,
    input  wire [3:0]  idle,
    input  wire [19:0] mapx,
    input  wire [19:0] mapy,
    input  wire [15:0] tagen,
    input  wire [87:0] rules,        // 4 x {en, deny, tag[3:0], mask[7:0], value[7:0]}
    input  wire        clr_flags,
    // FIFOs
    input  wire        tx_ne,
    input  wire [9:0]  tx_head,
    output reg         tx_pop,
    input  wire        rx_full,
    input  wire        drop,             // chain: the next core's queue was full, the last report is lost
    output reg         rx_push,
    output wire [13:0] rx_data,
    // synchronised pins
    input  wire [15:0] s2,
    // logical pin drivers
    output reg  [3:0]  xd, xv, yd, yv,
    output wire [3:0]  od,
    // status
    output wire [14:0] status        // {halted, ovf, alert, tmof, eop, lerr, lost, blocked, role, late} padded
);
  // ------------------------------------------------------------ state (section 2)
  reg  [1:0]  role;
  reg  [15:0] T, TC;
  reg  [7:0]  pcnt;
  reg  [15:0] r0, r1;
  reg  [7:0]  O;
  reg  [1:0]  osel;
  reg         rep, ro;
  reg  [1:0]  mod;
  reg  [7:0]  L0, L1;
  reg  [15:0] K0, K1, K2, K3, TMO;
  reg  [7:0]  PRE;
  reg  [31:0] CRC, POLY;
  reg  [15:0] LTAB;
  reg  [7:0]  LCFG;
  reg  [15:0] PINS;
  reg         lpb, lv, stf;
  reg  [2:0]  runl;
  reg  [3:0]  cb;
  reg         trk;
  reg         bo;                    // relay: owner of the last BIT
  reg  [1:0]  ph;                    // relay: phase
  reg         fy;                    // endpoint works on side Y (after a takeover)
  reg  [1:0]  tp;
  reg         lost, lerr, eop, tmof, blocked, alert, ovf, halted;
  reg  [3:0]  moved;                 // this pin changed since the last EDGE or CHOICE was done (section 4, guard)
  reg         late;                  // an instruction marked "never late" started late (section 3)
  reg  [7:0]  dir;                   // 2 bits per logical pin
  reg  [7:0]  blank;
  reg  [3:0]  lxp, lyp;

  assign od = PINS[3:0];
  wire [3:0] str  = PINS[11:8];
  wire [2:0] stuffn = LCFG[2:0];
  wire       stype = LCFG[3], toggle = LCFG[4], crcinv = LCFG[5], ipb = LCFG[6], ilv = LCFG[7];

  assign status = {halted, ovf, alert, tmof, eop, lerr, lost, blocked, role, late, 4'b0};

  // ------------------------------------------------------------ logical pins
  wire [3:0] lx, ly;
  genvar g;
  generate
    for (g = 0; g < 4; g = g + 1) begin : g_lp
      assign lx[g] = mapx[5*g+4] ? s2[mapx[5*g+:4]] : idle[g];
      assign ly[g] = mapy[5*g+4] ? s2[mapy[5*g+:4]] : idle[g];
    end
  endgenerate

  // ------------------------------------------------------------ fetch (section 3)
  // fpc: address of the word at the SRAM output. qv: that word is wanted.
  reg  [7:0]  fpc;
  reg         qv, irv, run_q, fresh;       // fresh: first cycle of the instruction in ir
  reg  [31:0] ir;
  wire        start  = run & ~run_q;       // first cycle after the RUN bit rises
  wire        active = run & run_q;
  wire        ex = irv & active & ~halted;
  wire        done, jump;
  wire [7:0]  jtgt;
  reg         brk;                         // a guarded pin moved unseen: start again (section 4)
  wire        brk_act = brk & ~halted;
  wire        adv = active & ~halted & (~irv | done | brk);
  assign men   = start | adv;
  assign maddr = (start | brk) ? 8'd0 : (irv & jump) ? jtgt : fpc + 8'd1;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      run_q <= 1'b0; fpc <= 8'd0; qv <= 1'b0; irv <= 1'b0; ir <= 32'd0; fresh <= 1'b0;
    end else begin
      run_q <= run; fresh <= adv;
      if (!run) begin
        qv <= 1'b0; irv <= 1'b0; fpc <= 8'd0;
      end else if (start) begin
        qv <= 1'b1; irv <= 1'b0; fpc <= 8'd0;
      end else if (adv) begin
        fpc <= maddr;
        qv  <= 1'b1;
        irv <= qv & ~(irv & jump) & ~brk;
        ir  <= mq;
      end
    end
  end
`ifdef BN_COV
  // Only for the language tests: which instructions were finished, and which of them jumped (by address in the program).
  reg [255:0] cov_t /*verilator public_flat_rd*/, cov_n /*verilator public_flat_rd*/;
  reg [7:0]   ipc;
  always @(posedge clk) begin
    if (adv) ipc <= fpc;
    if (!rst_n) begin cov_t <= 256'd0; cov_n <= 256'd0; end
    else if (ex & done) begin if (jump) cov_t[ipc] <= 1'b1; else cov_n[ipc] <= 1'b1; end
  end
`endif

  // ------------------------------------------------------------ decode
  wire [3:0] op = ir[31:28];
  wire op_sys = ex & (op == 4'd0), op_edge = ex & (op == 4'd1), op_tick = ex & (op == 4'd2),
       op_bit = ex & (op == 4'd3), op_get  = ex & (op == 4'd4), op_cho  = ex & (op == 4'd5),
       op_load = ex & (op == 4'd6), op_push = ex & (op == 4'd7), op_jmp = ex & (op == 4'd8),
       op_jr = ex & (op == 4'd9), op_set = ex & (op == 4'd10), op_drv = ex & (op == 4'd11);

  wire [1:0] f_o = ir[27:26];
  wire [1:0] f_p = ir[25:24];
  wire       f_v = ir[23];
  wire       f_rdy = ir[22], f_tmo = ir[21], f_keep = ir[20];
  wire [1:0] f_lp = ir[19:18];
  wire [1:0] f_q = ir[20:19];
  wire       f_ae = ir[27], f_be = ir[24];
  wire [1:0] f_ap = ir[26:25], f_bp = ir[23:22];
  wire       f_line = ir[21];
  wire [1:0] f_chip = ir[20:19];
  wire       f_diff = ir[18], f_crc = ir[17], f_raw = ir[16];

  wire is_mid = (role == 2'd3);
  wire meA = (role == 2'd0), meB = (role == 2'd1);
  wire any = f_o[1];
  wire me  = (meA & (f_o == 2'd0)) | (meB & (f_o == 2'd1));

  // time
  reg  [15:0] ks;
  always @* case (ir[1:0]) 2'd0: ks = K0; 2'd1: ks = K1; 2'd2: ks = K2; default: ks = K3; endcase
  wire [15:0] ts  = ir[8] ? (ks >> ir[3:2]) : {8'd0, ir[7:0]};
  wire        tgo = (T >= ts);
  wire        tc_ge = (TC >= ts);
  wire        tmo_hit = (T >= TMO);
  wire        strict = ((op_edge & me) | op_tick) & ir[17] | op_bit & ir[15] | op_get & ir[12] | op_drv & ir[20];
  wire        late_now = strict & fresh & tgo & (T != ts);
  wire        late_act = late & ~halted;       // one cycle later: let go of every pin and stop

  // ------------------------------------------------------------ line and CRC helpers
  wire due = (stuffn != 3'd0) & (runl >= stuffn);
  wire crc_out = CRC[31] ^ crcinv;
  wire line_stuff = f_line & ~f_raw & due;
  wire db  = line_stuff ? (stype ? 1'b0 : ~lpb) : (f_crc ? crc_out : O[7]);
  wire lc  = LTAB[{lpb, db, f_chip}];
  wire val = f_line ? (toggle ? lv ^ lc : lc) : db;

  // ------------------------------------------------------------ owner bits for BIT / GET
  wire own_sel_A = f_crc ? mod[0] : (rep & ~ro);
  wire own_sel_B = f_crc ? mod[1] : (rep & ro);

  // the endpoint's own side
  wire [3:0] le = fy ? ly : lx, ve = fy ? yv : xv, de = fy ? yd : xd;
  wire bA = is_mid ? (own_sel_A ? yv[f_ap] : lx[f_ap])
                   : (meA & ~ir[13]) ? ve[f_ap] : le[f_ap];
  wire bB = is_mid ? (own_sel_B ? xv[f_bp] : ly[f_bp])
                   : (meB & ~ir[13]) ? ve[f_bp] : le[f_bp];
  wire g_arb_lost = ir[13] & ((f_ae & meA & (le[f_ap] != ve[f_ap])) | (f_be & meB & (le[f_bp] != ve[f_bp])));
  wire b1 = f_ae ? bA : bB;
  wire [1:0] p1 = f_ae ? f_ap : f_bp;
  wire [1:0] p1n = p1 ^ 2'd1;
  wire se0 = (is_mid ? ~f_ae : fy) ? ~(ly[p1] | ly[p1n]) : ~(lx[p1] | lx[p1n]);

  wire       g_c = toggle ? (b1 ^ lv) : b1;
  reg  [3:0] g_q;
  always @* begin g_q = cb; g_q[f_chip] = g_c; end
  wire [3:0] t0 = LTAB[{lpb, 1'b0, 2'b00} +: 4];
  wire [3:0] t1 = LTAB[{lpb, 1'b1, 2'b00} +: 4];
  wire [3:0] cmask = {f_chip == 2'd3, f_chip[1], |f_chip, 1'b1};
  wire m0 = ~|((t0 ^ g_q) & cmask);
  wire m1 = ~|((t1 ^ g_q) & cmask);
  wire dec = m1;

  // ------------------------------------------------------------ rules (section 5, PUSH)
  reg  [7:0] pb0;
  always @* begin
    case (ir[23:21])
      3'd0: pb0 = r0[7:0];
      3'd1: pb0 = r0[15:8];
      3'd2: pb0 = r1[7:0];
      3'd3: pb0 = r1[15:8];
      3'd4: pb0 = ir[7:0];
      3'd5: pb0 = TC[7:0];
      3'd6: pb0 = TC[15:8];
      default: pb0 = {role, blocked, lost, lerr, eop, tmof, CRC == 32'd0};
    endcase
  end
  function [7:0] rev8(input [7:0] v);
    rev8 = {v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7]};
  endfunction
  wire [7:0] pb = ir[20] ? rev8(pb0) : pb0;
  wire [3:0] f_tag = ir[27:24];
  reg deny_hit, allow_any, allow_hit;
  integer ri;
  always @* begin
    deny_hit = 1'b0; allow_any = 1'b0; allow_hit = 1'b0;
    for (ri = 0; ri < 4; ri = ri + 1) begin
      if (rules[22*ri+21] && rules[22*ri+16 +: 4] == f_tag) begin
        if (rules[22*ri+20]) deny_hit = deny_hit | (((pb ^ rules[22*ri +: 8]) & rules[22*ri+8 +: 8]) == 8'd0);
        else begin
          allow_any = 1'b1;
          allow_hit = allow_hit | (((pb ^ rules[22*ri +: 8]) & rules[22*ri+8 +: 8]) == 8'd0);
        end
      end
    end
  end
  wire viol = deny_hit | (allow_any & ~allow_hit);
  assign rx_data = {viol, blocked, f_tag, pb};

  // ------------------------------------------------------------ waits: EDGE and CHOICE conditions
  wire near_y   = is_mid ? (f_o == 2'd1) : fy;
  wire near_p   = near_y ? ly[f_p] : lx[f_p];
  wire far_p    = near_y ? lx[f_p] : ly[f_p];
  wire near_q   = near_y ? ly[f_q] : lx[f_q];
  wire near_qp  = near_y ? lyp[f_q] : lxp[f_q];
  wire strp     = str[f_p];

  // relay (section 4): the bit is taken from the near side first and passed on afterwards
  wire relay    = is_mid & strp & (bo == (f_o == 2'd1)) & (op_edge | (op_cho & ~f_v));
  wire ry_hi    = relay & op_edge & f_v;
  wire ry_dn    = ry_hi ? (tgo & near_p) : ((ph == 2'd2) & tgo);

  wire e_me_go  = tgo & (~f_rdy | tx_ne);
  wire e_me_dn  = e_me_go & (~(od[f_p] & f_v) | near_p);
  wire e_any_x  = (lx[f_p] == f_v);
  wire e_any_y  = (ly[f_p] == f_v);
  wire settled  = (dir[{f_p, 1'b0} +: 2] == (near_y ? 2'd2 : 2'd1)) & (blank[{f_p, 1'b0} +: 2] == 2'd0);
  wire e_mid_dn = relay ? ry_dn : strp ? (f_v ? (tgo & far_p & near_p) : ~near_p)
                       : (any ? (e_any_x | e_any_y) : ((near_p == f_v) & settled));
  wire edge_dn  = is_mid ? e_mid_dn : me ? e_me_dn : (near_p == f_v);

  wire c_me_0   = ~osel[1];
  wire c_me_dn  = tgo & (c_me_0 ? (~(od[f_p] & f_v) | near_p) : (osel[0] | ~od[f_q] | near_q));
  wire c_o0     = (near_p == f_v);
  wire c_o1     = near_q & ~near_qp;
  wire c_o2     = ~near_q & near_qp;
  wire c_seen   = c_o0 | c_o1 | c_o2;
  wire cho_dn   = me ? c_me_dn : relay ? ry_dn : c_seen;
  wire cho_j1   = (me | relay) ? (osel == 2'd2) : (~c_o0 & c_o1);
  wire cho_j2   = (me | relay) ? (osel == 2'd3) : (~c_o0 & ~c_o1);
  wire ry_0     = relay & ~ry_hi & (ph == 2'd0) & (op_edge ? ~near_p : c_seen);
  wire ry_1     = relay & (ph == 2'd1) & far_p;
  wire ry_2     = relay & (ph == 2'd2) & tgo;
  wire freeze   = ry_0 | (ry_hi & ry_dn);

  wire tmo_act  = f_tmo & tmo_hit & ((op_edge & ~edge_dn) | (op_cho & ~cho_dn));

  // ------------------------------------------------------------ tracking (section 6)
  wire src_y  = is_mid ? (dir[{tp, 1'b0} +: 2] == 2'd2) : fy;
  wire tr_chg = src_y ? (ly[tp] != lyp[tp]) : (lx[tp] != lxp[tp]);
  wire tr_ev  = trk & active & ~halted & tr_chg & ~((meA | meB) & de[tp]);

  wire tick_dn = tgo | tr_ev;

  // ------------------------------------------------------------ load / push
  wire load_stall = me & ~ir[25] & ~tx_ne & ir[24];
  wire load_pop   = op_load & ~ir[25] & tx_ne & (me | is_mid);
  wire [7:0] tx_byte = ir[23] ? rev8(tx_head[7:0]) : tx_head[7:0];

  // ------------------------------------------------------------ jumps
  reg cond;
  always @* begin
    case (ir[27:24])
      4'd0: cond = 1'b1;
      4'd3: cond = (CRC == 32'd0);
      4'd4: cond = lost;
      4'd5: cond = lerr;
      4'd6: cond = eop;
      4'd7: cond = tmof;
      4'd8: cond = tx_ne;
      4'd9: cond = meA;
      4'd10: cond = meB;
      4'd11: cond = tc_ge;
      4'd12: cond = ir[20] ? ly[ir[22:21]] : lx[ir[22:21]];
      4'd13: cond = blocked;
      4'd14: cond = due;
      4'd15: cond = osel[0];
      4'd1: cond = (L0 != 8'd1);          // only with inv = 1: jump in the last round
      default: cond = (L1 != 8'd1);
    endcase
  end
  wire jl0 = op_jmp & (ir[27:24] == 4'd1) & ~ir[23], jl1 = op_jmp & (ir[27:24] == 4'd2) & ~ir[23];
  wire lp_dn = (op_edge & edge_dn) | (op_tick & tick_dn);
  wire use0 = (lp_dn & (f_lp == 2'd1)) | jl0;
  wire use1 = (lp_dn & (f_lp == 2'd2)) | jl1;
  wire loop_j = (use0 & (stf | (L0 != 8'd1))) | (use1 & (stf | (L1 != 8'd1)));
  wire jr_eq = (((ir[27] ? r1[7:0] : r0[7:0]) ^ ir[7:0]) & ir[24:17]) == 8'd0;
  wire jmp_j = op_jmp & ~jl0 & ~jl1 & (cond ^ ir[23]);
  wire jr_j  = op_jr & (jr_eq ^ ir[26]);
  wire cho_j = op_cho & cho_dn & (cho_j1 | cho_j2);

  wire [3:0] grd  = PINS[15:12];
  wire frm_wait = op_sys & ir[1] & (cfg_role != 2'd0) & grd[0] & (lx[0] ^ idle[0]);     // guard: no new frame before the select wire rests (section 4)

  assign jump = tmo_act | loop_j | jmp_j | jr_j | cho_j;
  assign jtgt = tmo_act ? 8'd0 : cho_j ? fpc + (cho_j2 ? 8'd2 : 8'd1) : ir[16:9];
  assign done = tmo_act |
                (op_edge ? edge_dn : op_tick ? tick_dn :
                 (op_bit | op_get | op_drv) ? tgo :
                 op_cho ? cho_dn : op_load ? ~load_stall : ~frm_wait);

  // ------------------------------------------------------------ events
  wire cap = (op_edge & edge_dn) | (op_tick & tick_dn) | (op_cho & cho_dn);
  wire evt = ((op_edge & edge_dn | op_tick & tick_dn) & ~f_keep) | (op_cho & cho_dn) | tmo_act |
             (op_sys & ir[14]) | tr_ev | ry_1 | brk_act;

  // ------------------------------------------------------------ pin drivers
  reg [3:0] nxd, nxv, nyd, nyv;
  reg [7:0] ndir, nblank;
  integer i;
  // up to two pins per owner (diff) or p and q (CHOICE)
  reg [3:0] sd_a, sd_b;                   // pins to set to X->Y / Y->X
  reg [3:0] dfx, dfy;                     // own drive on far side: drive Y (owner A) / X (owner B)
  reg [3:0] dvx, dvy;                     // values
  reg [3:0] epd, epr, epv;                // endpoint: drive, release, value on X
  wire mid_edge = op_edge & is_mid & ~strp;
  wire mid_cho  = op_cho & is_mid & ~relay;
  wire str0 = is_mid & strp & ~relay & ((op_edge & ~f_v & ~near_p) | (op_cho & c_o0 & ~f_v));
  wire osel_q = op_cho & osel[1];
  wire str1 = is_mid & strp & ~relay & op_edge & f_v & tgo;

  always @* begin
    sd_a = 4'd0; sd_b = 4'd0; dfx = 4'd0; dfy = 4'd0; dvx = 4'd0; dvy = 4'd0;
    epd = 4'd0; epr = 4'd0; epv = 4'd0;
    if (!is_mid) begin
      if (op_edge) begin
        if (me) begin if (e_me_go) begin epd[f_p] = 1'b1; epv[f_p] = f_v; end end
        else epr[f_p] = 1'b1;
      end
      if (op_cho) begin
        if (me) begin
          if (tgo) begin
            if (c_me_0) begin epd[f_p] = 1'b1; epv[f_p] = f_v; end
            else begin epd[f_q] = 1'b1; epv[f_q] = ~osel[0]; end
          end
        end else begin epr[f_p] = 1'b1; epr[f_q] = 1'b1; end
      end
      if (op_bit & tgo) begin
        if (f_ae) begin
          if (meA) begin
            epd[f_ap] = 1'b1; epv[f_ap] = val;
            if (f_diff) begin epd[f_ap ^ 2'd1] = 1'b1; epv[f_ap ^ 2'd1] = ~val; end
          end else begin
            epr[f_ap] = 1'b1;
            if (f_diff) epr[f_ap ^ 2'd1] = 1'b1;
          end
        end
        if (f_be) begin
          if (meB) begin
            epd[f_bp] = 1'b1; epv[f_bp] = val; epr[f_bp] = 1'b0;
            if (f_diff) begin epd[f_bp ^ 2'd1] = 1'b1; epv[f_bp ^ 2'd1] = ~val; epr[f_bp ^ 2'd1] = 1'b0; end
          end else begin
            epr[f_bp] = 1'b1; epd[f_bp] = 1'b0;
            if (f_diff) begin epr[f_bp ^ 2'd1] = 1'b1; epd[f_bp ^ 2'd1] = 1'b0; end
          end
        end
      end
      if (op_drv & tgo) begin
        if (me & ~ir[23]) begin epd[f_p] = 1'b1; epv[f_p] = ir[22]; end
        else if (me | ~ir[21]) epr[f_p] = 1'b1;
      end
    end else begin
      if (mid_edge) begin
        if (~any) begin if (near_y) sd_b[f_p] = 1'b1; else sd_a[f_p] = 1'b1; end
        else if (e_any_x) sd_a[f_p] = 1'b1;
        else if (e_any_y) sd_b[f_p] = 1'b1;
      end
      if (mid_cho) begin
        if (near_y) begin sd_b[f_q] = 1'b1; if (~strp) sd_b[f_p] = 1'b1; end
        else        begin sd_a[f_q] = 1'b1; if (~strp) sd_a[f_p] = 1'b1; end
      end
      if (op_drv & tgo & ~ir[21]) begin if (near_y) sd_b[f_p] = 1'b1; else sd_a[f_p] = 1'b1; end
      if (op_bit & tgo) begin
        if (f_ae) begin
          if (own_sel_A) begin
            dfy[f_ap] = 1'b1; dvy[f_ap] = val;
            if (f_diff) begin dfy[f_ap ^ 2'd1] = 1'b1; dvy[f_ap ^ 2'd1] = ~val; end
          end else begin
            sd_a[f_ap] = 1'b1;
            if (f_diff) sd_a[f_ap ^ 2'd1] = 1'b1;
          end
        end
        if (f_be) begin
          sd_a[f_bp] = 1'b0; dfy[f_bp] = 1'b0;
          if (f_diff) begin sd_a[f_bp ^ 2'd1] = 1'b0; dfy[f_bp ^ 2'd1] = 1'b0; end
          if (own_sel_B) begin
            dfx[f_bp] = 1'b1; dvx[f_bp] = val;
            if (f_diff) begin dfx[f_bp ^ 2'd1] = 1'b1; dvx[f_bp ^ 2'd1] = ~val; end
          end else begin
            sd_b[f_bp] = 1'b1;
            if (f_diff) sd_b[f_bp ^ 2'd1] = 1'b1;
          end
        end
      end
    end
  end

  wire rel_all = tmo_act | late_act | brk_act | (op_sys & (ir[10] | ir[15]));
  wire lost_now = op_get & tgo & g_arb_lost & ~is_mid;
  wire viol_now = op_push & viol;
  wire rel_x = lost_now | (viol_now & (meA | meB));
  // guarded pins (section 4). Pin 0 is the select wire, the others are clocks. Everybody but the controller (A) demands: nobody moves them while the
  // program looks elsewhere, and a frame starts with the clocks at rest. If not: the middle lets go of the wires at once, and the program starts again.
  wire       watch = ~meA & active & ~halted;                                       // (grd and frm_wait: above, at `jumps`)
  wire [3:0] xchg  = lx ^ lxp;
  wire [3:0] xoff  = lx ^ idle;           // not at the resting level
  wire       sel_was = lxp[0] ^ idle[0];
  wire [3:0] look  = (((op_edge | op_cho) & (f_o != 2'd1)) ? 4'd1 << f_p : 4'd0) | ((op_cho & (f_o != 2'd1) & ~c_o0) ? 4'd1 << f_q : 4'd0) |
                     {4{op_sys & ir[1] & grd[0]}};
  wire [3:0] care  = {{3{~grd[0] | xoff[0] | sel_was}}, 1'b1};                       // while the select wire rests, the clocks may do what they want
  wire grd_hit = watch & ((|(grd & xchg & ~look & care)) | (grd[0] & xoff[0] & ~sel_was & (|(grd[3:1] & xoff[3:1]))) |
                          ((|grd) & is_mid & op_get & tgo & f_ae & (dir[{f_ap, 1'b0} +: 2] == 2'd1) & (moved[f_ap] | xchg[f_ap])));   // a bit that moved since the clock edge
  wire nblocked = blocked | (viol_now & is_mid) | (grd_hit & is_mid) | (frm_wait & (cfg_role == 2'd3));   // also in the cycle where frame clears it
  wire take_now = viol_now & is_mid & PINS[4];
  wire hold_off = (cfg_role == 2'd3) & nblocked & ~fy & ~take_now;

  always @* begin
    nxd = xd; nxv = xv; nyd = yd; nyv = yv; ndir = dir; nblank = blank;
    for (i = 0; i < 4; i = i + 1) begin
      if (sd_a[i] && dir[2*i+:2] != 2'd1) begin
        ndir[2*i+:2] = 2'd1; nblank[2*i+:2] = xd[i] ? 2'd3 : 2'd0;
        nxd[i] = 1'b0; nxv[i] = idle[i];
      end else if (sd_b[i] && dir[2*i+:2] != 2'd2) begin
        ndir[2*i+:2] = 2'd2; nblank[2*i+:2] = yd[i] ? 2'd3 : 2'd0;
        nyd[i] = 1'b0; nyv[i] = idle[i];
      end else if (dfy[i] | dfx[i]) begin
        ndir[2*i+:2] = 2'd0; nblank[2*i+:2] = 2'd0;
        if (dfy[i]) begin nyd[i] = 1'b1; nyv[i] = dvy[i]; nxd[i] = 1'b0; nxv[i] = idle[i]; end
        else        begin nxd[i] = 1'b1; nxv[i] = dvx[i]; nyd[i] = 1'b0; nyv[i] = idle[i]; end
      end else if (is_mid && str0 && f_p == i[1:0]) begin
        ndir[2*i+:2] = 2'd0; nblank[2*i+:2] = 2'd0;
        nxd[i] = 1'b1; nxv[i] = 1'b0; nyd[i] = 1'b1; nyv[i] = 1'b0;
      end else if (is_mid && str1 && f_p == i[1:0]) begin
        ndir[2*i+:2] = 2'd0; nblank[2*i+:2] = 2'd0;
        if (near_y | far_p) begin nxd[i] = 1'b0; nxv[i] = idle[i]; end
        if (~near_y | far_p) begin nyd[i] = 1'b0; nyv[i] = idle[i]; end
      end else if (relay && f_p == i[1:0] && ((ry_hi & tgo) | ry_0 | (ry_2 & ~osel_q))) begin
        ndir[2*i+:2] = 2'd0; nblank[2*i+:2] = 2'd0;
        // near side
        if (ry_hi | (ry_0 & (op_edge | c_o0))) begin
          if (near_y) begin nyd[i] = ~ry_hi; nyv[i] = ry_hi & idle[i]; end
          else        begin nxd[i] = ~ry_hi; nxv[i] = ry_hi & idle[i]; end
        end
        // far side
        if (ry_0 | ry_2) begin
          if (near_y) begin nxd[i] = ry_2; nxv[i] = ry_0 & idle[i]; end
          else        begin nyd[i] = ry_2; nyv[i] = ry_0 & idle[i]; end
        end
      end else if (ry_2 && osel_q && f_q == i[1:0]) begin
        if (near_y) begin nxd[i] = 1'b1; nxv[i] = ~osel[0]; end
        else        begin nyd[i] = 1'b1; nyv[i] = ~osel[0]; end
      end else if (freeze && dir[2*i+:2] == (near_y ? 2'd2 : 2'd1)) begin
        ndir[2*i+:2] = 2'd0; nblank[2*i+:2] = 2'd0;
      end else if (dir[2*i+:2] != 2'd0) begin
        if (blank[2*i+:2] != 2'd0) begin
          nblank[2*i+:2] = blank[2*i+:2] - 2'd1;
          if (dir[2*i]) begin nyd[i] = 1'b0; nyv[i] = idle[i]; end
          else          begin nxd[i] = 1'b0; nxv[i] = idle[i]; end
        end else if (dir[2*i]) begin nyd[i] = 1'b1; nyv[i] = lx[i]; end
        else                    begin nxd[i] = 1'b1; nxv[i] = ly[i]; end
      end
      if (fy) begin
        if (epd[i]) begin nyd[i] = 1'b1; nyv[i] = epv[i]; end
        else if (epr[i]) begin nyd[i] = 1'b0; nyv[i] = idle[i]; end
      end else begin
        if (epd[i]) begin nxd[i] = 1'b1; nxv[i] = epv[i]; end
        else if (epr[i]) begin nxd[i] = 1'b0; nxv[i] = idle[i]; end
      end
      if (take_now) begin nyd[i] = yd[i]; nyv[i] = yv[i]; end
      if (rel_all | (rel_x & ~fy) | hold_off | take_now) begin nxd[i] = 1'b0; nxv[i] = idle[i]; end
      if (rel_all | (rel_x & fy) | hold_off)             begin nyd[i] = 1'b0; nyv[i] = idle[i]; end
      if (rel_all | take_now) begin ndir[2*i+:2] = 2'd0; nblank[2*i+:2] = 2'd0; end
    end
  end

  // ------------------------------------------------------------ GET commit
  wire g_fire = op_get & tgo & (f_ae | f_be);
  wire g_linel = g_fire & f_line & ir[15];
  wire g_isst = g_linel & ~f_raw & due;
  wire g_commit = (g_fire & ~f_line) | (g_linel & ~g_isst);
  wire g_bit = f_line ? dec : b1;
  wire crc_in = ir[30] ? g_bit ^ (f_crc & crcinv) : r0[0];   // GET, or SYS [16]
  wire crc_fb = CRC[31] ^ crc_in;

  always @* begin
    tx_pop  = load_pop;
    rx_push = op_push & ~ir[19] & tagen[f_tag] & ~rx_full;
  end

  // ------------------------------------------------------------ registers
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      role <= 2'd0; T <= 16'd0; TC <= 16'd0; pcnt <= 8'd0; r0 <= 16'd0; r1 <= 16'd0; O <= 8'd0; osel <= 2'd0;
      rep <= 1'b0; ro <= 1'b0; mod <= 2'd0; L0 <= 8'd0; L1 <= 8'd0;
      K0 <= 16'd0; K1 <= 16'd0; K2 <= 16'd0; K3 <= 16'd0; TMO <= 16'hFFFF; PRE <= 8'd0;
      CRC <= 32'd0; POLY <= 32'd0; LTAB <= 16'd0; LCFG <= 8'd0; PINS <= 16'd0;
      lpb <= 1'b0; lv <= 1'b0; stf <= 1'b0; runl <= 3'd0; cb <= 4'd0; trk <= 1'b0; tp <= 2'd0; fy <= 1'b0; bo <= 1'b0; ph <= 2'd0;
      lost <= 1'b0; lerr <= 1'b0; eop <= 1'b0; tmof <= 1'b0; blocked <= 1'b0; alert <= 1'b0; ovf <= 1'b0; halted <= 1'b0; late <= 1'b0; brk <= 1'b0; moved <= 4'd0;
      dir <= 8'd0; blank <= 8'd0; lxp <= 4'd0; lyp <= 4'd0;
      xd <= 4'd0; xv <= 4'd0; yd <= 4'd0; yv <= 4'd0;
    end else if (!run) begin              // stopped: pins released, the rest is held
      xd <= 4'd0; xv <= idle; yd <= 4'd0; yv <= idle; lxp <= lx; lyp <= ly;
      if (clr_flags) begin alert <= 1'b0; ovf <= 1'b0; end
    end else if (start) begin
      role <= cfg_role; T <= 16'd0; TC <= 16'd0; pcnt <= 8'd0; r0 <= 16'd0; r1 <= 16'd0; O <= 8'd0; osel <= 2'd0;
      rep <= 1'b0; ro <= 1'b0; mod <= 2'd0; L0 <= 8'd0; L1 <= 8'd0;
      K0 <= 16'd0; K1 <= 16'd0; K2 <= 16'd0; K3 <= 16'd0; TMO <= 16'hFFFF; PRE <= 8'd0;
      CRC <= 32'd0; POLY <= 32'd0; LTAB <= 16'd0; LCFG <= 8'd0; PINS <= 16'd0;
      lpb <= 1'b0; lv <= 1'b0; stf <= 1'b0; runl <= 3'd0; cb <= 4'd0; trk <= 1'b0; tp <= 2'd0; fy <= 1'b0; bo <= 1'b0; ph <= 2'd0;
      lost <= 1'b0; lerr <= 1'b0; eop <= 1'b0; tmof <= 1'b0; blocked <= 1'b0; halted <= 1'b0; late <= 1'b0; brk <= 1'b0; moved <= 4'd0;
      alert <= 1'b0; ovf <= 1'b0;
      dir <= 8'd0; blank <= 8'd0; lxp <= lx; lyp <= ly;
      xd <= 4'd0; xv <= idle; yd <= 4'd0; yv <= idle;
    end else begin
      lxp <= lx; lyp <= ly;
      if (clr_flags) begin alert <= 1'b0; ovf <= 1'b0; end   // a flag set below in the same cycle wins
      xd <= nxd; xv <= nxv; yd <= nyd; yv <= nyv; dir <= ndir; blank <= nblank;

      // timer
      if (evt) begin
        if (PRE == 8'd0) begin T <= 16'd1; pcnt <= 8'd0; end
        else begin T <= 16'd0; pcnt <= 8'd1; end
      end else if (pcnt == PRE) begin
        pcnt <= 8'd0;
        if (T != 16'hFFFF) T <= T + 16'd1;
      end else pcnt <= pcnt + 8'd1;
      if (evt | cap) TC <= T;

      // loops
      if (use0 & ~stf) L0 <= L0 - 8'd1;
      if (use1 & ~stf) L1 <= L1 - 8'd1;
      if (use0 | use1) stf <= 1'b0;

      // GET
      if (g_fire & f_diff & se0) eop <= 1'b1;
      if (g_fire & ~f_line) begin
        if (f_ae) r0 <= {r0[14:0], bA};
        if (f_be) r1 <= {r1[14:0], bB};
        stf <= 1'b0;
      end
      if (g_fire & f_line) begin
        lv <= b1; cb <= g_q;
      end
      if (g_linel) begin
        lpb <= dec;
        if (~(m0 | m1)) lerr <= 1'b1;
        if (g_isst) begin
          stf <= 1'b1; runl <= stype ? 3'd0 : 3'd1;
          if (dec != (stype ? 1'b0 : ~lpb)) lerr <= 1'b1;
        end else begin
          stf <= 1'b0;
          if (f_raw) runl <= 3'd0;
          else if (stype ? dec : ((runl != 3'd0) & (dec == lpb))) runl <= (runl == 3'd7) ? 3'd7 : runl + 3'd1;
          else runl <= stype ? 3'd0 : 3'd1;
          if (f_ae) r0 <= {r0[14:0], dec}; else r1 <= {r1[14:0], dec};
        end
      end
      if (g_commit) begin
        if (~f_crc) O <= {O[6:0], 1'b1};
        if (ir[14]) CRC <= {CRC[30:0], 1'b0} ^ (crc_fb ? POLY : 32'd0);
      end
      if (lost_now) begin lost <= 1'b1; role <= 2'd2; end

      // LOAD
      if (op_load) begin
        if (me) begin
          if (ir[25] | ~tx_ne) begin
            if (~load_stall) begin O <= ir[7:0]; osel <= ir[9:8]; end
          end else begin O <= tx_byte; osel <= tx_head[9:8]; end
        end else if (is_mid) begin
          rep <= 1'b0;
          if (load_pop & (tx_head[9:8] == 2'd1)) begin
            rep <= 1'b1; ro <= f_o[0] & ~f_o[1]; O <= tx_byte; mod[f_o[0] & ~f_o[1]] <= 1'b1;
          end
        end
      end

      // PUSH
      if (viol_now) begin
        if (meA | meB) role <= 2'd2;
        else alert <= 1'b1;
        if (is_mid) blocked <= 1'b1;
        if (take_now) begin role <= 2'd0; fy <= 1'b1; end
      end
      if (op_push & ~ir[19] & tagen[f_tag] & rx_full | drop) ovf <= 1'b1;

      // SET
      if (op_set) begin
        case (ir[27:24])
          4'd0: K0 <= ir[15:0];
          4'd1: K1 <= ir[15:0];
          4'd2: K2 <= ir[15:0];
          4'd3: K3 <= ir[15:0];
          4'd4: TMO <= ir[15:0];
          4'd5: PRE <= ir[7:0];
          4'd6: L0 <= ir[7:0];
          4'd7: L1 <= ir[7:0];
          4'd8: CRC[31:16] <= ir[15:0];
          4'd9: CRC[15:0] <= ir[15:0];
          4'd10: POLY[31:16] <= ir[15:0];
          4'd11: POLY[15:0] <= ir[15:0];
          4'd12: LTAB <= ir[15:0];
          4'd13: LCFG <= ir[7:0];
          4'd14: PINS <= {ir[15:8], 3'd0, ir[4:0]};
          default: ;
        endcase
      end

      // SYS
      if (op_sys) begin
        if (ir[1]) begin
          role <= cfg_role; fy <= 1'b0; bo <= 1'b0; blocked <= frm_wait & (cfg_role == 2'd3); lost <= 1'b0; lerr <= 1'b0; eop <= 1'b0; tmof <= 1'b0;
          stf <= 1'b0; rep <= 1'b0; mod <= 2'd0;
        end
        if (ir[0]) halted <= 1'b1;
        if (ir[2]) alert <= 1'b1;
        if (ir[3]) r0 <= 16'd0;
        if (ir[4]) r1 <= 16'd0;
        if (ir[5]) begin lpb <= ipb; lv <= ilv; runl <= 3'd0; stf <= 1'b0; cb <= 4'd0; end
        if (ir[6]) begin trk <= 1'b1; tp <= ir[9:8]; end
        if (ir[7]) trk <= 1'b0;
        if (ir[11]) L1 <= ir[13] ? {4'd0, r0[3:0]} : r0[7:0];
        if (ir[12]) L1 <= ir[13] ? {4'd0, r1[3:0]} : r1[7:0];
        if (ir[17]) L1 <= ir[13] ? {4'd0, O[3:0]} : O;
        if (ir[18]) K0 <= TC;
        if (ir[16]) CRC <= {CRC[30:0], 1'b0} ^ (crc_fb ? POLY : 32'd0);
        if (ir[15]) begin role <= 2'd2; fy <= 1'b0; end
      end
      if (tmo_act | brk_act) tmof <= 1'b1;
      brk <= grd_hit;
      if (grd_hit & is_mid) begin blocked <= 1'b1; alert <= 1'b1; end
      moved <= xchg | (((op_edge & edge_dn) | (op_cho & cho_dn)) ? 4'd0 : moved);
      if (late_now) late <= 1'b1;
      if (late_act) begin halted <= 1'b1; alert <= 1'b1; end

      // relay
      if (op_bit & tgo & is_mid) bo <= ~f_ae;
      if (tmo_act | ry_2 | brk_act) ph <= 2'd0;
      else if (ry_0) begin ph <= 2'd1; if (op_cho) osel <= c_o0 ? 2'd0 : c_o1 ? 2'd2 : 2'd3; end
      else if (ry_1) ph <= 2'd2;
    end
  end
endmodule
`default_nettype wire
