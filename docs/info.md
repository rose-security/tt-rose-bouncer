## How it works

**Bouncer is a chip that speaks many wire languages, and can stand in the middle of a bus and stop messages that are not allowed.**

It has four small processors (cores). Each core runs one program of up to 256 instructions from its own SRAM. A program describes a language *once*, and the same program then plays every part:

| Role | What the core does |
|---|---|
| A | starts the talking (controller, sender) |
| B | answers (target, receiver) |
| Listen | touches nothing and reports what both sides say |
| Middle | joins two separate pieces of wire, passes everything on in both directions, and can stop a message |

This works because every instruction names the *owner* of the action. `edge A scl 0` means "A pulls the clock low". On chip A it drives the wire. On chip B and on a listener it waits for that edge. In the middle it waits for the edge on one side and repeats it on the other side.

**Rules.** Each core has four rules: allow or deny, which kind of byte, a mask and a value. They are checked when a program reports a byte. A target uses them as its address filter. In the middle they are a firewall: for I2C the check happens when the target has only 7 of the 8 bits, so the forbidden byte never arrives complete.

**The flash gate.** For fast SPI flash chips there is a second, separate path that does not use the cores. It works on the SPI controller's own clock. The 8th clock pulse of a forbidden command never reaches the flash, and the flash ignores a command of 7 bits. For chosen commands (for example "erase") it also checks the top 4 address bits, so a boot area can be made read-only. After power-up the gate is closed.

**Other parts.** Four pins per side and core, timer with a time base, line-code table (Manchester, NRZI, ...), bit stuffing, CRC up to 32 bits, edge tracking, taking over a bus to end a stopped transfer properly, an 8-byte send queue and a 16-entry report queue per core.

The full list of tested languages is in [LANGUAGES.md](LANGUAGES.md), the exact behaviour in [SPEC.md](SPEC.md), how to write a program in [PROGRAMMING.md](PROGRAMMING.md), and how it was tested in [VERIFICATION.md](VERIFICATION.md).

## How to test

The host (for example the RP2350 on the demo board) talks to the chip over SPI mode 0 on `ui[0]` cs_n, `ui[1]` sck, `ui[2]` mosi and `uo[0]` miso. sck may be at most 1/8 of the chip clock. A transfer starts with 16 bits: write bit, 3 bits space, 12 bits address. Words of 32 bits follow. When reading, 8 empty bits come first.

First sign of life: read space 2, address 2. The answer is `0x424E4331` ("BNC1").

A UART in five steps, clock 60 MHz:

1. Translate the program: `python3 tools/basm.py programs/uart.bn BAUD=115200`
2. Write the words to space 0, address `core << 8`.
3. Write role and pins to space 1, address `core << 8`: role (0 = A), then pin map (`0x10` = program pin 0 on `uio[0]`).
4. Start the core: write its bit to space 2, address 0.
5. Write a byte to space 1, address `core << 8 | 4`. It appears on `uio[0]`.

A second core with role 1 (B) and the same program receives on the same pin. Read its reports from space 1, address `core << 8 | 5`.

`uo[1]` is high while any core has something to report.

The flash gate, all in space 2:

1. Write 0 to address 3: gate closed.
2. Write the allow list to address 4: 256 bits, one per command, as 8 words. The first word holds the commands `0xE0` to `0xFF`, the last one `0x00` to `0x1F`.
3. Optional: address 5 takes up to four commands whose address is checked, address 6 switches them on (bits 19:16) and lists the allowed 1/16 parts of the flash (bits 15:0).
4. Write 1 to address 3: filter on. Read address 7 for the log of commands.

## External hardware

None for the self test: the cores can talk to each other over the `uio` pins. Open-drain buses (I2C, 1-Wire, CEC, ...) need a pull-up resistor, for example 4.7 kOhm to 3.3 V. Buses with their own voltages (CAN, RS-485, MIL-STD-1553, KNX, DALI, ...) need their usual transceiver.
