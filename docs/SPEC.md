# Bouncer: chip specification v1

Bouncer is a protocol chip. One program describes a protocol once. The same program can then play either side,
listen, or **sit in the middle and block what the rules forbid**. A separate fast gate does the same for SPI flash
commands without waiting for the chip clock.

This file is the contract. The RTL (`src/`), the reference model (`model/`) and the assembler (`tools/`) are written
from it separately. "Cycle" means one `clk` cycle. "x := y" means register x takes y at the clock edge that ends the
cycle, so the new value is visible in the next cycle. All arithmetic is unsigned.

## 1. Pins

| Pin | Use |
|---|---|
| ui[0], ui[1], ui[2], uo[0] | host SPI: cs_n, sck, mosi, miso (mode 0) |
| ui[3], ui[4], ui[5], ui[6] | gate in: cs_n, sck, mosi from the controller; miso from the flash |
| uo[4], uo[5], uo[6], uo[7] | gate out: cs_n, sck, mosi to the flash; miso to the controller |
| uo[1] | irq |
| uio[7:0], ui[7:3], uo[7:2] | protocol pins (ui[6:3] and uo[7:4] only while the gate is in mode 2) |

**Physical pin index** (4 bits): 0-7 = uio[i] (in and out). 8-15 = reads ui[i-8], writes uo[i-8].
A core cannot write uo[0] or uo[1]. While the gate is not in mode 2, a core cannot write uo[7:4]. Those writes are ignored.

All inputs pass two flip-flops: `s1 := pad`, `s2 := s1`. Reset value of both is 0. Cores read `s2` only. The host reads the pins uo through two flip-flops as well (`u2`), because the gate passes a foreign clock on to them.

## 2. Core state (each of the NCORES cores; NCORES = 4)

| Name | Bits | Reset | Meaning |
|---|---|---|---|
| role | 2 | cfg | live role: 0 A, 1 B, 2 MON (listen), 3 MID (in the middle) |
| T, pc_cnt | 16, 8 | 0 | timer and its prescale counter |
| TC | 16 | 0 | timer value captured at the last event |
| r0, r1 | 16 | 0 | bits sent by A, bits sent by B, newest in bit 0 |
| O, osel | 8, 2 | 0 | byte being sent, its select |
| rep, ro, mod[1:0] | 1,1,2 | 0 | MID replaces the current byte; for which owner; a byte of owner i was replaced in this frame |
| L0, L1 | 8 | 0 | loop counters |
| K0..K3, TMO | 16 | 0, TMO=FFFF | time constants, timeout |
| PRE | 8 | 0 | timer prescale |
| CRC, POLY | 32 | 0 | left-aligned CRC register and polynomial |
| LTAB, LCFG | 16, 8 | 0 | line-code table, line options |
| PINS | 12 | 0 | od[3:0] = [3:0], take = [4], str[3:0] = [11:8]; bits [7:5] are not used |
| lpb, lv, run, cb, stf | 1,1,3,4,1 | 0 | line state: previous data bit, last level, run length, chip buffer, "last bit was a stuff bit" |
| trk, tp | 1, 2 | 0 | edge tracking on, tracked pin |
| bo, ph | 1, 2 | 0 | MID relay (section 4): owner of the last BIT (0 = A, 1 = B), phase of the current relay |
| fy | 1 | 0 | "facing Y": this endpoint works on side Y instead of side X (after a takeover) |
| lost, lerr, eop, tmof, blocked, alert, ovf, halted | 1 each | 0 | flags |
| xd, xv, yd, yv | 4 each | 0 | per logical pin and side: driving, value |
| dir, blank | 2x4, 2x4 | 0 | MID forward direction per logical pin: 0 none, 1 X to Y, 2 Y to X; blanking counter |
| lxp, lyp | 4 each | 0 | lx, ly of the previous cycle (updated every cycle) |

LCFG: [2:0] stuffN (0 = no stuffing), [3] stype (0: after N equal bits, 1: after N ones), [4] toggle, [5] crcinv, [6] ipb, [7] ilv.

Everything written by SET (K, TMO, PRE, L, CRC, POLY, LTAB, LCFG, PINS) belongs to the program, not to the host.

