![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Bouncer

**A chip that speaks many wire languages, and stands in the middle of a bus to stop what is not allowed.**

Made for the Jane Street x Tiny Tapeout Protocol Emulator competition. 8x4 tiles, IHP 130 nm.

![Block diagram](docs/bouncer.svg)

## Why it is different

1. **One program, four roles.** A language is written once. The same program sends, answers, listens, or sits in the middle of the wire. Every instruction names who acts ("A pulls the clock low"), so each chip knows whether to do it, wait for it, or pass it on.
2. **It can say no.** In the middle, every byte is checked against rules. A forbidden I2C byte never reaches the target complete. The transfer still ends properly on both sides.
3. **A gate for fast flash chips.** It works on the SPI controller's own clock, up to 50 MHz in simulation and in the layout's timing analysis. A forbidden command, for example "erase all", loses its 8th clock pulse, so the flash ignores it.
4. **53 tested setups from 41 programs**, from UART and I2C to CAN, USB low speed, USB Power Delivery, SD card commands, MIL-STD-1553 and smart cards. All of them also run with the chip in the middle.

## Numbers

| | |
|---|---|
| Cores | 4, each with 256 x 32 bit SRAM |
| Clock | 60 MHz used in the tests, layout made for 80 MHz |
| Layout | 80 MHz in all corners; 0 routing, LVS and antenna errors; precheck passes; 65 % of the area used |
| Languages | 53 setups, 37 of them also read by sigrok ([table](docs/LANGUAGES.md)) |
| Chip against model | 609 million clocks, no difference |
| Planted bugs | 208: 181 found, 4 test gaps closed, 23 judged by hand to have no effect |

![Layout](docs/layout.png)

## Read on

| | |
|---|---|
| [docs/info.md](docs/info.md) | what it does, first steps, pins |
| [docs/PROGRAMMING.md](docs/PROGRAMMING.md) | write your own language |
| [docs/VERIFICATION.md](docs/VERIFICATION.md) | how it was tested, bugs found, known limits |
| [docs/SPEC.md](docs/SPEC.md) | exact behaviour, bit by bit |
| [test/README.md](test/README.md) | run the tests yourself |

## What is where

`src/` the chip · `programs/` the languages · `tools/basm.py` the assembler · `model/` the second description in C++ · `sim/` the simulators · `test/` the tests

## Use of AI

The Verilog, the programs, the tools, the tests and these texts were written by Claude (Anthropic) in Claude Code. A person chose the goal, the features and the limits. The model that the chip is compared with was written from the specification by a separate Claude agent that was told not to open the Verilog. The strongest checks do not depend on the AI's own opinion: sigrok's decoders, the planted bugs, and the layout tools' own checks. The chip has not been tested on an FPGA board or against real devices.

## Thanks

Before the design, other public entries of the competition were studied. The code here was written from scratch, but these ideas came from others:

- **[duet-asic](https://github.com/gregorydaley1209/duet-asic):** one program for both sides of a bus.
- **[tessera](https://github.com/Het-Bhavsar/tessera):** line codes as a 16-bit table.
- **[pe-asic](https://github.com/Sarkar22/pe-asic):** a path from pin to pin without a flip-flop.
- **[sangam](https://github.com/Nukebyt/sangam):** changing a bus from the middle.
- **[tt-polyglot](https://github.com/as5161/tt-polyglot):** SRAM positions and several layout settings. It credits josusanmartin/wirelingo and kdp1965/PRISM for them.
- **Tiny Tapeout's CMOS5L SRAM example:** power stripes over the memories.

License: Apache-2.0. The SRAM models in `test/sram_model/` are from the IHP Open PDK, also Apache-2.0.
