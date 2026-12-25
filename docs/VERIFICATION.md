# How it was tested

Seven layers. Each one can find mistakes that the one before cannot.

| Layer | Question | Result |
|---|---|---|
| 1. Chip against model | Does every clock do what the spec says? | 609 million clocks with random programs, no difference |
| 2. Languages | Do complete chips understand each other? | 53 setups, alone and with a chip in the middle: all ok |
| 3. Other people's decoder | Is it really that language on the wire? | sigrok reads 37 of the 53 setups correctly |
| 4. Firewall and flash gate | Does anything forbidden get through? | no: 360 random I2C transfers, 14,000 random flash frames |
| 5. Planted bugs | Would the tests notice a bug? | 208 bugs: 181 found, 4 test gaps found and closed, 23 without any effect |
| 6. Two clocks | Does a signal from another clock enter without a synchroniser? | 26 crossings, all in order |
| 7. Finished layout | Do the real gates do the same? | yes: the Tiny Tapeout test passes on the netlist of the final layout |

Commands for all of them: [test/README.md](../test/README.md).

## 1. Chip against model

`model/model.hpp` is a second description of the cores in C++, written from the text of [SPEC.md](SPEC.md) by a separate AI agent that was told not to open the Verilog. Later changes (settle rule, register 13, CRC step in SYS, output pins read through flip-flops, one rule for the end of a relayed STOP) were added to both sides by the same hand. `sim/cosim.cpp` makes random programs, random pins and random host accesses. After every clock it compares all registers, pins and queues of all four cores.

Where the two differed, the spec was unclear or one side was wrong. The answers are in section 10 of the spec.

## 2. Languages

`test/run.py` puts complete chips on a simulated board. They are only used through their pins, like the real chip.

- Every chip has its own clock. The clocks differ by up to 1 % and are not in phase. Only the servo test uses crystal-accurate clocks, because there the length of the pulse is the message.
- Every chip starts with random values in all registers and memories. `SEED=7` picks other start values, other clock errors (up to 0.5 % each way) and other phases. The final programs passed 5 such runs over all setups. The 12 runs before them found two bugs in programs (see the table below).
- Open-drain wires rise slowly (up to 10 us for DALI).
- Two chips that drive a wire against each other are an error ("wire fight").
- **One bus:** A, B and a listener. **Middle:** two separate buses, the fifth chip joins them, one listener on each side.
- All chips must report exactly the same bytes in the same order.

The table is in [LANGUAGES.md](LANGUAGES.md).

## 3. Other people's decoder

If A and B run the same wrong program, they still understand each other. So where sigrok has a decoder, it has to read the wires too. For the 16 setups without one, the only check is our own reading of the protocol. They are marked in the table. Nothing has been tested against real devices yet.

## 4. Firewall and flash gate

`test/t_firewall.py` has its own strict I2C reader on the target's side of the middle. For every forbidden transfer the target gets at most 7 correct bits, then one wrong bit, then a proper STOP (after a byte that ends in 0 there is a START before the STOP). All times fit 400 kHz parts.

`test/t_gate.py` has a model of an SPI flash chip. Commands, addresses, frame lengths, rules and speeds are random, up to 50 MHz. What counts is what the flash did.

## 5. Planted bugs

`test/mutants.py` changes one operator or one constant in a copy of the Verilog and runs the tests. Two runs planted 210 bugs; 2 did not compile. 181 were found. I went through the other 27 by hand:

- 23 change nothing that can be seen from outside, for example a reset value that is always overwritten before it is used.
- 3 were in long bursts on the host port. `test/t_host.py` was written because of them.
- 1 was a wrong entry in the gate log after power-up. The simulator did not make a real reset edge. It does now, and starts all registers with random values.

All 4 are now found.

## 6. Two clocks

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
| Tests at 80 MHz | The assembler cut off a value that did not fit into the timer's divider (HDMI CEC) | it refuses now |

## Known limits

- **SPI in the middle** can stop a transfer only after a complete byte. For flash chips use the gate; it acts before the 8th clock.
- **The gate** understands commands on one data wire. Commands that switch the flash to 2 or 4 wires, or to 4-byte addresses, must not be in the allow list.
- **CAN:** no active error frames. Frames with a length code above 8 count as 8 bytes.
- **USB and HDLC:** the packet CRC is not checked on the chip. The host does it. USB is low speed only.
- **SD card:** command line only, no 136-bit answers.
- **I2C:** 7-bit addresses. sigrok's decoder does not show a STOP in the middle of a byte, so blocked transfers are judged by our own reader.
- **Report queue:** 16 entries per core. If the host is too slow, a flag says that entries are missing.

## Speed at 60 MHz

Measured between complete chips with different clocks.

| Language | A and B on one bus | With the chip in the middle |
|---|---|---|
| UART | 12 Mbit/s | 12 Mbit/s |
| I2C | 3.75 MHz (fastest tried) | 2.5 MHz |
| SPI mode 0, chip as target | 4.3 MHz | 2.5 MHz |
| SWD, chip as target | 7.5 MHz | 3.75 MHz |
| Flash gate | not used | 50 MHz in simulation and in the timing analysis of the layout (slow corner, 0.2 ns to spare, if the controller moves mosi at most 6 ns after the falling clock edge) |

The layout is made for 80 MHz. `MHZ=80 python3 test/run.py` runs the languages with all chips at 80 MHz: 52 of 53 setups pass. MIL-STD-1553 has its times in clock counts for 60 MHz, and the assembler refuses it at any other speed.

The gate adds about 1.8 ns to the flash clock and 1.5 ns to the data coming back (slow corner, without the delay of the Tiny Tapeout pads and multiplexer). A fast controller has to allow for that when it reads.

## Layout

LibreLane 3.1.0, SG13CMOS5L, 8x4 tiles, made for 80 MHz. Three corners: slow (1.08 V, 125 C), typical, fast (1.32 V, -40 C).

| | |
|---|---|
| Standard cells | 37,752, plus 4 SRAMs of 256 x 32 bit |
| Area used | 65 % of the core area, SRAMs included |
| Setup, worst corner | 0.57 ns to spare |
| Hold, worst corner | 0.06 ns to spare, after 0.25 ns safety for clock uncertainty |
| Routing errors, LVS errors, antenna errors | 0, 0, 0 |
| Tiny Tapeout precheck | 10 of 10 checks pass, KLayout DRC included |
| Slow edges | 13 pins are over the tool's limit of 0.75 ns, the worst is the flash clock output with 1.5 ns. The timing numbers above include them |
| Estimated power | 28 mW at 80 MHz (tool default activity) |