### Logical pins
A program names logical pins 0-3. MAPX and MAPY (host registers) map each to a physical pin: 5 bits per pin,
`{en, idx[3:0]}`, pin 0 in the lowest bits. `lx[p]` = s2 of the mapped pin, or idle[p] if en = 0. `ly[p]` likewise with MAPY.
Side X faces party A. Side Y faces party B. Roles A, B and MON use one side only: their **own side** E, which is X while fy = 0 and Y while fy = 1.
In the instruction list below, wherever an endpoint reads or drives "X" (lx, xv, xd, lxp, "release on X"), read its own side E. The other side is not touched by endpoints.

**Release** of a pin on one side means d := 0 and v := idle[p] (idle[3:0] is a host register, space 1 register 0 bits [7:4]).
**Drive** of value b means d := 1 and v := b.

### Pads
For physical pin i, over all cores, sides and logical pins mapped to it with en = 1:
- uio (i < 8): `en_j = od ? (d & ~v) : d`. uio_oe[i] = OR of en_j. uio_out[i] = AND over j of (v_j | ~en_j) while uio_oe[i] = 1, else 0.
- uo (i >= 8): uo[i-8] = 0 if nothing is mapped, else the AND of all mapped v_j (d is ignored).
There is no register after xd/xv/yd/yv.

## 3. Timing of instructions
- A core executes one instruction at a time. An instruction **completes** in some cycle c. The next instruction in sequence
  first executes in c+1. If the instruction jumps, the target first executes in c+2 (one empty cycle).
- When the host sets a run bit in cycle c (the bus write cycle), the core state is reset at the end of cycle c+1: the reset values above except the host
  registers and FIFOs, with role := configured role and all pins released. The timer then runs: T = 0 in c+2. Address 0 first executes in **c+3** (T = 1 there if PRE = 0).
- When the host clears a run bit in cycle c, instructions stop from cycle c+1 on and all pins are released from cycle c+2 on. While run = 0 every pin follows release
  (d = 0, v = idle), lxp and lyp go on, and all other core state is held, so the host can still read the status.
- pc wraps at 256.

**Timer.** An **event** in cycle e sets the timer so that in cycle e+k, T = floor(k / (PRE+1)), saturating at 65535.
As registers: event: if PRE = 0 then T := 1, pc_cnt := 0 else T := 0, pc_cnt := 1. No event: if pc_cnt = PRE then
pc_cnt := 0, T := T+1 (saturating) else pc_cnt := pc_cnt + 1. TC := T is done in the same cycle as every event, and also when an
EDGE or TICK with `keep` completes. Reset of a core is not an event (T starts at 0 with pc_cnt = 0).

**ts** (9 bits): ts[8] = 0: the number ts[7:0]. ts[8] = 1: K[ts[1:0]] >> ts[3:2].  "due" below: `tgo = (T >= ts)`.

## 4. Owners
O (2 bits): 0 = A, 1 = B, 2 or 3 = ANY. `me(O)` is true when role = A and O = A, or role = B and O = B.
near(O) for MID: X if O = A or ANY, Y if O = B. far is the other side.

**setdir(p, O)** (MID only): new = 1 if near(O) is X, else 2. If dir[p] = new: nothing. Else dir[p] := new, and release the pin on
its new source side; if that source side had d = 1 then blank[p] := 3, else blank[p] := 0.

**Forwarding** (MID, every cycle, for every pin with dir[p] != 0 at the start of the cycle and not changed in this cycle by the
instruction): if blank[p] != 0: blank[p] := blank[p]-1 and the destination side is released; else the destination side is driven with the
source side's current value (lx or ly).
**Own drive** by MID on the far side (replacement, stretch): dir[p] := 0, blank[p] := 0, drive the far side; release the near side
(except where stretch says otherwise).
**Relay** (MID, for open-drain clocks that either side may hold low, such as I2C SCL). str[p] = 1 marks such a pin. For an EDGE on p, and for a CHOICE with v = 0 on p, by owner O (ANY counts as A):
if bo = O the data came from the same side as the clock, and the bit is **taken first and passed on afterwards** (rules "relay" below). The target's clock stays low until the bit is
complete, and until the program has judged it. If bo != O the data comes from the far side, and the far clock runs first (rules "far first").
- bo := owner, at every BIT executed as MID (A if ae, else B). bo := 0 at frame and at the start of a core. ph is 0 except inside a relay; done, timeout and core start set it to 0.
- **freeze**: for every pin i except p with dir[i] = near to far: dir[i] := 0, blank[i] := 0, and the drivers of pin i on both sides keep their value (also in this cycle: no forwarding).
- relay, EDGE v = 1: when tgo: release p on the near side, dir[p] := 0. Done when tgo and the near value = 1; in that cycle also freeze.
- relay, EDGE v = 0: ph = 0: when the near value = 0: drive 0 on the near side, release p on the far side, dir[p] := 0, freeze, ph := 1.
  ph = 1: when the far value = 1: ph := 2 and a timer event. ph = 2: when tgo: drive 0 on the far side, done.
