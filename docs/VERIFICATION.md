# How it was tested

Nine layers. Each one can find mistakes that the one before cannot.

| Layer | Question | Result |
|---|---|---|
| 1. Chip against model | Does every clock do what the spec says? | 763 million clocks with 150,000 random programs, no difference ([report](results/model.txt)) |
| 2. Languages | Do complete chips understand each other? | 220 setups from 171 programs, alone and with a chip in the middle: all ok. All of them also run on the chip of version 1, which is older than 130 of the programs |
| 3. A look from outside | Is it really that language on the wire? | sigrok reads 109 of the 220 setups. Small readers check the others: 64 are our own, 60 setups have a judge who never saw the program |
| 4. Flash gate | Can a forbidden command get through, whatever the controller does? | no: proven for any signal on the three wires, spikes included, in steps of one delay cell. The finished layout keeps all 11 promises about delays that the proof needs |
| 5. Firewall in the middle | Does a forbidden byte arrive? | I2C: not to the target, in 360 random transfers. From the target it arrives, but nothing after it, in 360 random reads. SPI and its relatives: 16,796 attacks, none got through |
| 6. Planted bugs | Would the tests notice a bug? | 595 planted, 530 found at once. We looked at the other 65 by hand: 4 did not compile, 46 change nothing that matters, 1 is found by the proof, 14 showed that a test was too weak, and all 14 are found now |
| 7. Ethernet and guard | Do frames arrive, do forbidden frames never arrive, do only good programs start? | yes: 24,000 random and hostile frames at the firewall, none got through that should not, none was lost that should pass |
| 8. Two clocks | Does a signal from another clock enter without a synchroniser? | no: 37 places where two clocks meet, each one with a synchroniser or a reason |
| 9. Finished layout | Do the real gates do the same? | yes: no timing, routing or LVS error, precheck 10 of 10, the Tiny Tapeout test passes on the netlist, and so does the hostile controller with the delay of every wire |

Commands for all of them: [test/README.md](../test/README.md).

## 1. Chip against model

`model/model.hpp` is a second description of the cores in C++, written from the text of [SPEC.md](SPEC.md) by a separate AI agent that was told not to open the Verilog. **The model is only independent for the first version.** Later changes (settle rule, register 13, CRC step in SYS, output pins read through flip-flops, one rule for the end of a relayed STOP, late steps, chained cores, guarded pins) were added to both sides by the same hand. For these the other layers count more. `sim/cosim.cpp` makes random programs, random pins and random host accesses. After every clock it compares all pins, and in every core 51 registers and each item of both queues. Left out are only the registers that fetch the next instruction.

Where the two differed, the spec was unclear or one side was wrong. The answers are in section 10 of the spec.

## 2. Languages

`test/run.py` puts complete chips on a simulated board. They are only used through their pins, like the real chip.

- Every chip has its own clock. The clocks differ by up to 1 % and are not in phase. 12 setups use crystal-accurate clocks (50 ppm or less from the right value): servo, RC PPM and the distance sensor, because there the length of a pulse is the message, and nine that need it by their standard, such as Bluetooth, Mode S and ARINC 717.
- Every chip starts with random values in all registers and memories. `SEED=7` picks other start values, other clock errors (up to 0.5 % each way) and other phases. The final programs passed 5 such runs over all setups. The 12 runs before them found two bugs in programs (see the table below).
- Open-drain wires rise slowly (up to 10 us for DALI).
- Two chips that drive a wire against each other are an error ("wire fight").
- **One bus:** A, B and a listener. **Middle:** two separate buses, the fifth chip joins them, one listener on each side.
- All chips must report exactly the same bytes in the same order.

The table is in [LANGUAGES.md](LANGUAGES.md).

**After noise.** `test/noise.py` damages one transfer with 1 to 8 spikes at random places, waits, and repeats the transfer without spikes. Of the 220 setups, 130 were right again by themselves in all runs, at the first or the second try. 59 needed the host to start the cores again in at least one run. The other 31 say nothing here: even without spikes, the test cannot simply repeat their transfer. No setup stayed broken after a restart. [LANGUAGES.md](LANGUAGES.md) has the result for each setup.

