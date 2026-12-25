![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Bouncer

**A chip that speaks many wire languages, and stands in the middle of a bus to stop what is not allowed.**

**Why it is different.** Most protocol chips talk on a bus. Bouncer also guards it. We searched 300 public entries of this competition and put the closest one on the same test bench ([how, and where others are ahead](docs/COMPARISON.md)):

| | Bouncer | Closest entry we found |
|---|---|---|
| Firewall for a flash chip | **50 MHz** | PinV: 0.083 MHz in the same test, so Bouncer is about 600 times faster |
| Proof that no forbidden command gets through | **for every waveform**, spikes included | none found |
| Ethernet firewall | **100 Mbit/s**, both directions | none found |
| Languages | 156 setups, **all of them also from the middle of the bus** | Loom has more protocols. duet-asic can also stand in the middle, with 20 of its 22 |
| On a real FPGA board | not yet | tt-polyglot: 20 of 20 jobs |

Made for the Jane Street x Tiny Tapeout Protocol Emulator competition. 8x4 tiles, IHP 130 nm.

![Block diagram](docs/bouncer.svg)

## What it can do

1. **One program, four roles.** A language is written once. The same program sends, answers, listens, or sits in the middle of the wire. Every instruction names who acts ("A pulls the clock low"), so each chip knows whether to do it, wait for it, or pass it on.
2. **It can say no.** In the middle, every byte is checked against rules. A forbidden I2C byte never reaches the target complete, and the transfer still ends properly on both sides. On SPI and its relatives the hardware also stops a controller that breaks off frames to get past the rules.
3. **An Ethernet firewall at full speed.** 100 Mbit/s in both directions, 100 ns delay. A forbidden frame is cut off before it is 64 bytes long, so every network card throws it away. The chip also sends and receives frames itself, at 100 Mbit/s (RMII) and at 10 Mbit/s (10BASE-T, no PHY chip).
4. **A gate for fast flash chips, with a proof.** It works on the SPI controller's own clock, up to 50 MHz in simulation and in the layout's timing analysis. A forbidden command, for example "erase all", loses its 8th clock pulse, so the flash ignores it. This is proven for every waveform on the three wires, spikes included. The layout is then measured against the delays that the proof assumes.
5. **It refuses to be wrong.** When the guard is on, a core only starts a program whose checksum and shape are right. A step marked `!` never starts late: the core lets go of the wires instead.
6. **156 tested setups from 127 programs**, from UART and I2C to CAN FD, USB, SD card commands, MIL-STD-1553 and smart cards. All of them also run with the chip in the middle. In a [blind trial](docs/TRIAL.md) five AI sessions that had never seen the chip each taught it a new language from the manual. All five work.

## Numbers

| | |
|---|---|
| Cores | 4, each with 256 x 32 bit SRAM |
| Clock | 60 MHz used in the tests (50 MHz for 100 Mbit Ethernet), layout made for 80 MHz |
| Layout | 46,021 standard cells and 4 SRAMs, 75 % of the core area. 80 MHz with no violation in three corners, no routing, LVS or antenna error, precheck 10 of 10 |
| Languages | 156 setups, 92 of them also read by sigrok ([table](docs/LANGUAGES.md)) |
| Chip against model | 761 million clocks with 150,000 random programs, no difference |
| Ethernet | 24,000 random and hostile frames at the firewall: none got through that should not, none was lost that should pass |
| Flash gate | proven for every waveform on the three wires, spikes included. The finished layout keeps all 11 promises about delays that the proof needs |
| Planted bugs | 595 planted in the chip. 530 found at once, 14 only after we made a test harder, 1 by the proof, 46 change nothing that matters, 4 did not compile |

![Layout](docs/layout.png)

## Read on

| | |
|---|---|
| [docs/info.md](docs/info.md) | what it does, first steps, pins |
| [docs/WRITEUP.md](docs/WRITEUP.md) | the design story: choices, what went wrong, what we learned |
| [docs/PROGRAMMING.md](docs/PROGRAMMING.md) | write your own language |
| [docs/TRIAL.md](docs/TRIAL.md) | the blind trial: can a stranger teach the chip a language? |
| [docs/VERIFICATION.md](docs/VERIFICATION.md) | how it was tested, bugs found, known limits |
| [docs/COMPARISON.md](docs/COMPARISON.md) | the other entries: a duel, and where they are ahead |
| [docs/SPEC.md](docs/SPEC.md) | exact behaviour, bit by bit |
| [test/README.md](test/README.md) | run the tests yourself |

## What is where

`src/` the chip · `programs/` the languages · `tools/basm.py` the assembler · `model/` the second description in C++ · `sim/` the simulators · `test/` the tests · `formal/` the proofs · `host/` a Python library for the demo board

## Use of AI

The Verilog, the programs, the tools, the tests and these texts were written by Claude (Anthropic) in Claude Code. A person chose the goal, the features and the limits. The model that the chip is compared with was first written from the specification by a separate Claude agent that was told not to open the Verilog; later changes were added to both by the same hand. The strongest checks do not depend on the AI's own opinion: sigrok's decoders, the planted bugs, and the layout tools' own checks. The chip has not been tested on an FPGA board or against real devices.

## Thanks

Before the design, other public entries of the competition were studied. The code here was written from scratch, but these ideas came from others:

- **[duet-asic](https://github.com/gregorydaley1209/duet-asic):** one program for both sides of a bus.
- **[tessera](https://github.com/Het-Bhavsar/tessera):** line codes as a 16-bit table.
- **[pe-asic](https://github.com/Sarkar22/pe-asic):** a path from pin to pin without a flip-flop.
- **[sangam](https://github.com/Nukebyt/sangam):** changing a bus from the middle.
- **[tt-polyglot](https://github.com/as5161/tt-polyglot):** SRAM positions and several layout settings. It credits josusanmartin/wirelingo and kdp1965/PRISM for them.
- **Tiny Tapeout's CMOS5L SRAM example:** power stripes over the memories.

License: Apache-2.0. The SRAM models in `test/sram_model/` are from the IHP Open PDK, also Apache-2.0.