- relay, CHOICE v = 0: ph = 0: when the near side shows outcome 0, 1 or 2 (same test as elsewhere): osel := 0, 2 or 3; if outcome 0 drive p with 0 on the near side; release p on the far side,
  dir[p] := 0, freeze, ph := 1. ph = 1: as above. ph = 2: when tgo: if osel < 2 drive p with 0 on the far side, else drive q on the far side with 1 (osel 2) or 0 (osel 3); done with that outcome. No setdir. In that cycle q is not forwarded and
  its blank does not count, also if dir[q] is far to near (only a program that turned q around without a BIT gets there).
- far first, EDGE v = 0: when the near value = 0: drive 0 on both sides, dir[p] := 0, done.
- far first, EDGE v = 1: when tgo: release the far side, dir[p] := 0; if also the far value = 1: release the near side; if also the near value = 1: done.

While blocked = 1 (or it becomes 1 in this cycle), the configured role is MID, and fy = 0 (and it does not become 1 in this cycle), all d := 0 and all v := idle at the end of every cycle, whatever the instruction did.
dir and blank still update.

## 5. Instructions (32 bits, op = [31:28])
Unlisted bits are 0. Every op not listed is a NOP. "Endpoint" = role A, B or MON.

### 0 SYS
Independent actions, all in one cycle: [0] halt, [1] frame, [2] alert := 1, [3] r0 := 0, [4] r1 := 0, [5] line init (lpb := ipb, lv := ilv, run := 0, stf := 0,
cb := 0), [6] trk := 1 and tp := [9:8], [7] trk := 0, [10] release all pins on both sides and dir := 0, blank := 0, [11] L1 := r0[7:0] (& 0F if [13]), [12] L1 := r1[7:0] (& 0F if [13]),
[14] timer event, [15] listen, [16] CRC step with the bit r0[0] (its value before this instruction), [17] L1 := O (& 0F if [13]), [18] K0 := TC.
listen: role := MON, fy := 0, release all pins on both sides, dir := 0, blank := 0.
frame: role := configured role, fy, blocked, lost, lerr, eop, tmof, stf, rep, mod := 0. halt: the core stops executing (halted := 1), pins keep their state, forwarding goes on.
If [6] and [7] are both set, [7] wins. Of [11], [12] and [17], [17] wins, then [12]. If [1] and [15] are both set, [15] wins for role.