## 3. A look from outside

If A and B run the same wrong program, they still understand each other. So where sigrok has a decoder, it has to read the wires too. How much this says depends on the decoder:

- 77 setups: a decoder that knows this language, plain UART, SPI and I2C included.
- 22 setups (MIDI, NMEA, smart cards, UPDI, ...): only the plain UART decoder. It checks every byte, but not the pauses and the order of a frame.
- 10 setups (LED chains, game controllers, ...): only the plain SPI decoder, the same.

For 16 of these 32 a reader (below) checks the frame as well.

[LANGUAGES.md](LANGUAGES.md) names the decoder for each setup. Nothing has been tested against real devices yet.

**Our own independent readers.** For the setups that sigrok cannot read, `test/lang_readers.py` has a small reader per language. It sees only the edges on the wires, takes its bit times and checksums from the published format, and knows nothing about our programs. The readers were written after the programs, and they found two mistakes that all chips had shared (Sony infrared and DCC, see the table of bugs). That is the reason why every language needs one.

**Are the tests blind?** `test/progmut.py` puts one mistake into a program (an edge the wrong way, reversed bit order, a doubled time, a wrong checksum formula) and gives the same wrong program to all chips. They still understand each other, so only the look from outside can notice. So far: 444 mistakes in all setups, 382 noticed. We looked at the other 62: 23 make a pause, a step or a waiting limit longer, which the languages allow. 4 are noticed by another setup of the same program. 35 change a level before or after the transfer, a byte that carries no meaning, the search for the start of a frame (it has slack), or a line that this setup does not reach.

**Judges who have not seen the program.** The last 64 setups (44 programs, all written after the chip was finished) went through a harder test. Four AI sessions wrote the programs. Four other sessions wrote the readers, `test/readers_*.py`. A judge got the name of the language and a recording of the wires, and had to find the published format alone. It never saw a program. If a recording did not fit, it had to report that, not bend the reader. 60 setups have such a judge, the other 4 are read by a sigrok decoder that knows the language.

At first look 48 of 58 setups were right. In the other 10 all our chips had agreed on a mistake:

| Language | What the judge found |
|---|---|
| EPC Gen2 RFID (2 setups) | the long start signal of the tag had 8 zeros and 4 ones, not 12 zeros |
| ISO 14443 card | uneven pulses of the subcarrier where one bit follows another |
| HCS08 debug port | an acknowledge after three commands that never get one |
| UPDI, TPI (2 setups) | the chip side answered after a wrong number of idle bits |
| SLE4442 memory card | the data wire was let go one clock too early |
| UNI/O memory | no rest of 600 us before another device is called, and short spikes when the wire changes hands |
| DisplayPort AUX | a refused write without the number of written bytes |
| SMPTE time code | a broken word where the tape turns round |

All are repaired, and the judges accept them now. A judge changed a rule only where a document says so. One allowance is ours: 60 ppm for Z-Wave, because the simulated board keeps the length of a clock in whole picoseconds. The readers also look at the wire behind the middle. There they found one more: a ZX Spectrum block ended 0.2 ms too early.

## 4. Flash gate

The gate stands between an SPI controller and a flash chip, and works on the controller's clock. The promise: **the flash never holds a complete command that is not allowed, and never an erase or write outside the allowed part.** Four checks, because each one leaves something out.

**Polite tests.** `test/t_gate.py`: 14,000 random frames with a model of a flash chip, random rules, up to 50 MHz. What counts is what the flash did. The gate of version 1 passed this test, and was not safe.

**Proof.** `formal/gate.v` has no polite controller. In every step (one step is the delay of one delay cell) the solver may change `cs_n`, `sck` and `mosi` as it likes, spikes included. It may also choose the rules. The flash in the model reads every clock pulse that comes out of the gate, however short. A bit that has been steady for less than 6 steps before the pulse may be read either way. `formal/run.sh` runs:

