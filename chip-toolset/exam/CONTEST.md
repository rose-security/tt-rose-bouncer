<!-- SPDX-License-Identifier: Apache-2.0 -->
# The contest, in our own words

Read on 30 December 2026. The pages themselves are binding: [Tiny Tapeout](https://tinytapeout.com/competitions/jane-street-tt-protocol-emulator/), [Jane Street](https://blog.janestreet.com/protocol-emulator-asic-competition/).

**The task.** An open-source chip that can be programmed again after it was made, so that it speaks wire languages it was not designed for. Begin with UART, SPI and I2C. Low-speed USB and 10 Mbit Ethernet are named as far goals, JTAG, SWD, PS/2 and CAN as more ideas. The architecture is free.

**Must have**

| Topic | Rule |
|---|---|
| Process | IHP 130 nm CMOS5L through Tiny Tapeout, their Verilog template |
| Size | at most 8x4 tiles. Judges like a design that uses the area well |
| Pins | 8 in, 8 out, 8 both ways, clock, reset. No analog pads |
| Clock | no target. The board supplies it, 60 MHz is confirmed. Outputs up to about 66 MHz, pads and multiplexer about 10 ns there and back (estimates) |
| Reset | use `rst_n`, flip-flops do not start at 0. The chip loses its program when another design is selected |
| Memory | IHP SRAM macros are allowed, as many as fit |
| Layout | the Tiny Tapeout flow, and their precheck has to pass. It may run on an own machine and be handed in with their custom GDS action (`ttihp27a`) |
| Software | assembler or other toolchain, and an example program for each language |
| Papers | architecture, instruction set, how it was verified, how AI was used |
| Repository | open source, public when it is handed in |

**Judged by, in this order, without fixed weights**
1. Flexibility: can it learn languages that it was not designed for?
2. Which languages are shown.
3. What only this architecture can do.
4. How it was built and verified. Formal methods, random tests and AI are welcome, a test on the finished netlist is strongly recommended.
5. The write-up, with heavy weight: easy to read, and new methods explained clearly.

Fewer languages with a strong idea and strong verification can still win. For USB and Ethernet it counts how much the chip does itself (line code, checksum, clock recovery). No fixed speed is asked for: usual UART speeds, SPI modes 0 to 3 and I2C at 100 and 400 kHz are the suggestion.
