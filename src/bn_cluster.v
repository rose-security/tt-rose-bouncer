/*
 * All cores with their memories, FIFOs, host registers, input synchronisers and pad merging
 * (docs/SPEC.md sections 1 to 7). The reference model covers exactly this module.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
module bn_cluster #(parameter N = 2) (
    input  wire        clk, rst_n,
    input  wire        bus_we, bus_rp, bus_re,
    input  wire [14:0] bus_addr,
    input  wire [31:0] bus_wdata,
    output reg  [31:0] bus_rdata,
    input  wire [7:0]  ui_in, uio_in,
    output wire [2:0]  host_s,            // synchronised ui[2:0]
    output wire [7:0]  uo, uio_out, uio_oe, // uo[1:0] are always 0 here
    output wire        irq,
    // gate configuration
    output reg  [1:0]  gmode,
    output wire        map_shift,
    output wire [31:0] map_din,
    output reg  [31:0] chk_cmd,
    output reg  [3:0]  chk_en,
    output reg  [15:0] region,
    output reg         fine,
    input  wire        log_push,
    input  wire [9:0]  log_data,
    input  wire [7:0]  uo_pad,
    // Ethernet and guard: a second user of the memories of stopped cores
    output wire [15:0]     pins,              // synchronised {ui, uio}
    input  wire            eng_req, eng_we,
    input  wire [9:0]      eng_addr,
    input  wire [31:0]     eng_wdata,
    output wire            eng_gnt,
    output wire [31:0]     eng_rdata,         // one clock after eng_gnt
    output wire [88*N-1:0] all_rules,
    input  wire            armed,             // only checked programs may start
    input  wire [3:0]      pass,
    output wire [3:0]      refuse
);
  reg [15:0] s1, s2;
  reg [7:0]  u1, u2;                          // the output pins for the host: the gate passes the flash clock on, so they need this too
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin s1 <= 16'd0; s2 <= 16'd0; u1 <= 8'd0; u2 <= 8'd0; end
    else begin s1 <= {ui_in, uio_in}; s2 <= s1; u1 <= uo_pad; u2 <= u1; end
  assign host_s = s2[10:8];
  assign pins   = s2;

  wire [2:0] sp = bus_addr[14:12];
  wire       sp0 = (sp == 3'd0), sp1 = (sp == 3'd1), sp2 = (sp == 3'd2);

  reg  [N-1:0]     run;
  wire [31:0]      rd_core [0:N-1];
  wire [N-1:0]     c_irq;
  wire [4*N-1:0]   xd, xv, yd, yv, od;
  wire [20*N-1:0]  mx, my;

  // the host comes first; the other user waits (it has at least four clocks)
  wire [3:0]  run4 = {{(4-N){1'b0}}, run};
  wire [31:0] mqs [0:N-1];
  wire        host0 = sp0 & (bus_we | bus_rp | bus_re);
  reg  [1:0]  mc;                             // the memory that was read last: host and engine never read at the same time, so they share one bus
  assign eng_gnt   = eng_req & ~host0 & ~run4[eng_addr[9:8]];
  assign eng_rdata = mqs[mc];
  wire [31:0] mem_rd = (sp0 & (bus_addr[11:10] == 2'd0) & ~run4[bus_addr[9:8]]) ? eng_rdata : 32'd0;
  always @(posedge clk or negedge rst_n) if (!rst_n) mc <= 2'd0; else if (host0) mc <= bus_addr[9:8]; else if (eng_gnt) mc <= eng_addr[9:8];

  genvar c;
  wire [N-1:0]    cq_v, tx_fulls;             // chain: the item that core c sends to core c+1
  wire [10*N-1:0] cq_d;
  generate
    for (c = 0; c < N; c = c + 1) begin : g_core
      localparam P = (c + N - 1) % N, X = (c + 1) % N;       // the cores before and after this one
      wire sel0 = sp0 & (bus_addr[11:8] == c);
      wire sel1 = sp1 & (bus_addr[11:8] == c);
      wire [3:0] r = bus_addr[3:0];
      wire wr1 = bus_we & sel1;
      reg  [1:0]  cfg_role;
      reg         cfg_chain;                  // reports go to the next core's send queue instead of the host
      reg  [3:0]  cfg_idle;
      reg  [19:0] mapx, mapy;
      reg  [15:0] tagen;
      reg  [87:0] rules;
      always @(posedge clk or negedge rst_n)
        if (!rst_n) begin cfg_role <= 2'd0; cfg_chain <= 1'b0; cfg_idle <= 4'd0; mapx <= 20'd0; mapy <= 20'd0; tagen <= 16'd0; rules <= 88'd0; end
        else if (wr1) begin
          case (r)
            4'd0: begin cfg_role <= bus_wdata[1:0]; cfg_chain <= bus_wdata[2]; cfg_idle <= bus_wdata[7:4]; end
            4'd1: mapx <= bus_wdata[19:0];
            4'd2: mapy <= bus_wdata[19:0];
            4'd3: tagen <= bus_wdata[15:0];
            4'd8: rules[21:0] <= bus_wdata[21:0];
            4'd9: rules[43:22] <= bus_wdata[21:0];
            4'd10: rules[65:44] <= bus_wdata[21:0];
            4'd11: rules[87:66] <= bus_wdata[21:0];
            default: ;
          endcase
        end

      // program memory: the core owns it while running, the bus while stopped
      wire men, mem_en, mem_we;
      wire [7:0] maddr, mem_a;
      wire [31:0] mq;
      wire esel = eng_gnt & (eng_addr[9:8] == c);
      assign mem_en = run[c] ? men : (sel0 & (bus_we | bus_rp | bus_re)) | esel;
      assign mem_we = ~run[c] & (esel ? eng_we : bus_we & sel0);
      assign mem_a  = run[c] ? maddr : host0 ? bus_addr[7:0] : eng_addr[7:0];
      bn_mem u_mem (.clk(clk), .en(mem_en), .we(mem_we), .addr(mem_a), .d(eng_gnt ? eng_wdata : bus_wdata), .q(mq));
      assign mqs[c] = mq;
      assign all_rules[88*c +: 88] = rules;

      wire flush = wr1 & (r == 4'd7);
      wire tx_ne, tx_full, tx_pop, rx_ne, rx_full, rx_push;
      wire [9:0] tx_head;
      wire [3:0] tx_cnt;
      wire [13:0] rx_d, rx_q;
      wire [4:0] rx_cnt;
      bn_fifo #(.W(10), .LG(3)) u_tx (.clk(clk), .rst_n(rst_n), .clr(flush), .push(cq_v[P] | wr1 & (r == 4'd4)), .din(cq_v[P] ? cq_d[10*P +: 10] : bus_wdata[9:0]),
          .pop(tx_pop), .nx(1'b0), .dout(tx_head), .ne(tx_ne), .full(tx_full), .count(tx_cnt));
      bn_fifo #(.W(14), .LG(4)) u_rx (.clk(clk), .rst_n(rst_n), .clr(flush), .push(rx_push & ~cfg_chain), .din(rx_d),
          .pop(bus_re & sel1 & (r == 4'd5)), .nx(r[3]), .dout(rx_q), .ne(rx_ne), .full(rx_full), .count(rx_cnt));

      // chain: a report that broke no rule goes to the next core, with the two low bits of its label as `kind`. One register, so the long way is not in a path with the rules.
      reg       cv;
      reg [9:0] cd;
      always @(posedge clk or negedge rst_n) if (!rst_n) cv <= 1'b0; else cv <= rx_push & cfg_chain & ~rx_d[13] & ~rx_d[12];
      always @(posedge clk) if (cfg_chain) cd <= rx_d[9:0];
      assign cq_v[c] = cv;
      assign cq_d[10*c +: 10] = cd;
      assign tx_fulls[c] = tx_full;

      wire [14:0] st;
      bn_core u_core (.clk(clk), .rst_n(rst_n), .run(run[c]), .men(men), .maddr(maddr), .mq(mq),
          .cfg_role(cfg_role), .idle(cfg_idle), .mapx(mapx), .mapy(mapy), .tagen(tagen), .rules(rules), .clr_flags(wr1 & (r == 4'd6)),
          .tx_ne(tx_ne), .tx_head(tx_head), .tx_pop(tx_pop), .rx_full(rx_full & ~cfg_chain), .drop(cv & tx_fulls[X]), .rx_push(rx_push), .rx_data(rx_d),
          .s2(s2), .xd(xd[4*c+:4]), .xv(xv[4*c+:4]), .yd(yd[4*c+:4]), .yv(yv[4*c+:4]), .od(od[4*c+:4]), .status(st));
      assign mx[20*c+:20] = mapx;
      assign my[20*c+:20] = mapy;
      assign c_irq[c] = st[12] | rx_ne;

      reg [31:0] rd;
      always @* begin
        case (r)
          4'd0: rd = {24'd0, cfg_idle, 1'b0, cfg_chain, cfg_role};
          4'd1: rd = {12'd0, mapx};
          4'd2: rd = {12'd0, mapy};
          4'd3: rd = {16'd0, tagen};
          4'd5: rd = rx_ne ? {15'd0, 1'b1, 2'd0, rx_q} : 32'd0;
          4'd6: rd = {4'd0, tx_cnt, 3'd0, rx_cnt, run[c], st};
          4'd8: rd = {10'd0, rules[21:0]};
          4'd9: rd = {10'd0, rules[43:22]};
          4'd10: rd = {10'd0, rules[65:44]};
          4'd11: rd = {10'd0, rules[87:66]};
          4'd13: rd = (|rx_cnt[4:1]) ? {15'd0, 1'b1, 2'd0, rx_q} : 32'd0;   // the item after the first one
          default: rd = 32'd0;
        endcase
      end
      assign rd_core[c] = sel1 ? rd : 32'd0;
    end
  endgenerate

  // ------------------------------------------------------------ space 2
  wire wr2 = bus_we & sp2;
  wire [3:0] r2 = bus_addr[3:0];
  assign map_shift = wr2 & (r2 == 4'd4);
  assign map_din   = bus_wdata;
  wire log_ne, log_full;
  wire [9:0] log_q;
  wire [2:0] log_cnt;
  bn_fifo #(.W(10), .LG(2)) u_log (.clk(clk), .rst_n(rst_n), .clr(1'b0), .push(log_push), .din(log_data),
      .pop(bus_re & sp2 & (r2 == 4'd7)), .nx(1'b0), .dout(log_q), .ne(log_ne), .full(log_full), .count(log_cnt));
  reg log_lost;    // the log was full and an entry is missing; cleared by the next read
  always @(posedge clk or negedge rst_n)
    if (!rst_n) log_lost <= 1'b0;
    else if (log_push & log_full) log_lost <= 1'b1;
    else if (bus_re & sp2 & (r2 == 4'd7)) log_lost <= 1'b0;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      run <= {N{1'b0}}; gmode <= 2'd0; chk_cmd <= 32'd0; chk_en <= 4'd0; region <= 16'd0; fine <= 1'b0;
    end else if (wr2) begin
      case (r2)
        4'd0: run <= bus_wdata[N-1:0] & (run | pass[N-1:0] | {N{~armed}});
        4'd3: gmode <= bus_wdata[1:0];
        4'd5: chk_cmd <= bus_wdata;
        4'd6: {fine, chk_en, region} <= bus_wdata[20:0];
        default: ;
      endcase
    end

  assign refuse = (wr2 & (r2 == 4'd0) & armed) ? bus_wdata[3:0] & ~run4 & ~pass : 4'd0;

  integer k;
  always @* begin
    bus_rdata = mem_rd;
    for (k = 0; k < N; k = k + 1) bus_rdata = bus_rdata | rd_core[k];
    if (sp2) begin
      case (r2)
        4'd0: bus_rdata = {{(32-N){1'b0}}, run};
        4'd1: bus_rdata = {u2, uio_oe, s2};
        4'd2: bus_rdata = 32'h424E4331;
        4'd3: bus_rdata = {30'd0, gmode};
        4'd5: bus_rdata = chk_cmd;
        4'd6: bus_rdata = {11'd0, fine, chk_en, region};
        4'd7: bus_rdata = log_ne ? {14'd0, log_lost, 1'b1, 6'd0, log_q} : 32'd0;
        default: bus_rdata = 32'd0;
      endcase
    end
  end
  assign irq = (|c_irq) | log_ne;

  // ------------------------------------------------------------ pad merging (section 2)
  // Only one flip-flop changes per pad event, the maps are static: no glitches.
  reg [15:0] any_en, any_map, low;
  integer j, p;
  reg [3:0] idx;
  reg       en, v, m;
  always @* begin
    any_en = 16'd0; any_map = 16'd0; low = 16'd0;
    idx = 4'd0; en = 1'b0; v = 1'b0; m = 1'b0;
    for (p = 0; p < 16; p = p + 1)
      for (j = 0; j < 8 * N; j = j + 1) begin
        // j = {core, side, pin}
        if (j[2]) begin
          m = my[20*(j/8) + 5*(j%4) + 4]; idx = my[20*(j/8) + 5*(j%4) +: 4];
          v = yv[4*(j/8) + (j%4)];
          en = od[4*(j/8) + (j%4)] ? (yd[4*(j/8) + (j%4)] & ~v) : yd[4*(j/8) + (j%4)];
        end else begin
          m = mx[20*(j/8) + 5*(j%4) + 4]; idx = mx[20*(j/8) + 5*(j%4) +: 4];
          v = xv[4*(j/8) + (j%4)];
          en = od[4*(j/8) + (j%4)] ? (xd[4*(j/8) + (j%4)] & ~v) : xd[4*(j/8) + (j%4)];
        end
        if (m && idx == p[3:0]) begin
          any_map[p] = 1'b1;
          any_en[p]  = any_en[p] | en;
          low[p]     = low[p] | (~v & ((p > 7) | en));
        end
      end
  end
  assign uio_oe  = any_en[7:0];
  assign uio_out = any_en[7:0] & ~low[7:0];
  assign uo      = any_map[15:8] & ~low[15:8] & {{4{gmode == 2'd2}}, 4'b1100};
  wire _unused = &{1'b0, log_cnt, any_en[15:8], any_map[7:0], s2[15:11], 1'b0};
endmodule
`default_nettype wire