| Task | What it says, for any length of time | Result |
|---|---|---|
| `command` | the flash never holds a forbidden command | proven |
| `flash` | the flash holds exactly the bits of the pulses that came out of the gate | proven |
| `count` | the gate has counted the same pulses and bits | proven |
| `match`, `hit`, `address` | a command with a forbidden address never gets its 16th pulse | proven |
| `join` | `flash` and `address` together: the flash never holds an erase or write at a forbidden address | proven |
| `same` | the decision logic as it is built equals the one in the proofs | proven |
| `cover` | an allowed command and an allowed erase do get through | shown |

All but the last three are proven three times: with counters that are 2, 3 and 4 delay cells late. The 21 proofs together take 15 minutes on a laptop, and they run on GitHub ([formal.yaml](../.github/workflows/formal.yaml)). Results: [proofs.txt](results/proofs.txt).

The proof does not know real delays. It relies on eleven promises about them, for example "the latch is closed two cells after the clock edge". `tools/gate_sta.py` measures these eleven in the finished layout, in three corners: all eleven hold, the tightest with 13 % to spare ([gate_delays.txt](results/gate_delays.txt)).

**Is the proof blind?** `formal/broken.py` takes one protection out of the gate at a time. Then the proof has to fail. 17 of 17 planted mistakes are found. Two more parts of the gate are spare: the proof also passes without them. They are there for things that the proof does not model, for example a latch that needs long to decide.

**Hostile controller.** `sim/tb_gate.v` is the same attack in a normal simulation with real delays: spikes, late data, short pauses, a clock right after `cs_n`. It runs on the RTL with a fixed delay per cell, and on the finished layout with the delays of every wire.

| | Frames | Broken into |
|---|---|---|
| gate of version 1, RTL | 6,000 | 100 times |
| gate now, RTL | 24,000 | 0 |
| gate now, finished layout, slow, typical and fast corner | 2,400 | 0 |

Legal frames between the hostile ones have to arrive unchanged. They did: 273 in the finished layout, none changed.

**What this does not cover:** a flash that reacts to pulses which are too short to leave the output pad, a flash that needs its data more than 6 delay cells before the clock (in the simulation 2 ns are safe and 2.5 ns are not), and commands that are allowed but should not be. [SPEC.md](SPEC.md) lists commands that must never be on the list.

## 5. Firewall in the middle

`test/t_firewall.py` has its own strict I2C reader on the target's side of the middle. For every forbidden transfer the target gets at most 7 correct bits, then one wrong bit, then a proper STOP (after a byte that ends in 0 there is a START before the STOP). A forbidden byte that comes *from* the target has already reached the controller when it is judged, but nothing after it does. The target gets "no acknowledge" and a STOP, so it lets go of the wires. All times fit 400 kHz parts.

For the languages with a select wire (SPI in all modes, 3-wire and dual SPI, DS1302, Microwire, 9-bit displays) `test/t_break.py` plays a hostile controller: it ends frames inside a byte, moves the data late, makes select pulses that are too short, starts with the clock active, and sends extra bits. The judge is a model of the target. Before the fix, 152 of 202 attacks on SPI mode 0 put a forbidden byte into the target. Now: 16,796 attacks on nine setups with four random seeds, none got through, and all allowed frames in between arrived whole.

The other languages have a weaker test: `test/block.py` forbids single bytes in polite transfers. 434 cases in all 220 setups:

| What the far side sees | Cases |
|---|---|
| never gets the forbidden byte | 44 |
| gets the byte, but nothing after it in this frame | 245 |
| gets the byte and what follows, because every byte is a frame of its own or the frame was over | 145 |

So in most languages a rule means "stop here", and only in some "not even this byte". Then the rule goes away, and the same transfer has to work again: 277 times it did at once, 29 times at the second try, and 128 times (73 setups) the host had to start the cores again first.

Where both sides drive the same wire hard (SWD, C2, EnDat, SD card, TPI), the two can push against each other for a moment after a block: it happened in at least 8 of the 434 cases. Such wires need a series resistor when the middle has rules.

