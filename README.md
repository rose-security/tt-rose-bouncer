![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Rose Bouncer

**A chip that speaks many wire languages, and stands in the middle of a bus to stop what is not allowed.**

**220** tested language setups from 171 programs, a flash firewall at **50 MHz**, and an Ethernet firewall at **100 Mbit/s** in both directions. No forbidden flash command gets through: **proven, even with spikes and broken frames**. ([What the proof assumes](docs/VERIFICATION.md#4-flash-gate), [other entries](docs/COMPARISON.md))

**[The chip on one simple page](https://rose-security.github.io/tt-rose-bouncer/)**: what it does, eight of its languages, and a memory with and without it.

Made for the Jane Street x Tiny Tapeout Protocol Emulator competition. 8x4 tiles, IHP 130 nm.

![Block diagram](docs/bouncer.svg)

## What it can do

1. **One program, four roles.** A language is written once. The same program sends, answers, listens, or sits in the middle of the wire. Every instruction names who acts ("A pulls the clock low"), so each chip knows whether to do it, wait for it, or pass it on. Four languages can run at the same time, one per core.
2. **It can say no.** In the middle, every byte is checked against rules. A forbidden I2C byte never reaches the target complete, and the transfer still ends properly on both sides. On SPI and its relatives the hardware also stops a controller that breaks off frames to get past the rules.
3. **An Ethernet firewall at full speed.** 100 Mbit/s in both directions, 100 ns delay. A forbidden frame is cut off before it is 64 bytes long, so every network card throws it away. The chip also sends and receives frames itself, at 100 Mbit/s (RMII) and at 10 Mbit/s (10BASE-T, no PHY chip).
4. **A gate for fast flash chips, with a proof.** It works on the SPI controller's own clock, up to 50 MHz in simulation and in the layout's timing analysis. A forbidden command, for example "erase all", loses its 8th clock pulse, so the flash ignores it. This is proven for any signal on the three wires, spikes included, in steps of one delay cell. The proof assumes 11 things about delays, and the finished layout is measured against them.
5. **It refuses to be wrong.** When the guard is on, a core only starts a program whose checksum and shape are right. A step marked `!` never starts late: the core lets go of the wires instead.
6. **It learns new languages after it is made.** 130 of the 171 programs were written after the chip of version 1 was finished, and they all run on that old chip without any change (`test/old_chip.sh` shows it). The last 44, from floppy disks to aircraft radio, were checked by sigrok or by [judges who never saw the programs](docs/VERIFICATION.md#3-a-look-from-outside). All 220 setups also run with the chip in the middle. In a [blind trial](docs/TRIAL.md) five AI sessions that had never seen the chip each taught it a new language from the manual. All five work.

## Numbers

| | |
|---|---|
| Cores | 4, each with 256 x 32 bit SRAM |
| Clock | 60 MHz used in the tests (50 MHz for 100 Mbit Ethernet), layout made for 80 MHz |
| Layout | 46,021 standard cells and 4 SRAMs, 75 % of the core area. 80 MHz with no setup or hold violation in three corners, no routing, LVS or antenna error, precheck 10 of 10. 28 pins have slower edges than the tool wants ([reports](docs/results)) |
| Languages | 220 setups. The wires are read by sigrok (109) or by readers written from the published formats ([table](docs/LANGUAGES.md)) |
| Chip against model | 763 million clocks with 150,000 random programs, no difference ([report](docs/results/model.txt)) |
| Ethernet | 24,000 random and hostile frames at the firewall: none got through that should not, none was lost that should pass |
| Flash gate | proven for any signal on the three wires, spikes included, in steps of one delay cell. The finished layout keeps all 11 promises about delays that the proof needs ([measured](docs/results/gate_delays.txt)) |
| Planted bugs | 595 planted in the chip. 530 found at once, 14 only after we made a test harder, 1 by the proof, 46 change nothing that matters, 4 did not compile |

![Layout](docs/layout.png)

## Read on

| | |
|---|---|
| [docs/info.md](docs/info.md) | what it does, first steps, pins |
| [docs/WRITEUP.md](docs/WRITEUP.md) | the story: three people, one AI, nineteen hours. What we chose, what went wrong, what we learned |
| [docs/PROGRAMMING.md](docs/PROGRAMMING.md) | write your own language |
| [docs/TRIAL.md](docs/TRIAL.md) | the blind trial: can an AI session that has never seen the chip teach it a language? |
| [docs/VERIFICATION.md](docs/VERIFICATION.md) | how it was tested, bugs found, known limits |
| [docs/COMPARISON.md](docs/COMPARISON.md) | the other entries: a duel, and where they are ahead |
| [docs/SPEC.md](docs/SPEC.md) | exact behaviour, bit by bit |
| [test/README.md](test/README.md) | run the tests yourself |

## What is where

`src/` the chip · `programs/` the languages · `tools/basm.py` the assembler · `model/` the second description in C++ · `sim/` the simulators · `test/` the tests · `formal/` the proofs · `host/` a Python library for the demo board

## Use of AI

We let an AI do the work on purpose: we wanted to see what the new models can do in chip design, and where they fail. How the work was split, and the hours of every step, are in [the story](docs/WRITEUP.md#2-what-is-different-in-2026). The Verilog, the programs, the tools, the tests and these texts were written by Claude (Anthropic) in Claude Code. Three people chose the goal, the features and the limits, and looked at the results. The model that the chip is compared with was first written from the specification by a separate Claude agent that was told not to open the Verilog; later changes were added to both by the same hand. The strongest checks do not depend on the AI's own opinion: sigrok's decoders, the planted bugs, and the layout tools' own checks. The chip has not been tested on an FPGA board or against real devices.

## License

Apache-2.0. Reused, also under Apache-2.0: the SRAM models in `test/sram_model/` (IHP Open PDK), the power step for the SRAMs (`odb_stripes.py`, `librelane_plugin_sram_pdn.py`) and `src/pdn_cfg.tcl` (LibreLane). The first lines of each file name its source.
