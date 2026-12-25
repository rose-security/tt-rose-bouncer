# Writing a program

One text file describes one language. The same file runs as sender, receiver, listener and middle. The rule to remember:

> **Name who does it, not what this chip does.** "A pulls the clock low" is true on every chip on the bus.

## A first example

The heart of SPI mode 0 (`programs/spi.bn`), shortened:

```
.pins cs sck mosi miso
.tag mosi 0
.tag miso 1
        load A fifo wait            ; A: next byte from the host. Everybody else: no waiting
        edge A cs 0 @8
b:      bit A:mosi B:miso           ; both owners put out their next bit
        edge A sck 1 @8             ; A: clock up, 8 clocks after the last event. Others: wait for it
        get A:mosi B:miso           ; everybody samples both wires
        edge A sck 0 @8 loop l0 b
        push r0 tag=mosi            ; report the byte. The rules look at it here
        push r1 tag=miso
```

## Time

The timer restarts at every *event* (an edge, a finished `tick`). `@8` means "8 clocks after the last event". So small delays do not add up.

- `@12` clocks (up to 255), or `@name` for a longer time from `.time name = expression` (four of them). `/2 /4 /8` works on names.
- `.pre CLK/1000000-1` makes the timer count microseconds.
- `.timeout n` limits the waiting time of steps marked `tmo`.

## Instructions

| Instruction | What it does |
|---|---|
| `edge O pin v [rdy tmo keep loop l0 lab] @t` | O drives the pin to v, everybody else waits until it gets there |
| `tick [keep] @t` | wait. With `keep` the timer is not restarted |
| `bit A:p B:q [line= diff crc raw] @t` | the owners put out their next bit |
| `get A:p B:q [line= last fold arb crc] @t` | sample: A's bit goes to r0, B's to r1. `fold` adds it to the CRC, `arb` watches for a lost arbitration |
| `choice O p v q @t` | "p goes to v, or q changes first": three ways to go on (I2C: next bit, STOP, repeated START) |
| `load O fifo\|imm= [wait rev else= sel=]` | next byte to send |
| `push r0\|r1\|imm=\|tc\|... tag= [rev check]` | report a byte with a label; the rules decide |
| `jmp`, `loop`, `jlast`, `jif cond`, `jnot cond`, `jr r0 mask value` | jumps |
| `drv O pin 0\|1\|z [solo] @t` | set a pin without waiting for the edge |
| `set reg value`, `sys ...` | registers, start of a frame, tracking, listening, halt |

`O` is `A`, `B` or `ANY`. Conditions: `crcok lost lerr eop tmo txne roleA roleB blocked due sel0 x.pin y.pin long@time`.

## Rules

`push` compares the byte with the core's four rules (tag, mask, value, allow or deny). If it is not allowed:

- **target:** it becomes a listener until the frame ends. This is the address filter.
- **listener:** the report is marked.
- **middle:** both sides are cut apart. With `.takeover` the program then ends the transfer on the target's side in the proper way.

## Mistakes that are easy to make

1. At the start of a program use `edge A clk 0`, not `drv`. Otherwise receivers can start on a floating wire.
2. On open-drain wires add `edge X p 1 keep` before the next falling edge. The wire rises slowly.
3. Look at the stop bit before you wait for the next start bit.
4. Do not load one more byte in the last round of a loop. `jlast` jumps out earlier.
5. If the direction changes, release the first side with `drv A pin z`. The middle needs this to turn around.
6. If a wire carries no clock, let receivers look a little earlier than the sender sends. Everyone waits for `@t` on their own clock, so a slow receiver falls behind with every bit (see `two_wire_rz.bn`).
7. Write times with `CLK`, not as clock counts, and leave a margin for a clock that is 0.5 % off. If a program needs one exact clock, say so: `.need CLK == 60000000`.

## Trying it

```
python3 tools/basm.py programs/my.bn          # translate and list
python3 test/run.py my                        # after adding an entry to test/languages.py
```

The exact behaviour of every bit is in [SPEC.md](SPEC.md).