## 6. Planted bugs

`test/mutants.py` changes one operator or one constant in a copy of the Verilog and runs the tests. The first two runs planted 210 bugs; 2 did not compile. 181 were found. We went through the other 27 by hand:

- 23 change nothing that can be seen from outside, for example a reset value that is always overwritten before it is used.
- 3 were in long bursts on the host port. `test/t_host.py` was written because of them.
- 1 was a wrong entry in the gate log after power-up. The simulator did not make a real reset edge. It does now, and starts all registers with random values.

All 4 are now found.

Three more runs came with the Ethernet part and the guard: 192 bugs, 173 found. Of the other 19:

- 7 are start values that nobody can see, 6 change nothing that matters (one makes the 10 Mbit receiver a little worse with noise).
- 6 were blind spots in the tests. Five tests are harder now, and bugs in the shared memory path are also tried with the Ethernet tests. All 6 are found now.

The logic that watches the select and clock wires got 115 bugs of its own, one in every place that can be changed: 113 found. One is a start value that is always overwritten. The other one needs a longer comparison with the model than this test makes (4,000 random programs instead of 400); layer 1 runs 150,000.

The last run was on the final chip: 78 bugs, 63 found. Of the other 15:

- 2 did not compile, 4 are start values that are always overwritten, 2 change nothing that matters.
- 3 weaken the two spare parts of the gate (section 4), and 1 takes away a check whose loss the proof notices.
- 3 were blind spots. Nobody checked that the gate's log is true while a hostile controller is at work, and nobody let a network frame arrive in a program at the very clock at which this program is started. The hostile controller now compares each log entry with what the flash holds, and the new test `race` tries every distance between the frame and the start, clock by clock. All 3 are found now; the chip was right.

## 7. Ethernet, its firewall and the guard

`sim/eth.cpp` works on the complete chip through its pins. The network chips, the cable, the checksum and the rules are written a second time in the test, and only what arrives on the wire counts.

| Test | What it does |
|---|---|
| `rmii_tx`, `rmii_rx`, `duplex` | 100 Mbit/s with a model of a PHY chip: carrier that starts at any time and toggles at the end, short preambles, wrong checksums, a memory that runs full |
| `man_tx`, `man_rx` | 10 Mbit/s: every edge of the sender is measured. The receiver gets lines with a wrong clock (both sides 100 ppm off), crossed wires, and every edge moved by up to 13.5 ns |
| `firewall` | random rules and frames in both directions at the same time; the test decides by itself which frames may arrive |
| `tricks` | a sender that tries to fool the firewall: broken preambles, frame starts at shifted places, frames hidden in frames |
| `race` | a frame is written into a checked program while the host starts it, at 140 distances, one clock apart. Either the program runs unchanged, or the start is refused |
| `guard` | random programs, damaged checksums, writes during and after the check. The rules for a sound program are written a second time in the test |
| `regs` | every register, the interrupt, counters at their end, a send whose memory is taken away, reset |

`test/t_late.py` tests the `!` mark on each instruction: in time, exactly on time, one clock late.

How much noise the 10 Mbit receiver takes, measured with 900 frames each: up to 13.5 ns none lost, 15 ns 1, 16 ns 10, 17 ns 53, 18 ns 240. No wrong frame was ever accepted as a right one.

With every time in every program marked `!`, 47 of the 53 setups of version 1 still run in all roles. The other six wait for the host or for a slow device in the middle of a frame.

## 8. Two clocks

The flash gate runs on the SPI controller's clock, the rest of the chip on its own. `tools/cdc.py` reads the netlist after synthesis and lists every flip-flop that gets data from another clock or directly from a pin. Into the main clock there are only the first flip-flops of synchronisers, and the gate log, whose data stands still until its handshake is over. Into the gate there are only its own pins and settings that the host must not change while the gate is in use.

## Bugs that the tests found