### 1 EDGE: [27:26] O, [25:24] p, [23] v, [22] rdy, [21] tmo, [20] keep, [19:18] lp, [16:9] tgt, [8:0] ts
- me(O): when tgo, and (rdy = 0 or the TX FIFO is not empty): drive p on X with v. Done in that cycle, except when od[p] = 1 and v = 1: then done only when also lx[p] = 1 in that cycle.
- other endpoint: release p on X every cycle; done when lx[p] = v.
- MID, str[p] = 0, O = A or B: setdir(p, O) every cycle; done when the near value = v and, at the start of the cycle, dir[p] already had the wanted direction and blank[p] = 0 (so the core never takes its own old level for the other party's edge).
- MID, str[p] = 0, ANY: if lx[p] = v: setdir(p, A), done. Else if ly[p] = v: setdir(p, B), done.
- MID, str[p] = 1: relay or far first, section 4.
- On done: if keep = 0 an event, else TC := T only. Then the loop rule.
- Timeout: if tmo = 1, not done, and T >= TMO: release all pins on both sides, dir := 0, blank := 0, tmof := 1, event, jump to address 0.

**Loop rule** (EDGE, TICK, and JMP conditions 1 and 2). lp = 1 uses L0, lp = 2 uses L1, 0 or 3: no loop. If stf = 1: stf := 0 and jump to tgt without counting.
Else if L = 1: L := 0, continue. Else L := L-1 (0 wraps to 255) and jump to tgt.

### 2 TICK: [20] keep, [19:18] lp, [16:9] tgt, [8:0] ts
Done when tgo or on a track event (section 6). On done: as EDGE.

### 3 BIT: [27] ae, [26:25] ap, [24] be, [23:22] bp, [21] line, [20:19] chip, [18] diff, [17] crc, [16] raw, [8:0] ts
Waits for tgo, then in that cycle, for owner A with pin ap if ae, and for owner B with pin bp if be (if both name the same pin, B's action wins):
- me: drive p on X with val; if diff also drive p^1 with ~val.
- other endpoint: release p (and p^1 if diff) on X.
- MID: own(O) = crc ? mod[O] : (rep and ro = O). If own: own drive on the far side with val (and p^1 with ~val if diff). Else setdir(p, O) (and p^1 if diff).

val: db = crc ? CRC[31] ^ crcinv : O[7]. If line and not raw and due: db = stype ? 0 : ~lpb. If line: c = LTAB[{lpb, db, chip}], val = toggle ? lv ^ c : c. Else val = db.
due = (stuffN != 0) and (run >= stuffN).

### 4 GET: [27] ae, [26:25] ap, [24] be, [23:22] bp, [21] line, [20:19] chip, [18] diff, [17] crcx, [16] raw, [15] lst, [14] fold, [13] arb, [8:0] ts
Waits for tgo, then in that cycle. For each enabled owner O with pin p, the bit b(O) is:
- me and arb = 0: xv[p]. me and arb = 1: lx[p]; if it differs from xv[p]: **lost**: lost := 1, role := MON, release all pins on X.
- other endpoint: lx[p].
- MID: own(O) (with crcx in place of crc): the far side's v[p]. Else the near value.
Let o1 = A if ae, else B, and b1 = b(o1), p1 its pin.
- diff: if the p1 and p1^1 values that o1's side shows (lx for endpoints, the near side for MID) are both 0: eop := 1.
- **line = 0:** if ae: r0 := {r0[14:0], b(A)}. If be: r1 := {r1[14:0], b(B)}. stf := 0. commit bit = b1.
- **line = 1:** only o1 counts. c = toggle ? b1 ^ lv : b1. lv := b1. cb[chip] := c. If lst = 0, nothing more happens.
  If lst = 1: let q = cb with bit [chip] replaced by c. m0 = for all i <= chip: LTAB[{lpb,0,i}] = q[i]; m1 the same with LTAB[{lpb,1,i}]. dec = m1. If neither: lerr := 1.
  lpb := dec. If raw = 0 and due: it is a stuff bit: stf := 1, run := stype ? 0 : 1, lerr := 1 if dec != (stype ? 0 : ~lpb), nothing is committed.
  Else stf := 0, run := raw ? 0 : stype ? (dec ? run+1 : 0) : ((run != 0 and dec = lpb) ? run+1 : 1) (3 bits, saturating at 7), and commit dec into r0 (o1 = A) or r1 (o1 = B).
- On a commit (or line = 0): if crcx = 0: O := {O[6:0], 1}. If fold: CRC step with bit (crcx ? bit ^ crcinv : bit): fb = CRC[31] ^ bit; CRC := (CRC << 1) ^ (fb ? POLY : 0).
If neither ae nor be: only the wait happens.

### 5 CHOICE: [27:26] O, [25:24] p, [23] v, [21] tmo, [20:19] q, [8:0] ts
The owner makes one of three edges and everyone sees which. Outcome 0: p became v, continue at pc+1. Outcome 1: q rose, go to pc+2. Outcome 2: q fell, go to pc+3.
- me(O): when tgo: osel 0 or 1: drive p with v, outcome 0. osel 2: drive q with 1, outcome 1. osel 3: drive q with 0, outcome 2. If the driven value is 1 and that pin has od = 1, done only when its lx = 1 too.
- other endpoint: release p and q on X every cycle. If lx[p] = v: outcome 0. Else if lx[q] = 1 and lxp[q] = 0: outcome 1. Else if lx[q] = 0 and lxp[q] = 1: outcome 2.
- MID, str[p] = 1, v = 0, bo = O: relay, section 4. Otherwise MID: setdir(q, O). If str[p] = 0 also setdir(p, O). The same test on the near side. If str[p] = 1 and outcome 0 (v = 0): drive 0 on both sides, dir[p] := 0, as in EDGE.
On done: event. Outcomes 1 and 2 are jumps (target in c+2). Timeout as EDGE. p and q must be different pins (the assembler checks this; the behaviour is not defined otherwise).

### 6 LOAD: [27:26] O, [25] imm, [24] wait, [23] rev, [9:8] isel, [7:0] val
- me(O): imm = 1: O := val, osel := isel. imm = 0: if the TX FIFO has an item: pop it, O := data (bits reversed if rev), osel := sel. If empty: wait = 1 stalls, wait = 0: O := val, osel := isel. (`val` is never reversed.)
- MID: rep := 0; if imm = 0 and the TX FIFO has an item: pop it; if its sel = 1: rep := 1, ro := owner (B = 1), O := data (reversed if rev), mod[O] := 1. Never stalls. ANY counts as A.
- others: nothing. Takes one cycle.

### 7 PUSH: [27:24] tag, [23:21] src, [20] rev, [19] check only, [7:0] val
b = src 0 r0[7:0], 1 r0[15:8], 2 r1[7:0], 3 r1[15:8], 4 val, 5 TC[7:0], 6 TC[15:8], 7 {role, blocked, lost, lerr, eop, tmof, CRC = 0}; reversed if rev. One cycle.
**Rules** (4 per core: en, deny, tag, mask, value). A rule hits when en and its tag = tag and (b & mask) = (value & mask).
viol = (some deny rule hits) or (some enabled allow rule has this tag, and no allow rule hits).
On viol: role A or B: role := MON, release all pins on X ("this is not for me"). MID: blocked := 1, alert := 1; and if take = 1 a **takeover**: role := A, fy := 1, dir := 0, blank := 0, all pins of side X released, the pins of side Y keep the d and v
they have (no forwarding in this cycle). From the next cycle on the core is party A towards the target, so the program can end the transfer properly. MON: alert := 1. With fy = 1 nothing is different: role A or B becomes MON and releases its own side, MON sets alert.
Unless [19], and if TAGEN[tag] = 1: push {viol, blocked (old value), tag, b} to the RX FIFO; if it is full: ovf := 1, nothing pushed.

### 8 JMP: [27:24] cond, [23] inv, [22:21] p, [20] side, [16:9] tgt, [8:0] ts
Jump if cond (xor inv). 0 always, 1 loop rule on L0, 2 loop rule on L1 (for 1 and 2, inv = 1 means instead: jump if L0 (L1) = 1, nothing is counted and stf is kept), 3 CRC = 0, 4 lost, 5 lerr, 6 eop, 7 tmof, 8 TX FIFO not empty, 9 role = A, 10 role = B,
11 TC >= ts, 12 the value of p on side (0 X, 1 Y), 13 blocked, 14 due, 15 osel[0].

### 9 JR: [27] r, [26] inv, [24:17] mask, [16:9] tgt, [7:0] val
Jump if ((r ? r1 : r0)[7:0] & mask) = (val & mask), xor inv.

### 10 SET: [27:24] dst, [15:0] val
0-3 K0..K3, 4 TMO, 5 PRE, 6 L0, 7 L1, 8 CRC[31:16], 9 CRC[15:0], 10 POLY[31:16], 11 POLY[15:0], 12 LTAB, 13 LCFG, 14 PINS, 15 nothing.
SET PRE takes effect for the comparison pc_cnt = PRE from the next cycle on.

### 11 DRV: [27:26] O, [25:24] p, [23:22] a, [21] solo, [8:0] ts
Waits for tgo. me(O): a = 0/1 drives p on X, a = 2 or 3 releases it. Other endpoint: release p on X. MID: setdir(p, O). No event. If solo = 1, only me(O) acts; everybody else (MID too) only waits for tgo.

## 6. Tracking
A track event happens in a cycle when trk = 1, the core runs and is not halted, and the tracked pin's source changed: src(now) != src(previous cycle), with src = the own side's value for endpoints, lx for MID with dir[tp] = 0 or 1, ly for MID with dir[tp] = 2;
it is suppressed for A and B while they drive the tracked pin on their own side. The event restarts the timer (an event), whatever instruction is running. If that instruction is a TICK, it completes.

## 7. Bus (inside the chip, between the host port and the cores)
`we, re, addr[14:0], wdata[31:0], rdata[31:0]`. A write takes effect at the end of the cycle with we = 1. addr = {space[2:0], a[11:0]}.

| Space | a | Write | Read |
|---|---|---|---|
| 0 | {core[3:0], word[7:0]} | program word (only while that core is stopped) | program word (only while stopped) |
| 1 | {core, 4'b0, reg[3:0]} | see below | see below |
| 2 | reg | see below | see below |

Space 1 (a[7:4] is ignored): 0 {idle[3:0], 2'b00, role[1:0]}, 1 MAPX (20), 2 MAPY (20), 3 TAGEN (16), 4 write: TX push {sel[9:8], data[7:0]} (ignored if full), 5 read: RX pop {valid[16], viol[13], blocked[12], tag[11:8], data[7:0]} (0 if empty), 13 read: the item after the first one in the same format, nothing is popped, 6 status read; any write clears alert and ovf (a flag that is set in the same cycle stays set),
7 write: empty both FIFOs, 8-11 rules {en[21], deny[20], tag[19:16], mask[15:8], value[7:0]}. Host registers and FIFO pointers reset to 0.
TX FIFO: 8 entries. RX FIFO: 16 entries. An item written in cycle c can be popped from c+1.
Status: {TX count[27:24], RX count[20:16], run[15], halted[14], ovf[13], alert[12], tmof[11], eop[10], lerr[9], lost[8], blocked[7], role[6:5]}.
Space 2: 0 RUN mask (r/w; a core restarts only on a 0 to 1 change), 1 read {u2 uo[7:0], uio_oe[7:0], s2 ui[7:0], s2 uio[7:0]}, 2 read ID 0x424E4331, 3 GATE mode (2 bits, r/w), 4 write: shift 32 bits into the gate's allow map, 5 address-checked commands (4 x 8, r/w),
6 {checkmask[19:16], region map[15:0]} (r/w), 7 read: gate log pop {lost[17], valid[16], verdict[9:8], cmd[7:0]}.
irq = any core has (alert or RX not empty), or the gate log is not empty.

## 8. Host port
SPI mode 0, sampled by clk, sck at most clk/8. Header 16 bits, MSB first: {write, space[2:0], a[11:0]}. Writes: 32-bit words follow. Reads: 8 dummy bits, then 32-bit words.
**Two items per word.** A word read from space 1 register 5 holds two records of 16 bits, the older one first: {valid, 0, viol, blocked, tag, data}. The records are popped when the first bit of that
word is read. A word written to space 1 register 4 always pushes its low half {sel[9:8], data[7:0]}; if bit 31 is 1, the high half {1, sel[25:24], data[23:16]} is pushed first.
The address goes up by one per word, except for space 1 registers 4 and 5 and space 2 registers 4 and 7.

## 9. The gate
Sits between an SPI controller and a flash chip (SPI modes 0 and 3). Runs on the controller's clock, not on clk.
Modes: 0 **closed** (reset value: flash cs_n = 1, sck = 0, mosi = 0, miso to the controller = 1), 1 **filter**, 2 **off** (the pins belong to the cores), 3 closed.
Going into or out of mode 1 only takes effect while the controller's cs_n is high.

In filter mode:
- cs_n and mosi pass straight through. sck passes through one clock-gate cell. miso passes straight back. No flip-flop is in these paths.
- The 8 bits after cs_n falls are the command. The 8th clock pulse reaches the flash only if allow[command] = 1. If not, sck to the flash stays low until cs_n rises. A flash ignores a 7-bit command.
- If the command is allowed and equals an enabled address-checked command, the next 8 bits are the top address byte. The 16th clock pulse reaches the flash only if region[address byte bits 7:4] = 1.
- Each finished command is logged: verdict 0 passed, 1 command blocked. A blocked address adds a second entry with verdict 2. The log holds 4 entries; new ones are dropped when it is full. Then the next read has lost = 1.
- allow[] is a 256-bit shift register: a write shifts left by 32 and puts the new word at [31:0]. So the first word written ends up at allow[255:224]. It must be loaded while the gate is closed, and so must registers 5 and 6.

## 10. Settled questions
Points where an earlier draft of this file was unclear. (1) Forwarding runs while a core is halted and during jump bubbles, not while run = 0. (2) The timer goes on while halted.
(3) FIFO full and empty are judged at the start of the cycle. A flush wins over a push in the same cycle. (4) In the cycle where `frame` clears blocked, pins are still held released if fy = 0; if fy = 1 they keep their drivers.
(5) With lp = 0 or 3 the loop rule does nothing, stf keeps its value. (6) If the A and B pins of a BIT overlap (also through p^1), only B's action happens on that pin.
(7) CHOICE as MID with str[p] = 1, v = 1 and outcome 0 completes and drives nothing. (8) With arb and both ae and be, both bits are checked for a lost arbitration, also when line = 1.
(9) A write to a program word, and a program read, need run = 0; halted is not enough. (10) Cores can read ui[6:3] in every gate mode.
