/*
 * Ethernet: 100 Mbit/s over RMII (external PHY, clk = 50 MHz reference clock) and 10BASE-T (Manchester, clk = 60 MHz),
 * with the memories of stopped cores as frame buffers, and a firewall between two RMII ports. docs/SPEC.md section 11.
 * The transmitter's reader also checks programs (the guard, section 12).
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

/* One RMII receive port: waits for a clean start (carrier, zeros, then 01) and gives a stream of dibits.
 * CRS_DV may toggle at the end of a frame, so a dibit counts if carrier is there now or one clock later. */
module bn_rmii_in (
    input  wire       clk, rst_n, on,
    input  wire [1:0] d,
    input  wire       v,
    output reg        act,
    output reg  [1:0] q
);
  reg [1:0] d1, st;
  reg       v1;
  localparam WAIT = 2'd0, IDLE = 2'd1, RUN = 2'd2;
  wire val   = v1 | v;
  wire first = (st == IDLE) & v1 & (d1 == 2'b01);
  wire go    = first | ((st == RUN) & val);
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin d1 <= 2'd0; v1 <= 1'b0; st <= WAIT; act <= 1'b0; q <= 2'd0; end
    else begin
      d1 <= d; v1 <= v;
      act <= on & go;
      q   <= (on & go) ? d1 : 2'd0;
      if (!on) st <= WAIT;
      else case (st)
        WAIT: if (!val) st <= IDLE;
        IDLE: if (first) st <= RUN; else if (v1 & (d1 != 2'd0)) st <= WAIT;     // a carrier without a preamble
        default: if (!val) st <= IDLE;
      endcase
    end
endmodule

/* One direction of the firewall: passes dibits on, hands every header byte to the rules, and stops the frame on `kill`.
 * A stopped frame has less than 64 bytes: every receiver must throw it away. */
module bn_fw_dir (
    input  wire       clk, rst_n, on,
    input  wire       act,
    input  wire [1:0] q,
    output reg        pend,          // pb, po: a byte waits for the rules
    output reg  [7:0] pb,
    output reg  [5:0] po,
    input  wire       taken,
    input  wire       kill,
    output reg        dead,
    output wire       dying,         // one pulse per stopped frame
    output reg        tx_en,
    output reg  [1:0] txd
);
  reg       data, odd;
  reg [1:0] n;
  reg [5:0] sh, off;
  // Before the frame only 01 is allowed, then 11 as the second half of a nibble. Anything else could make the next
  // receiver find the start of the frame at another place than we do.
  wire bad_pre = act & ~data & ((q == 2'b11) ? ~odd : (q != 2'b01));
  assign dying = act & ~dead & (kill | bad_pre);
  wire ok = on & act & ~dead & ~dying;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      data <= 1'b0; odd <= 1'b0; n <= 2'd0; sh <= 6'd0; off <= 6'd0; pend <= 1'b0; pb <= 8'd0; po <= 6'd0; dead <= 1'b0;
      tx_en <= 1'b0; txd <= 2'd0;
    end else begin
      tx_en <= ok; txd <= ok ? q : 2'd0;
      if (taken) pend <= 1'b0;
      if (!act) begin
        data <= 1'b0; odd <= 1'b0; n <= 2'd0; off <= 6'd0; dead <= 1'b0; pend <= 1'b0;
      end else begin
        if (dying) dead <= 1'b1;
        odd <= ~odd;
        if (!data) begin
          if (q == 2'b11) data <= 1'b1;
        end else begin
          sh <= {q, sh[5:2]}; n <= n + 2'd1;
          if (n == 2'd3) begin
            pb <= {q, sh}; po <= off;
            if (off <= 6'd58) begin off <= off + 6'd1; pend <= 1'b1; end
          end
        end
      end
    end
endmodule

/* Manchester receiver: two samples per clock, a phase loop that follows the edges, bits in pairs after the start of the frame. */
module bn_man_rx (
    input  wire        clk, rst_n, on,
    input  wire        a, b,          // the line at the falling edge, and half a clock later
    input  wire [11:0] rate,          // 4096 = one bit; phase step per clock
    output reg         act, st,
    output reg  [1:0]  q
);
  reg        lb, run, dec, last, half, sfd, two;
  reg [11:0] ph;                      // phase at the last sample; 0 = middle of the bit
  reg [3:0]  ne;                      // edges seen, stops at 15
  reg [1:0]  quiet;
  reg [2:0]  alt;
  reg        b0;
  wire e1 = a ^ lb, e2 = b ^ a;
  wire edg = e1 ^ e2;                 // both: a spike shorter than a clock, ignored
  wire [11:0] back = e2 ? {2'b00, rate[11:2]} : {1'b0, rate[11:1]} + {2'b00, rate[11:2]};   // from the edge to sample b
  wire [11:0] cur = ph + rate;
  wire [11:0] ep  = cur - back;
  wire signed [10:0] err = ep[10:0];               // distance to the nearest place for an edge (0 or half a bit)
  wire near_mid = (ep[11] == ep[10]);
  wire lock = (ne != 4'd15);
  wire signed [10:0] c1 = err >>> 1, c2 = err >>> 2, c3 = err >>> 5;
  wire signed [10:0] corr = ~lock ? c3 : ne[3] ? c2 : c1;        // quick at first, then slow: noise on single edges hardly moves it
  wire over = |cur[11:10];                         // a quarter bit after the middle, or later
  wire [11:0] x = cur - 12'd1024;
  wire smp  = (x < {2'b00, rate[11:2]}) ? b : (x < {1'b0, rate[11:1]} + {2'b00, rate[11:2]}) ? a : lb;
  wire take = run & over & ~dec;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      lb <= 1'b0; run <= 1'b0; dec <= 1'b0; last <= 1'b0; half <= 1'b0; sfd <= 1'b0; two <= 1'b0; ph <= 12'd0; ne <= 4'd0; quiet <= 2'd0;
      alt <= 3'd0; b0 <= 1'b0; act <= 1'b0; st <= 1'b0; q <= 2'd0;
    end else begin
      lb <= b; st <= 1'b0; two <= 1'b0;
      if (!on) begin run <= 1'b0; act <= 1'b0; sfd <= 1'b0; end
      else if (!run) begin
        act <= 1'b0; sfd <= 1'b0; half <= 1'b0; alt <= 3'd0; quiet <= 2'd0; ne <= 4'd0; dec <= 1'b0;
        if (edg) begin run <= 1'b1; ph <= back; end
      end else begin
        dec <= over;
        if (edg) begin
          quiet <= 2'd0;
          if (lock) ne <= ne + 4'd1;
          // The preamble has edges only in the middle of bits. An early edge at another place: we started half a bit off.
          if (lock & ~near_mid) begin ph <= back; dec <= 1'b0; alt <= 3'd0; end
          else ph <= cur - {corr[10], corr};
        end else ph <= cur;
        if (take & ~(edg & lock & ~near_mid)) begin
          if (!edg) quiet <= quiet + 2'd1;
          if (quiet == 2'd2) run <= 1'b0;                        // the line has stopped
          last <= smp;
          if (!sfd) begin
            if (smp != last) begin if (alt != 3'd7) alt <= alt + 3'd1; end
            else begin
              alt <= 3'd0;
              if (smp & (alt == 3'd7)) begin sfd <= 1'b1; act <= 1'b1; st <= 1'b1; q <= 2'b01; two <= 1'b1; end
            end
          end else begin
            half <= ~half; b0 <= smp;
            if (half) begin st <= 1'b1; q <= {smp, b0}; end
          end
        end
        if (two) begin st <= 1'b1; q <= 2'b11; end
      end
    end
endmodule

/* Frame receiver: dibits to 32-bit words in a ring buffer. A frame is a header word and the bytes, first byte on top. */
module bn_eth_rx (
    input  wire        clk, rst_n, on, keep, port,
    input  wire        st, act, dead,
    input  wire [1:0]  q,
    input  wire        cfg,            // base and last were written: start again at base
    input  wire [9:0]  base, last,
    input  wire [9:0]  rd,             // the host has read everything before this word
    output reg  [9:0]  hp,             // the first free word
    output reg         req,
    output wire [9:0]  addr,
    output wire [31:0] data,
    input  wire        gnt,
    output reg         good, drop      // one pulse per frame
);
  localparam IDLE = 3'd0, DATA = 3'd1, PAD = 3'd2, HDR = 3'd3, SKIP = 3'd4;
  reg [2:0]  s;
  reg [1:0]  lq, n, bc;
  reg [5:0]  sh;
  reg [31:0] w, crc;
  reg [10:0] len;
  reg [9:0]  wa;
  reg        ovf, byt, crcok, kil;
  wire [9:0] na  = (s == IDLE) ? hp : wa;
  wire [9:0] nxt = (na == last) ? base : na + 10'd1;
  assign addr = (s == HDR) ? hp : wa;
  assign data = (s == HDR) ? {1'b1, crcok, kil, port, 17'd0, len} : w;
  wire [31:0] cr1 = {1'b0, crc[31:1]} ^ ((crc[0] ^ q[0]) ? 32'hEDB88320 : 32'd0);
  wire [31:0] cr2 = {1'b0, cr1[31:1]} ^ ((cr1[0] ^ q[1]) ? 32'hEDB88320 : 32'd0);
  wire bad = ovf | (~crcok & ~keep);
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      s <= SKIP; lq <= 2'd0; n <= 2'd0; bc <= 2'd0; sh <= 6'd0; w <= 32'd0; crc <= 32'd0; len <= 11'd0; wa <= 10'd0; hp <= 10'd0;
      ovf <= 1'b0; byt <= 1'b0; crcok <= 1'b0; kil <= 1'b0; req <= 1'b0; good <= 1'b0; drop <= 1'b0;
    end else begin
      good <= 1'b0; drop <= 1'b0; byt <= 1'b0;
      if (byt) crcok <= (crc == 32'hDEBB20E3);
      if (dead) kil <= 1'b1;
      if (cfg) begin hp <= base; s <= SKIP; req <= 1'b0; end
      else if (!on) begin s <= SKIP; req <= 1'b0; end
      else case (s)
        SKIP: if (!act) s <= IDLE;                                // never start in the middle of a frame
        IDLE: begin
          n <= 2'd0; bc <= 2'd0; len <= 11'd0; crc <= 32'hFFFFFFFF; crcok <= 1'b0; ovf <= (nxt == rd); wa <= nxt; kil <= 1'b0;
          if (!act) lq <= 2'd0;
          else if (st) begin lq <= q; if ((lq == 2'b01) & (q == 2'b11)) s <= DATA; end
        end
        DATA: begin
          if (req & gnt) begin req <= 1'b0; wa <= nxt; if (nxt == rd) ovf <= 1'b1; end
          if (!act) s <= PAD;
          else if (st) begin
            sh <= {q, sh[5:2]}; n <= n + 2'd1; crc <= cr2;
            if (n == 2'd3) begin
              w <= {w[23:0], q, sh}; bc <= bc + 2'd1; byt <= 1'b1;
              if (&len) ovf <= 1'b1; else len <= len + 11'd1;
              if (req) ovf <= 1'b1;                               // the last word is still waiting
              if (bc == 2'd3) req <= ~ovf;
            end
          end
        end
        PAD: begin                                                // fill the last word with zeros
          if (req) begin if (gnt) begin req <= 1'b0; wa <= nxt; if (nxt == rd) ovf <= 1'b1; end end
          else if (bad | (len == 11'd0)) begin drop <= 1'b1; s <= SKIP; end
          else if (bc != 2'd0) begin w <= {w[23:0], 8'd0}; bc <= bc + 2'd1; if (bc == 2'd3) req <= 1'b1; end
          else begin s <= HDR; req <= 1'b1; end
        end
        default: if (gnt) begin req <= 1'b0; hp <= wa; good <= 1'b1; s <= SKIP; end
      endcase
    end
endmodule

/* Frame sender, and checker of programs: reads words from memory, sends preamble, bytes, checksum and gap. */
module bn_eth_tx (
    input  wire        clk, rst_n, man, nlp,
    input  wire [3:0]  hbit,           // clocks per half bit in 10BASE-T
    input  wire        go, chk,        // chk: do not send, only check a program with its checksum
    input  wire [9:0]  a0,
    input  wire [10:0] nbytes,
    output wire        busy,
    output reg         under,          // the memory was not there in time: the frame was cut off
    output reg         req,
    output reg  [9:0]  addr,
    input  wire        gnt,
    input  wire [31:0] rdata,          // one clock after gnt
    output reg         tx_en,
    output reg  [1:0]  txd,
    output reg         p, m,
    output reg         chk_done,
    output wire        chk_ok
);
  localparam IDLE = 3'd0, PRE = 3'd1, DATA = 3'd2, FCS = 3'd3, GAP = 3'd4, CHK = 3'd5, FETCH = 3'd6;
  reg [2:0]  s;
  reg        gq, hv, ck, en;
  reg [1:0]  d;
  reg [31:0] hold, sh, crc;
  reg [12:0] left;
  reg [5:0]  n;
  reg [3:0]  hc;
  reg [1:0]  qi;
  reg [3:0]  tail;                     // half bits of steady high after a 10BASE-T frame, or of a link pulse
  reg [19:0] idle;
  reg [7:0]  wi;                       // number of the word in the check
  reg        sbad;
  assign busy = (s != IDLE);
  wire hz   = man & (hc == 4'd0);
  wire tick = (s == CHK) | ~man | (hz & (qi == 2'd3));
  wire [31:0] swp = {hold[7:0], hold[15:8], hold[23:16], hold[31:24]};
  wire [31:0] cr1 = {1'b0, crc[31:1]} ^ ((crc[0] ^ sh[0]) ? 32'hEDB88320 : 32'd0);
  wire [31:0] cr2 = {1'b0, cr1[31:1]} ^ ((cr1[0] ^ sh[1]) ? 32'hEDB88320 : 32'd0);

  // The shape of a program (section 12). plen: number of words without the checksum.
  reg  [9:0] left0;
  wire [7:0] plen = left0[9:2];
  wire [3:0] op  = hold[31:28];
  wire       hasj = ((op == 4'd1 | op == 4'd2) & (hold[18] ^ hold[19])) | (op == 4'd8) | (op == 4'd9);
  wire       endw = ((op == 4'd8) & (hold[27:23] == 5'd0)) | ((op == 4'd0) & hold[0]);
  wire [8:0] wi3  = {1'b0, wi} + 9'd3;
  wire       wbad = (op > 4'd11) | (hasj & (hold[16:9] >= plen)) | ((op == 4'd5) & ((wi3 >= {1'b0, plen}) | (hold[25:24] == hold[20:19]))) |
                    ((wi == plen - 8'd1) & ~endw);
  assign chk_ok = ~sbad & (crc == 32'hDEBB20E3);

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      s <= IDLE; gq <= 1'b0; hv <= 1'b0; ck <= 1'b0; en <= 1'b0; d <= 2'd0; hold <= 32'd0; sh <= 32'd0; crc <= 32'd0; left <= 13'd0; n <= 6'd0;
      hc <= 4'd0; qi <= 2'd0; tail <= 4'd0; idle <= 20'd0; wi <= 8'd0; sbad <= 1'b0; left0 <= 10'd0; under <= 1'b0; req <= 1'b0; addr <= 10'd0;
      tx_en <= 1'b0; txd <= 2'd0; p <= 1'b0; m <= 1'b0; chk_done <= 1'b0;
    end else begin
      chk_done <= 1'b0;
      // memory: one word ahead
      gq <= req & gnt;
      if (req & gnt) begin req <= 1'b0; addr <= addr + 10'd1; end
      if (gq) begin hold <= rdata; hv <= 1'b1; end

      // 10BASE-T time base: qi = {second bit, second half}
      hc <= hz ? hbit - 4'd1 : hc - 4'd1;
      if (!man) begin hc <= 4'd0; qi <= 2'd0; end
      else if (hz) qi <= qi + 2'd1;

      case (s)
        IDLE: if (go & (nbytes != 11'd0)) begin
          s <= FETCH; ck <= chk; addr <= a0; req <= 1'b1; hv <= 1'b0; left <= {nbytes, 2'b00}; left0 <= nbytes[9:0] - 10'd4; crc <= 32'hFFFFFFFF; n <= 6'd0;
          under <= 1'b0; wi <= 8'd0; sbad <= 1'b0;
        end
        FETCH: if (hv & ~(man & ~ck & (tail != 4'd0))) begin
          if (ck) begin s <= CHK; sh <= swp; hv <= 1'b0; req <= 1'b1; sbad <= wbad | (plen == 8'd0); wi <= 8'd1; end
          else if (tick) s <= PRE;
        end
        PRE: if (tick) begin
          en <= 1'b1; d <= (n == 6'd31) ? 2'b11 : 2'b01; n <= n + 6'd1;
          if (n == 6'd31) begin n <= 6'd0; s <= DATA; sh <= swp; hv <= 1'b0; req <= (left > 13'd16); end
        end
        DATA, CHK: if (tick) begin
          if (s == DATA) d <= sh[1:0];
          sh <= {2'b00, sh[31:2]}; crc <= cr2; left <= left - 13'd1; n[3:0] <= n[3:0] + 4'd1;
          if (left == 13'd1) begin n <= 6'd0; s <= (s == CHK) ? GAP : FCS; chk_done <= (s == CHK); end
          else if (n[3:0] == 4'd15) begin
            sh <= swp; hv <= 1'b0; req <= (left > 13'd17);
            if (s == CHK) begin wi <= wi + 8'd1; if ((wi < plen) & wbad) sbad <= 1'b1; end
            if (!hv) begin under <= 1'b1; s <= GAP; n <= 6'd0; en <= 1'b0; req <= 1'b0; sbad <= 1'b1; chk_done <= (s == CHK); end
          end
        end
        FCS: if (tick) begin
          d <= ~crc[1:0]; crc <= {2'b00, crc[31:2]}; n <= n + 6'd1;
          if (n == 6'd15) begin n <= 6'd0; s <= GAP; end
        end
        default: if (ck) s <= IDLE;
          else if (tick) begin en <= 1'b0; d <= 2'd0; n <= n + 6'd1; if (n == 6'd48) s <= IDLE; end
      endcase

      // RMII pins
      tx_en <= en & ~man; txd <= (en & ~man) ? d : 2'd0;
      // 10BASE-T pins: first half inverted, second half true; then steady high, then nothing
      if (!man) begin tail <= 4'd0; idle <= 20'd0; p <= 1'b0; m <= 1'b0; end
      else begin
        idle <= en ? 20'd0 : idle + 20'd1;
        if (hz) begin
          if (en) begin p <= d[qi[1]] ~^ qi[0]; m <= d[qi[1]] ^ qi[0]; tail <= 4'd6; end
          else begin p <= (tail != 4'd0); m <= 1'b0; if (tail != 4'd0) tail <= tail - 4'd1; end
        end
        if (nlp & ~en & (&idle)) tail <= 4'd2;
      end
    end
endmodule

module bn_eth (
    input  wire         clk, rst_n,
    // host bus, space 3
    input  wire         bus_we,
    input  wire [14:0]  bus_addr,
    input  wire [31:0]  bus_wdata,
    output reg  [31:0]  bus_rdata,       // 0 if another space is read
    // pins: {uio[0], ui[7:3]}, synchronised and raw
    input  wire [5:0]   pin_s, pin_a,
    output wire [5:0]   po,              // uo[7:2]
    output wire [5:0]   po_own,
    // memories of stopped cores
    output wire         m_req, m_we,
    output wire [9:0]   m_addr,
    output wire [31:0]  m_wdata,
    input  wire         m_gnt,
    input  wire [31:0]  m_rdata,
    // rules of the cores, guard
    input  wire [351:0] rules,
    input  wire [3:0]   refuse,          // the host wanted to start this core and the guard said no
    output reg          armed,
    output wire [3:0]   pass,            // this core may start now
    output wire         irq
);
  // ------------------------------------------------------------ registers
  wire       wr = bus_we & (bus_addr[14:12] == 3'd3);
  wire       rdc = wr & (bus_addr[3:0] == 4'd4);          // clear the counters
  reg [8:0]  ctl;
  reg [9:0]  rbase, rlast, rrd;
  reg [31:0] win;
  reg [15:0] rate;
  reg [3:0]  refused;
  reg [7:0]  c_good, c_drop, c_xy, c_yx;
  reg        cfg_q;
  wire rmii = (ctl[1:0] == 2'd1), man = (ctl[1:0] == 2'd2);
  wire rx_on = ctl[2], fw = ctl[3] & rmii, keep = ctl[4], neg = ctl[5], sel = ctl[6], nlp = ctl[7], inv = ctl[8];
  wire [9:0] hp;
  wire t_busy, t_under, chk_done, chk_ok, r_good, r_drop, die_x, die_y;
  wire tgo = wr & ((bus_addr[3:0] == 4'd3) | (bus_addr[3:0] == 4'd6) & (|bus_wdata[7:0])) & ~t_busy;   // a check of 0 words: only arm, or clear `refused`
  wire tchk = (bus_addr[3:0] == 4'd6);
  reg [3:0] good;                                          // checked, and nobody has written into this memory since
  genvar gi;
  generate for (gi = 0; gi < 4; gi = gi + 1) begin : g_pass
    assign pass[gi] = good[gi] & ~(m_req & m_we & (m_addr[9:8] == gi));     // not while the receiver writes into it
  end endgenerate
  reg [1:0] ccore;
  reg       dirty;                                         // somebody wrote into the memory during the check
  function [7:0] up(input [7:0] c, input e, input clr); up = clr ? {7'd0, e} : (e & ~&c) ? c + 8'd1 : c; endfunction
  wire wmem = bus_we & (bus_addr[14:12] == 3'd0);
  integer i;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      ctl <= 9'd0; rbase <= 10'd0; rlast <= 10'd0; rrd <= 10'd0; win <= 32'd0; rate <= 16'h32AB; refused <= 4'd0; armed <= 1'b0; good <= 4'd0;
      c_good <= 8'd0; c_drop <= 8'd0; c_xy <= 8'd0; c_yx <= 8'd0; cfg_q <= 1'b0; ccore <= 2'd0; dirty <= 1'b0;
    end else begin
      cfg_q <= 1'b0;
      refused <= refused | refuse;
      if (wr) case (bus_addr[3:0])
        4'd0: ctl <= bus_wdata[8:0];
        4'd1: begin rlast <= bus_wdata[25:16]; rbase <= bus_wdata[9:0]; rrd <= bus_wdata[9:0]; cfg_q <= 1'b1; end
        4'd2: rrd <= bus_wdata[9:0];
        4'd5: win <= bus_wdata;
        4'd6: begin if (bus_wdata[31]) armed <= 1'b1; refused <= refuse; if (tgo) ccore <= bus_wdata[9:8]; end
        4'd7: rate <= bus_wdata[15:0];
        default: ;
      endcase
      c_good <= up(c_good, r_good, rdc); c_drop <= up(c_drop, r_drop, rdc); c_xy <= up(c_xy, die_x & fw, rdc); c_yx <= up(c_yx, die_y & fw, rdc);
      // a program counts as checked until somebody writes into its memory
      if (tgo & tchk) dirty <= 1'b0;
      else if ((wmem & (bus_addr[9:8] == ccore)) | (m_req & m_we & (m_addr[9:8] == ccore))) dirty <= 1'b1;
      if (chk_done & chk_ok & ~dirty) good[ccore] <= 1'b1;
      for (i = 0; i < 4; i = i + 1)
        if ((wmem & (bus_addr[9:8] == i[1:0])) | (m_req & m_we & (m_addr[9:8] == i[1:0])) | (tgo & tchk & (bus_wdata[9:8] == i[1:0]))) good[i] <= 1'b0;
    end
  always @* begin
    bus_rdata = 32'd0;
    if (bus_addr[14:12] == 3'd3)
      case (bus_addr[3:0])
        4'd0: bus_rdata = {23'd0, ctl};
        4'd1: bus_rdata = {6'd0, rlast, 6'd0, rbase};
        4'd2: bus_rdata = {6'd0, hp, 6'd0, rrd};
        4'd3: bus_rdata = {30'd0, t_under, t_busy};
        4'd4: bus_rdata = {c_good, c_drop, c_xy, c_yx};
        4'd5: bus_rdata = win;
        4'd6: bus_rdata = {armed, 22'd0, t_busy, refused, good};
        4'd7: bus_rdata = {16'd0, rate};
        default: bus_rdata = 32'd0;
      endcase
  end
  assign irq = rx_on & (hp != rrd);

  // ------------------------------------------------------------ pins in
  reg [5:0] n1, n2, n3;                                    // sampled at the falling edge, then in step with pin_s
  always @(negedge clk) n1 <= pin_a;                       // no reset: it would have only half a clock
  always @(posedge clk or negedge rst_n) if (!rst_n) begin n2 <= 6'd0; n3 <= 6'd0; end else begin n2 <= n1; n3 <= n2; end
  wire [5:0] in = neg ? n3 : pin_s;
  wire       ax, ay;
  wire [1:0] qx, qy;
  bn_rmii_in u_x (.clk(clk), .rst_n(rst_n), .on(rmii), .d(in[1:0]), .v(in[2]), .act(ax), .q(qx));
  bn_rmii_in u_y (.clk(clk), .rst_n(rst_n), .on(rmii & (fw | sel)), .d(in[4:3]), .v(in[5]), .act(ay), .q(qy));

  // ------------------------------------------------------------ firewall
  wire       px, py, dead_x, dead_y, en_y, en_x;
  wire [7:0] bx, by;
  wire [5:0] ox, oy;
  wire [1:0] d_y, d_x;
  reg        turn, mv, md, mv1, md1, kx, ky;
  reg [7:0]  mb, mb1;
  reg [5:0]  mo;
  reg [15:0] mt;
  reg [3:0]  mi;
  bn_fw_dir u_xy (.clk(clk), .rst_n(rst_n), .on(fw), .act(ax & fw), .q(qx), .pend(px), .pb(bx), .po(ox), .taken(~turn), .kill(kx), .dead(dead_x), .dying(die_x), .tx_en(en_y), .txd(d_y));
  bn_fw_dir u_yx (.clk(clk), .rst_n(rst_n), .on(fw), .act(ay & fw), .q(qy), .pend(py), .pb(by), .po(oy), .taken(turn), .kill(ky), .dead(dead_y), .dying(die_y), .tx_en(en_x), .txd(d_x));
  integer g, r, k;
  reg deny_hit, allow_any, allow_hit, h;
  reg [5:0] df;
  reg [15:0] nt;                                           // place of the byte in the window of each rule group
  reg [3:0]  ni;
  always @* begin
    nt = 16'd0; ni = 4'd0; df = 6'd0;
    for (k = 0; k < 4; k = k + 1) begin
      df = mo - win[8*k +: 6];
      nt[4*k +: 4] = df[3:0];
      ni[k] = mv & (mo >= win[8*k +: 6]) & (df[5:4] == 2'd0) & (md ? win[8*k+7] : win[8*k+6]);
    end
  end
  always @* begin
    deny_hit = 1'b0; allow_any = 1'b0; allow_hit = 1'b0; h = 1'b0;
    for (g = 0; g < 4; g = g + 1)
      for (r = 0; r < 4; r = r + 1)
        if (mi[g] && rules[22*(4*g+r)+21] && rules[22*(4*g+r)+16 +: 4] == mt[4*g +: 4]) begin
          h = ((mb1 ^ rules[22*(4*g+r) +: 8]) & rules[22*(4*g+r)+8 +: 8]) == 8'd0;
          if (rules[22*(4*g+r)+20]) deny_hit = deny_hit | h;
          else begin allow_any = 1'b1; allow_hit = allow_hit | h; end
        end
  end
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin turn <= 1'b0; mv <= 1'b0; md <= 1'b0; mv1 <= 1'b0; md1 <= 1'b0; kx <= 1'b0; ky <= 1'b0; mb <= 8'd0; mb1 <= 8'd0; mo <= 6'd0; mt <= 16'd0; mi <= 4'd0; end
    else begin
      turn <= ~turn;                                       // X and Y take turns, a byte lasts four clocks
      mv <= turn ? py : px; md <= turn; mb <= turn ? by : bx; mo <= turn ? oy : ox;
      mv1 <= mv; md1 <= md; mb1 <= mb;
      mt <= nt; mi <= ni;
      kx <= mv1 & ~md1 & (deny_hit | (allow_any & ~allow_hit));
      ky <= mv1 &  md1 & (deny_hit | (allow_any & ~allow_hit));
    end

  // ------------------------------------------------------------ frames
  wire       ma, ms;
  wire [1:0] mq;
  bn_man_rx u_man (.clk(clk), .rst_n(rst_n), .on(man & rx_on), .a(n3[4] ^ inv), .b(pin_s[4] ^ inv), .rate(rate[11:0]), .act(ma), .st(ms), .q(mq));
  wire        r_req, t_req, ten, tp, tm;
  wire [1:0]  td;
  wire [9:0]  r_addr, t_addr;
  bn_eth_rx u_rx (.clk(clk), .rst_n(rst_n), .on(rx_on & (rmii | man)), .keep(keep), .port(sel), .st(man ? ms : 1'b1), .act(man ? ma : sel ? ay : ax),
      .dead(sel ? dead_y : dead_x), .q(man ? mq : sel ? qy : qx), .cfg(cfg_q), .base(rbase), .last(rlast), .rd(rrd), .hp(hp),
      .req(r_req), .addr(r_addr), .data(m_wdata), .gnt(m_gnt), .good(r_good), .drop(r_drop));
  bn_eth_tx u_tx (.clk(clk), .rst_n(rst_n), .man(man), .nlp(nlp), .hbit(rate[15:12]), .go(tgo & (tchk | (rmii & ~fw) | man)), .chk(tchk),
      .a0(tchk ? {bus_wdata[9:8], 8'd0} : bus_wdata[9:0]), .nbytes(tchk ? {1'b0, bus_wdata[7:0], 2'b00} + 11'd4 : bus_wdata[26:16]),
      .busy(t_busy), .under(t_under), .req(t_req), .addr(t_addr), .gnt(m_gnt & ~r_req), .rdata(m_rdata), .tx_en(ten), .txd(td), .p(tp), .m(tm),
      .chk_done(chk_done), .chk_ok(chk_ok));
  assign m_req  = r_req | t_req;
  assign m_we   = r_req;
  assign m_addr = r_req ? r_addr : t_addr;

  // ------------------------------------------------------------ pins out: uo[4:2] port X or 10BASE-T, uo[7:5] port Y
  assign po     = {en_y, d_y, man ? {1'b0, tm, tp} : fw ? {en_x, d_x} : {ten, td}};
  assign po_own = {{3{fw}}, rmii, {2{rmii | man}}};
endmodule
`default_nettype wire