| Found by | Bug | Fix |
|---|---|---|
| Languages, middle | On slow open-drain wires the middle took its own old low level for a new edge (DALI, DHT22, 1-Wire) | "settle rule" in the chip: an edge only counts once the wire followed the last change |
| Host tests | A record that arrived during a read was thrown away unseen | the word carries a valid bit, only a seen record is removed |
| Model comparison | Two instructions for the same pin in one step were not defined | defined in the spec |
| Languages, fast buses | The host port was too slow for a full-speed bus | two records per word |
| Firewall review | A forbidden I2C byte that ends in 0 still arrived with all 8 bits, only without its acknowledge clock | the last bit is now always inverted |
| Gate review | A full gate log dropped entries silently | a "some are missing" bit |
| Layout timing | The host could read the output pins directly, and the gate puts the flash clock on them: two clocks met without a synchroniser. The comparison with the model had left out this one register | two flip-flops; the register is compared now |
| Model comparison, 1 in 40 million clocks | The spec did not say if the middle keeps copying a pin that it drives itself at the end of a relayed STOP | defined in the spec. The chip was right, the model was changed |
| Random start values | MIL-STD-1553: the program ran off its end into empty memory | a jump; the assembler now refuses such programs |
| Random clocks | Wiegand: a receiver with a slow clock fell behind a little with every bit | receivers look earlier than the sender sends |
| Random clocks, sigrok | 1-Wire: the reset pulse was 479 us with a fast clock, 480 are required | 500 us |
| Languages, no pause between two transfers | I2C in the middle: a START soon after a STOP was missed, because the middle is about 2 us behind. The target then took the address for data | the middle makes its own pause before it looks for the next START. Works from 1.27 us of bus pause; I2C at 400 kHz requires 1.3 us |
| Proof, layout | The flash gate could be fooled in seven ways, see [the design story](WRITEUP.md#7-the-gate-or-what-a-proof-is-good-for) | one latch in front of gate and flash, checks for spikes and late data, the gate watches the flash's own clock wire |
| Layout | The clock tree tool put 250 delay buffers into the gate to make its clocks equal | the gate's clock tree is built by hand and hidden from the tool |
| The manual's own test | An example in the manual: a receiver with a fast clock took the last piece of a byte for a new start | `edge` instead of `drv` |
| Planted bugs, Ethernet | Places where the tests were blind: gap between frames, programs with the unused loop value 3, a write during a guard check in a long program, steps that wait before a strict edge, a 10 Mbit frame whose first bits are garbled, frames over 2047 bytes | the tests are harder now; the chip was right |
| Layout timing | The flip-flops that sample Ethernet at the falling clock edge had only half a clock to leave reset | they need no reset, so they have none now |
| Final timing check | One pin carries the flash's data and Ethernet data. The layout tool put a delay for Ethernet in front of both, so the flash data came 0.23 ns too late. A limit of our own had hidden this way from the tool until the last check | each part has its own buffer right at the pin, and the tool now gets a limit for this way |
| Independent readers | Sony infrared: a 0 lasted as long as a 1 (1.8 ms instead of 1.2 ms). Our own receivers accepted it, a television would not | the next burst now starts 0.6 ms after the end of the last one |
| Independent readers | DCC: the end bit of a packet ran into the next packet (116 us high instead of 58), and the track went silent between packets | the sender sends ones until the host has a packet |
| Mistakes in programs, on purpose | HDQ, ADB, SWIM, C2 and Game Boy were tested with bytes that read the same backwards (0x5A, 0xC3, 0x7E): a wrong bit order would not have been seen. PS/2 commands from the computer, USB packets that end with a stuff bit, and the smart card's guard time were not tested at all | other bytes, two new setups, a new reader; the programs were right |
| Hostile controller, languages with a select wire | SPI in the middle: a controller that ended a frame inside a byte put the middle and the target out of step, and forbidden bytes arrived. 152 of 202 such attacks got through in mode 0 | the cores have "guarded pins" now: a move of the select or clock wire that the program does not expect cuts the bus and starts the program again |
| Hostile controller | SPI in the middle: data that moved one clock after the clock edge was read as the old value by the middle and as the new value by the target | a bit that moves between the edge and the read counts as a broken frame |
| Hostile controller | Microwire: a memory ignores zeros before the start bit, our program counted them. Dual SPI: a broken mode byte or an unknown command left the middle in the mode without commands | the programs do what the memories do |
| Tests after noise | LIN: when nobody answered, or a break came inside a frame, the program waited for the rest of the old frame | a timeout, and a missing stop bit now counts as a break |
| Clock crossing check | The gate's log could get a false "bad timing" entry: two signals of the other clock change together, and the logic between them can make a spike of up to 0.1 ns | only two equal samples in a row count |
| Timing check of the finished layout | Two promises that the proof of the flash gate needs were broken: a bit was judged after 1.65 ns, the proof allows 1.08 ns (typical corner), and the new counters after 4.53 ns, allowed 2.88 ns | the decision is prepared for both values of the last bit, and one hand-placed switch picks it |
| The same tests on Linux, at GitHub | A test was right, but its program never ended. Our simulated circuit board used memory that was already given back, only at the very end. No result was wrong | one line in `sim/bsim.cpp`. A memory checker finds nothing more in nine tests |
| Blocking test | I2C in the middle: after a forbidden byte from the target, the target held the data wire low for ever, and the bus was dead | the middle ends this transfer properly too: no acknowledge, then STOP |
| Netlist test, before the official build | The official build tests the netlist without any delay. The gate looks at its clock through delay cells, sees pulses without length there, and closes | not a fault of the chip; in the test the delay cell has its 0.35 ns now (`tools/slowcells.py`) |
| Tests at 80 MHz | The assembler cut off a value that did not fit into the timer's divider (HDMI CEC) | it refuses now |

## Known limits

- **SPI in the middle** can stop a transfer only after a complete byte, so a command of a single byte (06, "write enable") gets through. For flash chips use the gate; it acts before the 8th clock.
- **Shift registers** (74HC595, MAX7219, TLC5620) in the middle: they keep the last bits before the latch pulse, however many came. A rule protects against mistakes there, not against an attacker.
- **After noise** most languages find back by themselves. Some need the host to start the cores again, [LANGUAGES.md](LANGUAGES.md) says which.
- **The gate** understands commands on one data wire. Commands that switch the flash to 2 or 4 wires, or to 4-byte addresses, must not be in the allow list.
- **CAN:** no active error frames. Frames with a length code above 8 count as 8 bytes.
- **USB and HDLC:** the packet CRC is not checked on the chip. The host does it. USB full speed works at a chip clock of exactly 60 MHz. There, one bit per packet is one clock (17 ns) too long, and a chip in the middle can add one more. USB receivers have to accept 18.5 ns, so our sender behind our middle chip can be outside the standard. The bits still arrive right between our chips, but sigrok reads some packets wrong then.
- **CAN FD:** 11-bit identifiers, up to 16 data bytes.
- **FlexRay:** at 10 Mbit/s the host port is fast enough for frames with 2 data bytes in a row.
- **SpaceWire:** one direction. A link needs two cores.
- **AES3, S/PDIF:** the chip needs an audio clock, for example 61.44 MHz.
- **Profibus:** the host makes and checks the frame checksum, there is no time for the sum at 1.5 Mbit/s.
- **J1708, J1850 PWM:** the arbitration is written, but was never tested with two senders at the same time.
- **Slow languages** (time signals, pagers, Baudot, SDI-12, OpenTherm, ISO 9141) are tested faster than in real life, because hours of wire time cannot be simulated. The table says so. Pager, magnetic stripe, animal tag, EM4100, IRIG-B, Baudot, SDI-12, OpenTherm and ISO 9141 also passed one run at their real speed, on one bus. DCF77 (a minute per message) and Morse did not get one.
- **SD card:** command line only, no 136-bit answers.
- **I2C:** 7-bit addresses. sigrok's decoder does not show a STOP in the middle of a byte, so blocked transfers are judged by our own reader.
- **Ethernet:** no collision detection, so use full-duplex links. The host adds the padding up to 60 bytes. The firewall reads the first 59 bytes of a frame; a rule cannot look deeper. It stops a frame by cutting it off, so the network card behind it counts an error.
- **Ethernet pins before setup:** `tx_en` is high until the Ethernet mode is set, because this pin is the flash's cs_n otherwise. Keep the PHY in reset until then.
- **Guard:** it finds damaged or wrongly built programs. It is not a signature.
- **The 44 newest languages** name their limits in the first lines of each program: what the host has to compute, and which part of the format is missing. Six of their setups have times that only fit 60 MHz.
- **Report queue:** 16 entries per core. If the host is too slow, a flag says that entries are missing.

## Speed at 60 MHz

Measured between complete chips with different clocks.

| Language | A and B on one bus | With the chip in the middle |
|---|---|---|
| UART | 12 Mbit/s | 12 Mbit/s |
| I2C | 3.75 MHz (fastest tried) | 2.5 MHz |
| SPI mode 0, chip as target | 4.3 MHz | 2.5 MHz |
| SWD, chip as target | 7.5 MHz | 3.75 MHz |
| Flash gate | not used | 50 MHz in simulation and in the timing analysis of the layout (slow corner, 0.6 ns to spare, if mosi is steady 2 ns before the rising clock edge) |

The layout is made for 80 MHz. `MHZ=80 python3 test/run.py` runs the languages with all chips at 80 MHz: 152 of the first 156 setups ok. The other 4 (AES3, MIL-STD-1553, USB full speed) only run at a clock that fits their bit time.

The gate adds 3.4 ns to the flash clock and 1.5 ns to the data coming back in the typical corner (5.3 and 2.4 ns in the slow one), without the delay of the Tiny Tapeout pads and multiplexer. A fast controller has to sample the answer later by this time. In version 1 it was about half as much: the six delay cells in the clock are the price of the proof.

## 9. Finished layout

The reports are in [results](results): timing in three corners, all numbers of the layout tool, and the delays of the gate.

LibreLane 3.1.0, SG13CMOS5L, 8x4 tiles, made for 80 MHz. Three corners: slow (1.08 V, 125 C), typical, fast (1.32 V, -40 C).

The numbers are from Tiny Tapeout's own flow on our computer (67 minutes). [GitHub's official build](../../../actions/runs/52084445900) passed all its jobs and gave the same layout numbers: the same count of every cell type and the same clock limits to four decimals (81.86 MHz in the slow corner). Its precheck passed, and so did 7 of 7 tests on its netlist.

