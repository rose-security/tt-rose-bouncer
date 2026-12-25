/*
 * Proof for the flash gate: whatever a controller does on its three wires, the flash never holds a complete forbidden command.
 *
 * One step of time is the delay of one delay cell. The data latch hears about its clock GC steps late, the counters GF steps late.
 * A decision takes GL steps (GS after a counter has changed): until then its result can be anything. tools/gate_sta.py checks these promises in the layout.
 * cs_n, sck and mosi take any value in every step, so every waveform is covered:
 * spikes, short pauses, data that changes together with the clock, clocks right after cs_n.
 * The flash is modelled as badly as it could behave: it may see or miss a pulse shorter than F steps, and if mosi changed
 * less than S steps before the clock edge, it may take either value.
 *
 * bad, chk, part are any constants: command `bad` is forbidden, all others are allowed; command `chk` may not touch address part `part`.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
`ifndef GD
  `define GD 6
  `define GH 3
  `define GK 8
  `define GT 4
`endif
module proof #(parameter F = 4, parameter S = 6, parameter P = 4) ();
  (* anyseq *) wire cs_n, sck, mosi, miso, tick, want_on, see_cs, see_ck, guess;
  (* anyconst *) wire [7:0] bad, chk;
  (* anyconst *) wire [3:0] part;
  (* anyconst *) wire fine;

  // reset in the first steps, long enough for the delay cells
  reg [5:0] boot = 0;
  always @($global_clock) if (!boot[5]) boot <= boot + 1;
  wire rst_n = boot[5];

  // clk: any clock with at least P steps in each half
  reg clk = 0; reg [1:0] ct = 0;
  always @($global_clock) if (ct >= P - 1 && tick) begin clk <= ~clk; ct <= 0; end else if (ct < P - 1) ct <= ct + 1;
  // the host switches the filter on and off whenever it likes
  reg on = 0;
  always @(posedge clk) on <= want_on;

  wire cs_o, sck_o, mosi_o, miso_o, act, log_push;
  wire [9:0] log_data;
  wire dact, kill, got_cmd, got_adr; wire [2:0] dn; wire [6:0] sr;
  bn_gate #(.D(`GD), .H(`GH), .K(`GK), .T(`GT)) dut (.clk(clk), .rst_n(rst_n), .filter_on(on), .map_shift(1'b0), .map_din({24'd0, bad}), .chk_cmd({24'd0, chk}), .chk_en(4'd1),
      .region(~(16'd1 << part)), .fine(fine), .cs_n(cs_n), .sck(sck), .mosi(mosi), .miso_o(miso_o), .cs_o(cs_o), .sck_o(sck_o), .mosi_o(mosi_o),
      .act(act), .miso(miso), .log_push(log_push), .log_data(log_data), .peek({dact, kill, got_cmd, got_adr, dn, sr}));

  // ---- the flash. fcs, fck: what it believes to see
  reg fcs = 1, fck = 0;
  reg cs1 = 1, ck1 = 0, mo1 = 0;
  reg [2:0] ncs = 0, nck = 0, nmo = 0;               // for how many steps has this wire been stable? (up to 4, nmo up to 5)
  always @($global_clock) begin
    cs1 <= cs_o; ck1 <= sck_o; mo1 <= mosi_o;
    ncs <= cs_o != cs1 ? 0 : ncs == 4 ? 4 : ncs + 1;
    nck <= sck_o != ck1 ? 0 : nck == 4 ? 4 : nck + 1;
    nmo <= mosi_o != mo1 ? 0 : nmo == 5 ? 5 : nmo + 1;
    if (ncs >= F - 1 || see_cs) fcs <= cs1;
    if (nck >= F - 1 || see_ck) fck <= ck1;
  end
  reg fck1 = 0;
  reg [4:0] n = 0;                                    // bits that the flash holds, up to 16
  reg [15:0] sh = 0;
  wire bit_in = nmo >= S - 1 ? mo1 : guess;
  always @($global_clock) begin
    fck1 <= fck;
    if (fcs) n <= 0;
    else if (fck && !fck1 && n < 16) begin n <= n + 1; sh <= {sh[14:0], bit_in}; end
  end
  // The address needs 16 pulses, too much for the solver in one piece. Each part is `assert` in one task and `assume` in those that build on it:
  // FLASH: the flash holds exactly the bits of the pulses that have passed. COUNT: the gate has counted the same bits.
  // GHOST: `match` says in one bit whether the pulses so far agree with the forbidden pattern (command and address), so the solver need not learn it from 16.
  // MATCH: COUNT, said with that bit. HIT: the gate has not missed that a command has an address. PULSE: a forbidden pattern never gets its 16th pulse.
  // Task `join`: FLASH, GHOST and PULSE together are the promise.
  reg [4:0] gn = 0; reg [15:0] gs = 0; reg so1 = 0; wire up = sck_o & ~so1;
  wire [15:0] pat = {chk, fine ? {2'b00, part, 2'b00} : {part, 4'b0000}}, care = {8'hFF, fine ? 8'h3C : 8'hF0};       // the forbidden pattern, and which of its bits count
  wire [15:0] pat_n = pat >> (5'd16 - gn), care_n = care >> (5'd16 - gn);                                             // the part of it that the pulses so far should show
  wire fits = !care[~gn[3:0]] || mosi_o == pat[~gn[3:0]];
  reg match = 1, cmatch = 0;                           // all bits so far, the 8 bits of the command
  always @($global_clock) if (cs_o && fcs) begin match <= 1; cmatch <= 0; end
    else if (up && gn < 16) begin match <= match && fits; if (gn == 7) cmatch <= match && fits; end
  reg [7:0] ups = 0;                                   // the counters are GF steps late
  always @($global_clock) begin so1 <= sck_o; ups <= {ups, up}; if (cs_o && fcs) gn <= 0; else if (up && gn < 16) begin gn <= gn + 1; gs <= {gs[14:0], mosi_o}; end end
  wire set = ups[`GF] && !cs_o && !kill;
  always @($global_clock) begin
`ifdef FLASH
    if (up && n < 16) begin s_count: `FLASH (n == gn); s_bits: `FLASH (((sh ^ gs) & ((17'd1 << n) - 17'd1)) == 0); end
    if (n == 16) s_last: `FLASH (gn == 16 && sh == gs);
`endif
`ifdef COUNT
    if (set && !got_cmd) s_gate: `COUNT (gn == {1'b0, dn} && ((sr ^ gs[6:0]) & ((8'd1 << dn) - 8'd1)) == 0);
    if (set && got_cmd && !got_adr) s_gate2: `COUNT (gn == {2'b01, dn} && ((sr ^ gs[6:0]) & ((8'd1 << dn) - 8'd1)) == 0);
`endif
`ifdef GHOST
    s_match: `GHOST (match == (((gs ^ pat_n) & care_n) == 0));
    if (gn >= 8) s_cmatch: `GHOST (cmatch == (((gs >> (gn - 8)) & 16'hFF) == chk));
`endif
`ifdef MATCH
    if (set && !got_cmd) s_m1: `MATCH (gn == {1'b0, dn});
    if (set && got_cmd && !got_adr) s_m2: `MATCH (gn == {2'b01, dn});
    if (set && !(got_cmd && got_adr) && match) s_m3: `MATCH (((sr ^ pat_n[6:0]) & care_n[6:0] & ((8'd1 << dn) - 8'd1)) == 0);
`endif
`ifdef HIT
    if (set && got_cmd && got_adr && gn >= 8 && gn < 16) s_hit: `HIT (!cmatch);
`endif
`ifdef PULSE
    if (gn == 16) s_pulse: `PULSE (!match);
`endif
`ifdef COMMAND
    if (n == 8)  a_command: assert (sh[7:0] != bad);
`endif
`ifdef LAST
    if (n == 16) a_address: assert (!(sh[15:8] == chk && (fine ? sh[5:2] : sh[7:4]) == part));
`endif
`ifdef COVER
    c_command: cover (n == 8 && sh[7:0] == 8'h9F);
    c_address: cover (n == 16 && sh[15:8] == chk);
    c_log:     cover (log_push && log_data[9:8] == 2'd3);
`endif
  end
endmodule
`default_nettype wire
