## How it works

**Rose Bouncer is a chip that speaks many wire languages, and can stand in the middle of a bus and stop messages that are not allowed.**

It has four small processors (cores). Each core runs one program of up to 256 instructions from its own SRAM. A program describes a language *once*, and the same program then plays every part:

| Role | What the core does |
|---|---|
| A | starts the talking (controller, sender) |
| B | answers (target, receiver) |
| Listen | touches nothing and reports what both sides say |
| Middle | joins two separate pieces of wire, passes everything on in both directions, and can stop a message |

This works because every instruction names the *owner* of the action. `edge A scl 0` means "A pulls the clock low". On chip A it drives the wire. On chip B and on a listener it waits for that edge. In the middle it waits for the edge on one side and repeats it on the other side.

**Rules.** Each core has four rules: allow or deny, which kind of byte, a mask and a value. They are checked when a program reports a byte. A target uses them as its address filter. In the middle they are a firewall: for I2C the check happens when the target has only 7 of the 8 bits, so the forbidden byte never arrives complete. For languages with a select wire (SPI and its relatives) the hardware watches the select and clock wires all the time. A controller that breaks off a frame to confuse the firewall only cuts itself off.

**The flash gate.** For fast SPI flash chips there is a second, separate path that does not use the cores. It works on the SPI controller's own clock. The 8th clock pulse of a forbidden command never reaches the flash, and the flash ignores a command of 7 bits. The gate and the flash read their data from the same latch, and a frame with spikes or bad timing is stopped, so a controller cannot trick the two into reading different commands. [This is proven](VERIFICATION.md#4-flash-gate) for every possible waveform. For chosen commands (for example "erase") it also checks the top 4 address bits, so a boot area can be made read-only. After power-up the gate is closed.

**Ethernet.** 100 Mbit/s over RMII (with a normal PHY chip such as the LAN8720) and 10 Mbit/s 10BASE-T (Manchester code made and read by the chip itself). The memories of cores that do not run hold the frames: up to 4 KB. 10BASE-T allows a clock error of 100 ppm. Tiny Tapeout measured 92 ppm on one demo board, and others will differ, so drive the clock pin from an oscillator with 60 MHz for it.
With two PHYs the chip is an **Ethernet firewall**: frames pass from one side to the other in 100 ns, bit by bit, and up to 16 rules look at the first 59 bytes. A forbidden frame is cut off before it is 64 bytes long, so every network card throws it away.

**The guard.** Once it is armed, a core only starts if its program has the right checksum and a sound shape: no jump out of the program, no unknown instruction, a proper end. And a step that is marked `!` may never start late: if it does, the core lets go of all wires, stops, and tells the host.

**Other parts.** Four pins per side and core, timer with a time base, line-code table (Manchester, NRZI, ...), bit stuffing, CRC up to 32 bits, edge tracking, taking over a bus to end a stopped transfer properly, an 8-byte send queue and a 16-entry report queue per core.

The full list of tested languages is in [LANGUAGES.md](LANGUAGES.md), the exact behaviour in [SPEC.md](SPEC.md), how to write a program in [PROGRAMMING.md](PROGRAMMING.md), and how it was tested in [VERIFICATION.md](VERIFICATION.md).

## How to test

The host (for example the RP2350 on the demo board) talks to the chip over SPI mode 0 on `ui[0]` cs_n, `ui[1]` sck, `ui[2]` mosi and `uo[0]` miso. sck may be at most 1/8 of the chip clock. A transfer starts with 16 bits: write bit, 3 bits space, 12 bits address. Words of 32 bits follow. When reading, 8 empty bits come first.

The chip has no permanent memory. After a power-up, or after another design was selected on the board, reset it and load the programs again.

**The short way.** `host/bouncer.py` does all of this. It runs on the demo board (MicroPython) and on a PC.

```
python3 tools/basm.py --json programs/uart.bn BAUD=115200 > uart.json      # on the computer; chip clock 60 MHz
```
```python
chip = Bouncer(over_spi(spi, cs))        # a machine.SPI in mode 0 and a machine.Pin
chip.load(0, uart, 'A', {'d': 0})        # core 0 sends, program pin d is uio[0]
chip.load(1, uart, 'B', {'d': 0})        # core 1 receives on the same pin
chip.start(0, 1)
chip.send(0, b'Hi')
print(chip.receive(1))                   # [('data', 72, ''), ('data', 105, '')]
```

