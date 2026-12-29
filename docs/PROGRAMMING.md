# Protocol programming guide

A single `.bn` file describes a transaction from both endpoints’ perspectives. The host selects the core’s role at load time. The same program can act as controller, target, listener or inline relay.

For each signal change, name the endpoint that drives it. In `edge A scl 0`, A pulls the clock low. The other roles observe or relay that transition.

[Worked example](#an-example-from-start-to-end) · [Timing](#time) · [Instructions](#instructions) · [Directives](#first-lines-of-a-program) · [Line codes](#line-codes) · [Rules](#rules) · [Broken frames](#broken-frames) · [Multiple cores](#cores-that-work-together) · [Common mistakes](#mistakes-that-are-easy-to-make) · [Testing](#testing-a-new-language)

## An example from start to end

In this two-wire example, controller A supplies the clock and sends a one-byte request. Sensor B replies with one byte.

```asm
.name Sensor
.param KHZ = 100                ; clock on the wire
.pins clk dat
.od dat                         ; both sides may pull this wire low; a resistor pulls it high
.idle1 dat                      ; at rest: clk low, dat high
.time h = CLK / (KHZ * 2000)    ; half a clock period
.timeout CLK / (KHZ * 100)      ; ten periods without a clock: give up
.tag ask 0
.tag answer 1
        edge A clk 0            ; everybody waits until the clock rests
start:  sys frame               ; a new frame: forget what was before
        load A fifo wait        ; A waits here for a question from its host. The others go on
        edge A dat 0 @h         ; START: the data wire falls
        set l0 8
q:      bit A:dat @h/2          ; A puts out one bit of the question
        edge A clk 1 tmo @h     ; the clock rises
        get A:dat               ; everybody reads the bit
        edge A clk 0 @h loop l0 q
        push r0 tag=ask         ; report the question. The rules look at it here
        load B fifo else=0xFF   ; B takes the answer from its host
        set l0 8
a:      bit B:dat @h/2          ; now B owns the data wire
        edge A clk 1 tmo @h
        get B:dat
        edge A clk 0 @h loop l0 a
        push r1 tag=answer
        edge B dat 1 @h/2       ; B lets go, everybody waits until the wire is high
        jmp start
```

With the question 0x05 and the answer 0x17 the wires look like this (one character is 2.5 us):

```
clk ___‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾__‾‾___________
dat ‾______________________‾‾‾_____‾‾‾_____________‾‾‾_____‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾
```

Read it from the left: `dat` falls while the clock is low (START), then eight bits of the question, `00000101`, then eight bits of the answer, `00010111`. Every bit is valid while the clock is high.

What each role does with the same line `edge A clk 1 tmo @h`:

| Role | What it does |
|---|---|
| A | waits until h clocks after the last event, then drives `clk` high |
| B, listener | wait until `clk` is high |
| middle | waits until `clk` is high on A's side, and passes everything on to B's side meanwhile |

`test/t_manual.py` takes this program out of this page, runs it with five chips and compares the drawing.

## Time

The timer starts again at every *event*: a finished `edge`, `tick` or `choice`, or `sys event`. `@8` means "8 clocks after the last event". So small delays do not add up.

- `@12`: clocks, up to 255. For longer times give them a name: `.time name = expression` (four of them), then `@name`, `@name/2`, `@name/4`, `@name/8`.
- An instruction takes one clock, a jump two. Instructions without a time run at once.
- `.pre CLK/1000000-1` makes the timer count microseconds, for slow languages.
- The timer has 16 bits: at most 65535 steps, 1.09 ms at 60 MHz. For more, use `.pre`, or let only the owner count and the others wait for the edge: `jnot roleA go`, `set l0 20`, `g: tick @ms loop l0 g`, `go: edge A d 0`.
- `.timeout n` limits the waiting time of steps marked `tmo`. When it is over, the core lets go of all wires and starts again at the first line. The condition `tmo` is then true until the next `sys frame`.
- `.timeout n all` puts the limit on every `edge` and `choice`, except those marked `idle` (the wait for the start of a frame) and those with `rdy`. Use it when the language says how long a pause inside a frame may last. Then a disturbed frame cannot stop your program for ever.
- `@8!` means "8 clocks after the last event, and never later". If the program gets to this step too late, the core lets go of all wires, stops, and sets the flags `late` and `alert`. `.strict` marks every time in the program like that. It fits programs that never wait for the host in the middle of a frame.
- `sys learn` measures: it puts the length of the last wait into the first `.time` constant (`autobaud.bn`).

## Instructions

`O` is the owner: `A`, `B`, or `ANY` (whoever does it first). Things in brackets can be left out.

| Instruction | What it does |
|---|---|
| `edge O pin v [rdy] [tmo] [idle] [keep] [loop l0 lab] [@t]` | O drives the pin to v, everybody else waits until it gets there. `rdy`: O first waits until its host has sent something. `keep`: the timer goes on |
| `tick [keep] [loop l0 lab] [@t]` | wait |
| `bit [A:p] [B:q] [line=n] [diff] [crc] [raw] [@t]` | the owners put out their next bit. `line`: through the line code, piece n. `diff`: the next pin gets the opposite. `crc`: a bit of the checksum. `raw`: no stuffing |
| `get [A:p] [B:q] [line=n] [last] [diff] [fold] [arb] [crc] [raw] [@t]` | read a bit: A's goes into `r0`, B's into `r1`, newest bit at the bottom. The owner takes the bit it drives itself (with `arb` it compares it with the wire), everybody else reads the wire. So name the side that sends: to hear A, write `get A:d`, on B too. `last`: the last piece of a bit, decode it. `fold`: add the bit to the checksum. `arb`: if I sent 1 and see 0, I have lost and only listen. `crc`: this is a checksum bit, it does not use up data (also good for a look at the wire that must not move anything). **Every `get` without `crc` moves the sending byte on to its next bit, on every chip.** So the sender needs it too: one `bit`, one `get`. A `get ... crc` still shifts `r0` or `r1`: report the byte before you read its parity bit |
| `choice O p v q [tmo] [idle] [@t]` | three things can happen: p goes to v (go on), q rises (skip one instruction), q falls (skip two instructions). O decides with the kind of the byte that it has loaded last: 0 or 1, 2, 3. [Example](#patterns) |
| `load O fifo [wait] [rev] [else=n] [sel=k]` | O takes the next byte from its host. `wait`: until there is one. Otherwise it sends `else`, with kind `sel`. The highest bit goes first; `rev` turns the byte around, so that the lowest goes first |
| `load O imm=n [sel=k]` | O sends this byte |
| `push source [tag=name] [rev] [check]` | report a byte with a label; the [rules](#rules) decide. Sources: `r0 r1` (low byte), `r0h r1h` (high byte), `imm=n`, `tc tch` (length of the last wait), `flags`. `check`: only ask the rules, report nothing |
| `jmp lab`, `loop l0 lab`, `jlast l0 lab` | jump; count down and jump until 0; jump only in the last round |
| `jif condition lab`, `jnot condition lab` | see below |
| `jr r0 mask value lab`, `jrn ...` | jump if the bits of the register under the mask are equal to value (`jrn`: are not). It sees the low 8 bits of the register |
| `drv O pin 0\|1\|z [solo] [@t]` | O sets the pin. Other roles advance without waiting. `z` releases the pin. `solo` disables relaying for this action. |
| `set reg value` | `l0 l1` loop counters (1 to 256), `crc`, `tmo`, `pre`, `k0`-`k3` (the four `.time` constants) |
| `sys ...` | one or more of the words below, all in one clock |

| `sys` | |
|---|---|
| `frame` | a new frame: back to the role the host has set, all flags of the last frame are cleared |
| `event` | start the timer again |
| `listen` | let go and only watch, until the next `sys frame` |
| `release`, `halt`, `alert` | let go of all wires; stop the program; call the host |
| `clr0`, `clr1` | `r0`, `r1` := 0 |
| `line` | line code and stuffing start from the beginning |
| `len0`, `len1`, `leno`, with `nibble` | loop counter `l1` := low byte (4 bits) of `r0`, `r1`, or the byte being sent. For frames that carry their length |
| `track=pin`, `untrack` | from now on every edge of this pin starts the timer again. If a `tick` is running, the edge ends it. The driver's own edges do not count for itself. This is how a receiver without a clock wire follows the sender |
| `fold0` | add the newest bit of `r0` to the checksum |
| `learn` | first `.time` constant := length of the last wait |

Conditions: `crcok` (the checksum register is 0), `lost` (arbitration), `lerr` (no valid line code), `eop` (both wires of a pair are low), `tmo`, `txne` (the host has sent something), `roleA`, `roleB`, `blocked` (a rule has stopped this frame), `due` (a stuff bit comes next), `sel0` (lowest bit of the kind), `x.pin` (level of the wire, a few clocks old, your own output too; in the middle: on A's side), `y.pin` (only in the middle: level on B's side), `long@time` (the last wait took this long or longer).

### Patterns

**A number with fewer than 8 bits.** Lowest bit first: `load A fifo wait rev`. Highest bit first: the host has to send it shifted up, because the chip starts at the top (3 bits: value << 5). `push r0` always reports 8 bits, so clear old ones with `sys clr0` before the first `get`.

**Several data wires, one clock.** Put the bits on the wires one after the other, long before the clock edge. A `get` after each `bit` moves the sender on. After the edge everybody reads the wires for real:

```
        bit A:d0
        get A:d0                ; only moves A on to its next bit
        bit A:d1
        edge A clk 1 @h         ; now both wires count
        sys clr0
        get A:d1
        get A:d0
```

A core has four wires, so this is a clock and at most three data wires.

**The length of a pulse is the bit.** `sys track=d`, then `tick @limit`: it ends at the next edge or after `limit`. `jif long@limit` tells which of the two happened, and `long@` with other times sorts the pulses:

```
        sys track=d
p:      tick @limit             ; an edge, or silence
        jif long@limit silent   ; no edge for so long: the frame is over
        jif long@half isone     ; the pulse that has just ended was a long one
```

Only a `tick` ends early. In Manchester code with `track`, write `tick @half` and then `bit`, not `bit ... @half`.

**The sender has to know its own next bit** (a 1 and a 0 look quite different): `bit A:d`, `get A:d`, `jr r0 1 1 isone`. A sender's `get` returns the bit that it drives itself.

**A parity bit** is a checksum of one bit. `fold` adds every bit to it, `bit ... crc` sends it, `crcok` says whether everything was right:

```asm
; Serial line with parity: start bit, 8 bits (lowest first), parity, stop bit
.param ODD = 0
.pins d
.idle1 d
.crc 1 1
.time bt = CLK / 115200
.tag data 0
.tag wrong 1
        edge A d 1
start:  load A fifo wait rev
        set crc CRCONES if ODD else 0
        edge A d 0              ; start bit
        set l0 8
        tick @bt
b:      bit A:d
        get A:d fold @bt/2
        tick @bt loop l0 b
        push r0 rev tag=data
        bit A:d crc             ; the parity bit
        get A:d crc fold @bt/2
        jif crcok ok
        push r0 tag=wrong
ok:     tick @bt
        edge A d 1              ; stop bit
        tick @bt
        jmp start
```

**Which field comes next?** There are no subroutines. Write the fields one after the other, or shift marks into the register that is not in use: `get B:d` moves `r1` by one bit.

**Frames of any length that end with a wire** (SPI: `cs` goes up). A's host sends the bytes and then an item with kind 2: `chip.send(0, 0x9F, (2, 0))` or `a=[0x9F, (2, 0)]`. The program loads the next item before it knows what it is:

```
        load A fifo wait        ; the next byte, or the end
        bit A:mosi B:miso
        sys event
        choice A sck 1 cs @h    ; kind 0: the clock rises. Kind 2: cs rises
        jmp more                ; the clock rose
        jmp done                ; cs rose (this line was reached by skipping one instruction)
```

**The end of a frame that has no end mark.** Use `.timeout` and `tmo` on the edge that waits for the next bit. The core lets go of all wires and starts again at the first line. This also helps after noise. Registers and loop counters keep their values, so begin with `sys clr0` and `set`.

**A break in the middle of a byte** (LIN, DMX): look at the stop bit with `jnot x.d label`.

## First lines of a program

| Line | Meaning |
|---|---|
| `.name Text` | name of the language |
| `.param NAME = value` | a setting. Change it when assembling: `basm.py my.bn NAME=5`. It is a whole number: 12.5 becomes 12, so write 125 and divide by 10 where you use it |
| `.pins a b c d` | up to four wires |
| `.idle1 a b` | wires that rest high. All others rest low |
| `.od a` | open drain: a 1 is made by letting go, and only counts when the wire is really high |
| `.stretch a` | an open-drain clock that both sides may hold low (I2C) |
| `.time n = expr`, `.pre expr`, `.timeout expr`, `.strict` | see [time](#time) |
| `.tag name number` | a label for reports and rules, 0 to 15 |
| `.line ...` | see [line codes](#line-codes) |
| `.crc width polynomial` | checksum, highest bit first. Bytes that go lowest bit first use `load ... rev` and `push ... rev`. `set crc CRCONES` starts with all ones |
| `.takeover` | middle: after a rule has stopped a frame, this core becomes the controller on the target's side and ends the transfer there |
| `.guard select clock ...` | Monitor transitions in all roles except controller A. List the select pin first. See [broken frames](#broken-frames). |
| `.need condition` | refuse to assemble otherwise, for example `.need CLK == 60000000` |
| `.if expr`, `.else`, `.endif` | leave lines out |

Expressions know `CLK` (chip clock in Hz), all parameters, `T_name` (value of a `.time`), `round max min rev8` and `x if condition else y`. Comments start with `;`.

## Line codes

A bit can be cut into up to four pieces, `line=0` to `line=3`. The table says which level each piece has. It has four hex digits: the first two for a bit after a 1, the last two for a bit after a 0; in each pair first the digit for a 1, then for a 0. In a digit, the lowest bit is piece 0. Example `0x1212`: a 1 is the digit 1, binary `0001`: piece 0 high, piece 1 low. A 0 is the digit 2, binary `0010`: piece 0 low, piece 1 high. The bit before makes no difference, so both halves are equal.

| Code | `.line` | Used by |
|---|---|---|
| plain | `table=0xF0F0` | UART, CAN |
| inverted | `table=0x0F0F` | |
| Manchester, 1 = high then low | `table=0x1212` | MIL-STD-1553, RC5 |
| Manchester, 1 = low then high | `table=0x2121` | DALI, RC6 |
| change at every 0 (NRZI) | `table=0x0F0F toggle` | USB |
| change at every bit, one more in the middle of a 1 | `table=0x3131 toggle` | S/PDIF, USB Power Delivery |
| change at every bit, one more in the middle of a 0 | `table=0x1313 toggle` | LonWorks, LocalTalk |

`toggle`: a 1 in the table means "change the level". `stuff=5`: after five equal bits an opposite one is put in and taken out again; with `ones` only after five ones. `lv=1`: the line starts high. `pb=1`: the bit before the first one counts as 1. `crcinv`: the checksum is sent inverted.

```asm
; Manchester code: one byte, highest bit first
.pins d
.line table=0x1212
.time half = CLK / 200000       ; 100 kbit/s
start:  sys frame line
        load A fifo wait
        edge A d 1 @half        ; a high piece as start mark
        tick @half
        set l0 8
b:      bit A:d line=0
        get A:d line=0 @half/2
        bit A:d line=1 @half
        tick @half
        get A:d line=1 last @half/2
        tick @half loop l0 b
        push r0
        edge A d 0              ; not `drv`: receivers must not take the last piece for a new start mark
        jmp start
```

## Rules

Each `push` checks the byte against up to four rules. A rule matches a label and a masked byte value. A matching deny rule rejects the byte. If the label has any enabled allow rules, at least one must match. The response depends on the core’s role.

- **Target** switches to listening until the frame ends. This enables address filtering.
- **Listener** marks the report as a rule violation.
- **Middle** isolates the two bus segments until the next `sys frame`. With `.takeover` the program can terminate the transfer on the target side.

Place `push ... check` before the receiver acts on the byte. For an I²C write, [the I²C program](../programs/i2c.bn) uses `jlast l0 aj` to check the value before forwarding the final clock edge. In ordinary SPI, that edge also completes the byte at the target. A rule can stop subsequent data, but a one-byte command such as `0x06` can still take effect. For SPI flash, the [dedicated gate](SPEC.md#9-the-gate) can suppress the eighth clock pulse.

## Broken frames

An inline filter and the target need to agree on frame boundaries. If a controller deselects the target partway through a byte, the target may restart at bit zero while the program still expects bit five. The filter would then decode different bytes from the target.

**Protocols with a select line.** Add `.guard cs sck` below `.pins`. The hardware checks for unexpected select and clock transitions, including selection with an active clock. In the middle role it also checks for data changes between the sampling edge and `get`. On a violation the relay isolates the segments and the program restarts. A guarded `sys frame` waits for select to return to its idle state on the receiving side.

1. Use `edge` or `choice` to observe each expected transition of `cs` and `sck`. Declare idle-high signals with `.idle1`.
2. Start each frame with `sys frame` and initialise any state left by an interrupted frame. For example, [dual SPI](../programs/spi_dual.bn) uses `set l1 2`.
3. On an invalid frame, branch to `sys frame` to stop relaying it.
4. Follow the device’s framing rules. For example, a Microwire memory ignores zeros before the start bit, so its program must do the same.

**Protocols without a select line.** Check for start and stop conditions at every clock, as in `i2c.bn`.

**Shift registers.** Devices such as the 74HC595, MAX7219 and TLC5620 retain the final bits before the latch pulse regardless of how many bits preceded them. Filtering can catch accidental errors here but cannot enforce a security boundary.

For a new program using `.guard`, add a case to [the malformed-frame tests](../test/t_break.py). See [what these tests measure](VERIFICATION.md#5-inline-filtering).

## Cores that work together

Every core has its own program and its own queues. Two ways to combine them:

1. **Same wires.** Two cores on the same pins: one is A, one listens, or two directions of a full-duplex line.
2. **Chain.** With `chain=True` a core's reports go into the send queue of the next core, without the host. The two low bits of the label's number become the kind of the byte.

A bridge from a slow serial line to a fast one:

```python
chip.load(0, program('uart', BAUD=115200), 'B', {'d': 0}, chain=True)      # hears on uio[0]
chip.load(1, program('uart', BAUD=1000000), 'A', {'d': 1})                 # repeats on uio[1]
chip.start(0, 1)
```

A transmitting core also reports its own bytes. Use `chip.write(1, core << 8 | 3, 0)` to disable unused reports. See `test/t_chain.py` for examples that connect I²C to a serial link and a serial link to an LED strip.

Cores that share no wires do not disturb each other. In the same test one chip speaks UART, SPI, I2C and 1-Wire at the same time, and a second chip answers in all four.

## Mistakes that are easy to make

1. At the start of a program use `edge A clk 0`, not `drv`. A wire without a resistor can rest at any level, and receivers would start on it.
2. On open-drain wires add `edge X p 1 keep` before the next falling edge. The wire rises slowly. Wait for the line to reach its high level before the next driver pulls it low. Otherwise the relay may detect a spurious edge.
3. Look at the stop bit before you wait for the next start bit.
4. Do not load one more byte in the last round of a loop. `jlast` jumps out earlier.
5. If the direction changes on a wire that is not open drain, release the first side with `drv A pin z`. The middle needs this to turn around. If that is not enough (B gives the wire back to A), `sys release` lets go on every chip.
6. If a wire carries no clock, let receivers look a little earlier than the sender sends. Everyone waits for `@t` on their own clock, so a slow receiver falls behind with every bit (see `two_wire_rz.bn`).
7. Write times with `CLK`, not as clock counts, and leave a margin for a clock that is 0.5 % off. If a program needs one exact clock, say so with `.need`.
8. A `load` that waits for the host stops the program, but not the timer. Put `sys event` behind it before you count a set-up time.
9. After `set pre` with a smaller value the timer can stand still for up to 256 clocks, until its divider comes round. `sys event` behind it starts both again.
10. `bit ... @t` makes *every* role wait for its own `t`. If the receivers measure the speed, only the sender may wait: `jnot roleA x`, `tick @t`, `x: bit ...`.
11. The kind of the last byte stays, also after `sys frame`. If `sel0` is asked before the next `load`, clear it with `load A imm=0`.
12. `jlast` is also true in the only round of a loop that runs once. It cannot mark "the first round".

## Testing a new language

1. Save the program as `programs/sensor.bn`. `python3 tools/basm.py programs/sensor.bn` lists the words or says what is wrong.
2. Add an entry to `test/languages.py`: name, program, how many microseconds to run, what everybody has to report, and what A and B send.

```python
L('sensor', 'sensor', 500, [('ask', 0x05), ('answer', 0x17), ('ask', 0x5B), ('answer', 0x2A)], a=[0x05, 0x5B], b=[0x17, 0x2A],
  title='Two-wire sensor', down=['clk'], rise=dict(dat=300))      # clk rests low, dat needs 300 ns to rise
```

3. `python3 test/run.py sensor` runs it with three chips on one bus and with five chips and a middle. `-c` lists the lines that never ran. `SEED=1` uses other clocks and start values, `REST=1` the other resting level. `MHZ=6` lets slow languages (under about 20 kbit/s) run ten times faster; programs with `.need CLK` are left out then. Every entry needs its own name.
4. All chips run the same program, so they can all be wrong in the same way. Add `sigrok=(...)` if sigrok knows the language, or write a small reader in `test/lang_readers.py` and pass it as `check=`. `python3 test/progmut.py` then shows whether it notices mistakes.

The words of a test entry `L(name, program, microseconds, want, a=, b=, ...)`:

| Word | Meaning |
|---|---|
| `a`, `b` | what the hosts of A and B send: a byte, `(kind, byte)`, or in A's list a pause in microseconds as a decimal number: `50.0` |
| `params`, `title`, `step` | settings of the program; name in the table; how often the test looks at the chips, in microseconds (slow languages: 100) |
| `down`, `rise` | wires that rest low; wires with a pull-up that rise slowly, `{wire: nanoseconds}` |
| `rules` | `{1: [('allow', 'addr', 0xA0, 0xFE)]}`: chip number (0 A, 1 B, 2 listener, 3 listener on the left, 4 middle), then label, value, mask |
| `alias`, `mute`, `ignore`, `quiet` | listener label mapping, role-specific omissions, labels excluded from comparison and chips without reports |
| `norm` | for measured times: `{label: (divide by, add)}` |
| `sigrok` | `('i2c:scl={scl}:sda={sda}', 'i2c', ['Start', ...])`: decoder with its settings and wires; which of its messages (`sigrok-cli -A`); what it must say. A list must fit exactly. A tuple only has to be contained in it. A function decides itself. `None` prints the messages and accepts everything: only for a first look. sigrok looks at every nanosecond: a frame of a slow language takes it 20 seconds or more, so keep the example short |
| `check` | your own reader: a function that gets the wires' edges |
| `nomiddle` | no test with a middle; say why |

The exact behaviour of every bit is in [SPEC.md](SPEC.md).