| | |
|---|---|
| Standard cells | 46,021, plus 4 SRAMs of 256 x 32 bit |
| Area used | 75 % of the core area, SRAMs included |
| Setup, worst corner | 0.28 ns to spare between registers |
| Hold, worst corner | 0.08 ns to spare, after 0.25 ns safety for clock uncertainty |
| Routing errors, LVS errors, antenna errors | 0, 0, 0 |
| Power | Reaches all 174,814 supply pins of the cells and all 4 SRAMs, and the two supplies touch nowhere (`tools/power_check.py`). The layout tool itself counts 424 "power grid violations": it counts before the step that puts the power stripes over the SRAMs. The same check on that earlier layout finds the SRAMs without power, as it should |
| Overlaps | Magic counts 190 "illegal overlaps". All lie inside the four SRAMs, where the added power stripes cross them ([overlaps.txt](results/overlaps.txt), `tools/overlaps.py`) |
| Errors that do not stop the build | the 424 and the 190 above: `ERROR_ON_PDN_VIOLATIONS` and `ERROR_ON_ILLEGAL_OVERLAPS` are off in `src/config.json`. Magic's DRC is off too, the precheck uses KLayout's |
| Tiny Tapeout precheck | 10 of 10 checks pass, KLayout DRC included |
| Slow edges | 28 pins are over the tool's limit of 0.75 ns, the worst is the flash clock output with 1.4 ns. The timing numbers above include them |
| Estimated power | 33 mW at 80 MHz (tool default activity) |