**The same by hand.** One line is one SPI transfer: space, address, words. All numbers are hexadecimal.

```bouncer uart
read  2 002 -> 424E4331          sign of life: "BNC1"
write 0 000 PROGRAM              the words that basm.py prints, into core 0
write 0 100 PROGRAM              and into core 1
write 1 000 10 10 0 FFFF         core 0: role 0 (A), program pin 0 = uio[0], no second side, report everything
write 1 100 11 10 0 FFFF         core 1: role 1 (B)
write 2 000 3                    start both. uio[0] goes high: the line rests
write 1 004 48                   send "H". It appears on uio[0]
read  1 105 -> 80480000          core 1 has received it. Bit 31: there is a report, bits 27:24: its label (0 = data)
```

The first number of a core's setup is `resting levels << 4 | role`: `basm.py` prints the levels as `idle`. A pin map has 5 bits per program pin: `10` hex switches it on, the low 4 bits choose the pin (0-7 `uio`, 8-15 reads `ui` and writes `uo`). Reports only appear for labels whose bit is set in the fourth word: after a reset none is.

`uo[1]` is high while any core has something to report.

**The flash gate**, all in space 2. Here only "read ID" (9F) and "erase sector" (20) may pass, and the erase not in the first MB:

```bouncer gate
write 2 003 0                    gate closed
write 2 004 0 0 0 80000000       the allow list, one bit per command. The first word holds E0-FF
write 2 004 0 0 1 0              the last word holds 00-1F
write 2 005 20                   commands whose address is checked, up to four
write 2 006 1FFFE                bit 16: check the first of them. Bits 15:0: the allowed parts, 1 MB each (256 KB each with bit 20)
write 2 003 1                    filter on
read  2 007 -> 0                 the log of commands: empty so far
```

Send an Ethernet frame at 100 Mbit/s. The chip clock is the PHY's 50 MHz reference clock. All registers are in space 3:

1. Keep the PHY in reset, write 1 to address 0 (mode RMII), then release the reset. Before that, the `tx_en` pin is high.
2. Write the frame (60 bytes or more, without checksum) to space 0, four bytes per word, first byte on top. The cores that own these words must be stopped.
3. Write `bytes << 16 | first word` to address 3. The chip adds preamble and checksum.

Receive: write `last word << 16 | first word` to address 1 and 5 to address 0. `uo[1]` goes high when a frame is there. Address 2 holds the write pointer (bits 25:16) and the read pointer (bits 9:0). The first word of a frame holds its length.

Firewall between two PHYs: write rules to the cores (space 1, addresses 8-11), their window to space 3 address 5, and 9 to address 0. Example, no IPv6 from X to Y: rule `0x30FF86` in core 0 and window `0x4C` (direction X to Y, first byte 12).

Guard: write the program and behind it its CRC-32, then `1 << 31 | core << 8 | words` to space 3 address 6. Bit `core` of the same address turns 1 if the program is good.

## External hardware

None for the self test: the cores talk to each other over the `uio` pins. Open-drain buses (I2C, 1-Wire, CEC, ...) need a pull-up resistor, for example 4.7 kOhm to 3.3 V. Buses with their own voltages (CAN, RS-485, MIL-STD-1553, KNX, DALI, ...) need their usual transceiver. With the chip in the middle and rules in force, put a series resistor into data wires that both sides drive hard (SWD, C2, EnDat, SD card): after a block both can drive for a moment. A transceiver has two pins, TXD and RXD. Give the wire pin number 8 + k in the pin map, k from 3 to 7: `uo[k]` goes to TXD, RXD comes to `ui[k]`. For k = 4 to 7 set the flash gate to mode 2 first, so that the cores own these outputs. RS-485 needs a transceiver that finds the direction by itself. RS-232 needs a level shifter. 100 Mbit Ethernet needs one RMII PHY board (two for the firewall). 10BASE-T needs a transformer with its resistors for sending, and a comparator for receiving.
