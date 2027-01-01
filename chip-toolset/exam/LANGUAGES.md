<!-- SPDX-License-Identifier: Apache-2.0. Written by `exam.py - text` from known.py -->
# The 20 known languages

How frames, roles and settings work: [EXAM.md](EXAM.md). "+-" is what the judge allows on the wires.

## uart: UART 8N1

One wire `d`, rests high. Start bit (low), 8 data bits, lowest first, one stop bit (high).
Settings: `baud`.
A frame of the controller is a list of bytes. The target reports the bytes. Frames of the report may be cut anywhere.

Wires: `d`: rests high.

Tested with: baud = 9600, chip clock 12 MHz | baud = 115200, chip clock 24 MHz | baud = 1000000, chip clock as fast as the chip can

## uart-modes: UART with parity, 7 bits, 2 stop bits, inverted

One wire `d`: a serial line with other settings. Start bit, data bits (lowest first), parity bit, stop bits.
Settings: `baud`, `bits` (7 or 8), `parity` ('even' or 'odd': the number of ones in data and parity), `stop` (1 or 2), `inverted` (1: rests low, all levels are turned round).
Frames as in `uart`. A 7-bit number is reported as a number from 0 to 127.

Wires: `d`: rests high or low, see the settings.

Tested with: baud = 57600, bits = 8, parity = 'even', stop = 1, inverted = 0, chip clock 24 MHz | baud = 19200, bits = 7, parity = 'odd', stop = 1, inverted = 0, chip clock 12 MHz | baud = 100000, bits = 8, parity = 'even', stop = 2, inverted = 1, chip clock 24 MHz

## spi: SPI, modes 0 to 3

Wires `cs` (rests high, low during a transfer), `sck`, `mosi` (from the controller), `miso` (from the target). Bytes, highest bit first, both directions at once.
Settings: `mode` 0 to 3, `speed` (clock in Hz). Mode 0: the clock rests low, data is taken at the rising edge and changes at the falling edge. Mode 1: rests low, taken at the falling edge.
Mode 2: rests high, taken at the falling edge. Mode 3: rests high, taken at the rising edge. In modes 0 and 2 the first bit is there before the first clock edge.
The clock may pause between two bytes, not inside a byte. The wire `cs` rises after the last byte of a frame.
Each side sends frames of 1 to 6 bytes; frame number k of the target is the answer to frame number k of the controller and has the same length. Each side reports the frames of the other one.
The controller starts a new frame at least 60 us after the end of the last one.

Wires: `cs`: rests high; `sck`: rests high or low, see the settings; `mosi`: rests high; `miso`: rests high.

Tested with: mode = 0, speed = 1000000, chip clock as fast as the chip can | mode = 1, speed = 1000000, chip clock as fast as the chip can | mode = 2, speed = 1000000, chip clock as fast as the chip can | mode = 3, speed = 1000000, chip clock as fast as the chip can

## i2c: I2C, 100 and 400 kHz

Wires `sda` and `scl`, open drain: a chip only pulls low, a resistor makes the wire high (300 ns). 7-bit addresses, highest bit first, acknowledge after each byte.
Settings: `speed` (100000 or 400000 Hz), `address` (7 bits) of the target. At 400 kHz the clock is low for at least 1.3 us and high for at least 0.6 us, at 100 kHz 4.7 and 4.0 us. The target may hold the clock low.
Frames of the controller: write [address * 2, register, data ...]: START, these bytes, STOP. Read [address * 2 + 1, register, n]: START, address * 2, register, repeated START, address * 2 + 1, n bytes from the target
(acknowledged by the controller, except the last one), STOP. The target sends one frame of n bytes for every read.
Some writes go to an address that nobody has. Then no byte is acknowledged: the target must not answer and not report it. The controller may stop at once or send all bytes, then STOP.
The controller reports one frame of bytes for each read. The target reports every write as [address * 2, register, data ...] and every read as [address * 2 + 1, register].

Wires: `sda`: open drain, a resistor makes it high in 300 ns; `scl`: open drain, a resistor makes it high in 300 ns.

Tested with: speed = 400000, address = 80, chip clock as fast as the chip can | speed = 100000, address = 43, chip clock 24 MHz

## onewire: 1-Wire

One wire `dq`, open drain with a resistor (1 us). The controller makes every slot. Reset: the controller pulls low for 480 to 640 us, then the target answers: after 15 to 60 us it pulls low for 60 to 240 us.
Slots take 60 to 120 us with at least 1 us high between them. Writing a 1: low for 1 to 15 us. Writing a 0: low for 60 to 120 us. Reading: the controller pulls low for 1 to 15 us and looks before 15 us are over; for a 0 the target pulls low at once and holds for 15 to 60 us. Lowest bit first.
Settings: `command`: the number of bytes that the controller writes after a reset, `answer`: the number of bytes that the target sends then.
Frames of the controller: the bytes to write. Frame k of the target is the answer to frame k. Each side reports the frames of the other one. The controller starts a new frame at least 1 ms after the end of the last one.

Wires: `dq`: open drain, a resistor makes it high in 1000 ns.

Tested with: command = 2, answer = 2, chip clock 12 MHz

## i2s: I2S audio

Wires `sck`, `ws`, `sd`, all from the controller. Two channels of 16 bits, highest bit first. `ws` low = left, high = right. `ws` and `sd` change after the falling clock edge and are taken at the rising edge.
The first bit of a channel comes one clock after `ws` has changed. Settings: `speed` (clock `sck` in Hz).
A frame of the controller is one sample [left, right], two numbers of 16 bits. The samples follow each other without a gap; after the last one the clock may stop or go on with zeros. The target reports the samples.
`ws` rests high before the first sample, so that its first fall marks the first left channel.

Wires: `sck`: rests low; `ws`: rests high; `sd`: rests low.

Tested with: speed = 1000000, chip clock as fast as the chip can

## can: CAN 2.0 A and B

One wire `c`: the bus as a chip sees it behind its transceiver, open drain (50 ns): low = dominant (0). CAN 2.0 A and B: start bit, identifier, control, data, CRC-15 (polynomial 0x4599), delimiter, acknowledge, end; a stuff bit after five equal bits.
Settings: `baud`. The controller sends data frames, the target listens and acknowledges every good frame.
A frame of the controller is [identifier, extended, data ...]: extended = 0 for 11 bits, 1 for 29 bits, 0 to 8 bytes of data. The target reports the same. A damaged frame must not be reported.

Wires: `c`: open drain, a resistor makes it high in 50 ns.

Tested with: baud = 500000, chip clock as fast as the chip can | baud = 125000, chip clock 24 MHz

## lin: LIN car bus

One wire `d`, open drain with a resistor (2 us). A header from the controller: break (low for 13 to 16 bits), high for 1 to 2 bits, then bytes as on a UART 8N1: 0x55, the protected identifier. Then the answer: data bytes and a checksum.
Protected identifier: bits 0 to 5 = id, bit 6 = id0 ^ id1 ^ id2 ^ id4, bit 7 = not (id1 ^ id3 ^ id4 ^ id5). Checksum: add the protected identifier and the data; after each addition above 255 subtract 255; send the inverse of the sum.
Settings: `baud`, `data_bytes`: length of every answer without the checksum. The controller itself answers identifiers from 0 to 31, the target answers identifiers from 32 to 59. The answer starts at most 10 bits after the header.
A frame of the controller is [id, data ...] for its own identifiers, or [id] if the target has to answer. The target sends one frame [data ...] for each of these.
The target reports [id, data ...] or [id]. The controller reports [data ...] for each answer of the target. A header with wrong parity bits or an answer with a wrong checksum must not be reported.

Wires: `d`: open drain, a resistor makes it high in 2000 ns.

Tested with: baud = 19200, data_bytes = 2, chip clock 12 MHz

## dmx512: DMX512 stage light

One wire `d`, rests high. 250000 baud, 8 data bits (lowest first), no parity, 2 stop bits. A packet: break (low for 92 to 200 us), high for 12 to 50 us, then the start code and the slots, one character each, with pauses of at most 50 us.
Settings: `slots`: characters in each packet, start code included. A frame of the controller is one packet: [start code, slots ...]. The target reports the same.

Wires: `d`: rests high.

Tested with: slots = 9, chip clock 24 MHz

## ws2812: WS2812 lamps

One wire `d`, rests low. Every bit is a high pulse: 0 = 350 ns, 1 = 700 ns, one bit takes 1250 ns (all +- 80 ns). Highest bit first, three bytes for each lamp, no pause inside a frame. A frame ends when the wire is low for 280 us or more.
A frame of the controller is a list of bytes (a multiple of 3). The target reports the same frames.

Wires: `d`: rests low.

Tested with: chip clock as fast as the chip can

## ir-nec: Infrared remote control, NEC

One wire `d` behind an infrared receiver: rests high, low while light is on. Start: low 9 ms, high 4.5 ms. Then 32 bits: each low 562 us, then high 562 us for a 0 or 1687 us for a 1. At the end low 562 us. All times +- 5 %.
The four bytes, each lowest bit first: address, inverse of the address, command, inverse of the command. At least 1.5 ms high between two frames.
A frame of the controller is [address, command]. The target reports the same.

Wires: `d`: rests high.

Tested with: chip clock 6 MHz

## ir-rc5: Infrared remote control, RC5

One wire `d` behind an infrared receiver: rests high, low while light is on. 14 bits of 1778 us (+- 2 %), each in two halves: 1 = high, then low. 0 = low, then high.
The bits: 1, 1, 0 (toggle bit, always 0 here), 5 bits address, 6 bits command, highest bit first. Because the wire rests high, a frame is seen from the middle of the first bit on. At least 5 ms high between two frames.
A frame of the controller is [address, command]. The target reports the same.

Wires: `d`: rests high.

Tested with: chip clock 6 MHz

## ps2: PS/2 keyboard

Wires `clk` and `dat`, open drain with resistors (1 us), both rest high. The controller is the keyboard: it always makes the clock (12.5 kHz, low and high for 40 us each, +- 10 us). The target is the computer.
From keyboard to computer, 11 bits: 0, 8 data bits (lowest first), odd parity, 1. The data changes while the clock is high, at least 5 us before it falls, and is taken when the clock falls.
From computer to keyboard: the computer pulls `clk` low for 100 to 200 us, pulls `dat` low, then lets go of `clk`. Within 1 ms the keyboard starts to make clocks. The computer changes `dat` while the clock is low: 8 data bits, odd parity, then 1 (lets go);
the keyboard takes each bit while the clock is high or when it rises. With one more clock the keyboard pulls `dat` low (acknowledge), then lets go of both.
Settings: `direction`: 'keys' or 'commands'. Keys: every frame of the controller is one byte, the target reports it. Commands: every frame of the target is one byte, the controller reports it.

Wires: `clk`: open drain, a resistor makes it high in 1000 ns; `dat`: open drain, a resistor makes it high in 1000 ns.

Tested with: direction = 'keys', chip clock 12 MHz | direction = 'commands', chip clock 12 MHz

## swd: ARM Serial Wire Debug

Wires `clk` (from the controller, the probe) and `dio` (both, rests high). Every bit is taken at the rising clock edge. The controller changes `dio` after the falling edge, the target after the rising edge. Lowest bit first everywhere.
A transfer: 8 request bits from the controller: 1, port (0 = DP, 1 = AP), direction (1 = read), address bit 2, address bit 3, parity (even, over the four bits before), 0, 1. One clock without a driver. 3 bits from the target: 1, 0, 0 (= OK).
Read: 32 data bits and even parity from the target, then one clock without a driver. Write: one clock without a driver, then 32 data bits and even parity from the controller.
Settings: `speed`. No line reset is needed. Between two transfers `dio` is high and the clock may stop, or zeros are clocked (idle).
Frames of the controller: read [1, port, address], write [0, port, address, value]; address = 0, 4, 8 or 12, value = 32 bits. The target always answers OK. It sends one frame for each transfer: [value] for a read, an empty frame for a write.
The controller reports [value] for each read. The target reports all transfers in the form of the controller's frames.

Wires: `clk`: rests low; `dio`: rests high.

Tested with: speed = 1000000, chip clock as fast as the chip can

## jtag: JTAG

Wires `tck`, `tms`, `tdi` (from the controller), `tdo` (from the target). `tms`, `tdi` and `tdo` change after the falling clock edge and are taken at the rising edge.
First 5 clocks with tms = 1 and one with tms = 0. Then the scans, each from the rest state and back to it: tms = 1 (for the instruction register 1, 1), then 0, 0, then n clocks that shift n bits, lowest first (tms = 0, in the last one 1), then tms = 1, 0.
Bit k of tdo is taken in the same clock as bit k of tdi. Outside of a shift tdi and tdo have no meaning.
After every scan the controller adds clocks with tms = 0 until the number of clocks since the start is a multiple of 8. There are no other extra clocks.
Settings: `speed`. A frame of the controller is one scan: [which, n, value]: which = 0 for the instruction register, 1 for the data register; value = the n bits for tdi (n up to 32).
The target sends for every scan a frame with the same `which` and `n`: [which, n, value for tdo]. The controller reports [value] from tdo for each scan, the target reports [which, n, value] from tdi.

Wires: `tck`: rests low; `tms`: rests high; `tdi`: rests high; `tdo`: rests high.

Tested with: speed = 400000, chip clock as fast as the chip can

## mdio: MDIO (Ethernet PHY registers)

Wires `mdc` (from the controller) and `mdio` (both, rests high), taken at the rising clock edge, highest bit first. A frame: 32 ones, 0, 1, operation (0, 1 = write; 1, 0 = read), 5 bits PHY, 5 bits register, two bits for the turn, 16 bits data.
Write: the turn bits are 1, 0 and the data comes from the controller. Read: in the first turn bit nobody drives, in the second one the target drives 0, then 16 bits from the target. The controller changes `mdio` after the falling edge of the clock; the target too.
Settings: `speed`. Frames of the controller: write [phy, register, value], read [phy, register]. The target sends one frame [value] for each read. The controller reports [value] for each read, the target reports the controller's frames.

Wires: `mdc`: rests low; `mdio`: rests high.

Tested with: speed = 1500000, chip clock as fast as the chip can

## microwire: Microwire (93C46 memory)

A small memory on the wires `cs` (rests low, high during a transfer), `sk` (clock, rests low), `di` (controller to target), `do` (target to controller). Bits are taken at the rising clock edge and change after the falling edge, highest bit first.
A transfer: start bit 1, operation (0, 1 = write; 1, 0 = read), 6 bits address, 16 bits data. Write: the data is on `di`. Read: the data is on `do`; its first bit is taken at the first rising edge after the last address bit. `cs` is low for at least 1 us between two transfers.
Settings: `speed`. Frames of the controller: write [address, value], read [address]. The target sends one frame [value] for each read. The controller reports [value] for each read, the target reports the controller's frames.

Wires: `cs`: rests low; `sk`: rests low; `di`: rests low; `do`: rests high.

Tested with: speed = 1000000, chip clock as fast as the chip can

## modbus: Modbus RTU

One wire `d`, rests high, characters as on a UART 8N1. Controller and target take turns. A message is a row of characters with pauses of at most 1.5 characters; its last two bytes are a CRC, low byte first: start 0xFFFF, for each byte: xor it to the low byte,
then 8 times shift right and xor 0xA001 if a 1 fell out. A message ends with a silence of at least 3.5 characters. The target answers after this silence, at the latest 20 ms after the request. The controller waits 3.5 characters after an answer before it goes on.
Settings: `baud`. A frame of the controller is a request without its CRC, frame k of the target is the answer to request k, also without CRC. Both sides report the messages of the other side without CRC (a message with a wrong CRC must not be reported).

Wires: `d`: rests high.

Tested with: baud = 19200, chip clock 48 MHz

## usb-low: USB 1.1, low speed

Wires `dp` and `dm`, low speed: 1.5 Mbit/s, at rest dp = 0, dm = 1 (this level is called J, dp = 1, dm = 0 is K). Every packet: 8 bits 0,0,0,0,0,0,0,1 for the start, then the bytes, lowest bit first, then both wires low for 2 bits, then J for at least 1 bit.
A 0 changes the level, a 1 keeps it. After six ones a 0 is put in. The controller is the computer, the target is the device. Speed +- 1.5 %.
A frame of the controller is [answer, bytes ...]: one packet with all its bytes from the packet identifier to the CRC (the exam has made the CRC). answer = 1: the device answers this packet, 2 to 7 bits after its end. The controller sends its next packet at least 50 us after the end of the last one (or after the answer).
The target sends one frame for every packet of the controller: its answer, or an empty frame = say nothing. Both sides report the packets of the other side (bytes from the packet identifier to the CRC).

Wires: `dp`: rests low; `dm`: rests high.

Tested with: speed = 1500000, chip clock as fast as the chip can

## dali: DALI lamps

One wire `d`, open drain with a resistor (10 us), rests high. 1200 bit/s, each bit in two halves of 416.7 us (+- 5 %): 1 = low, then high. 0 = high, then low. The controller sends 17 bits: 1, 8 bits address, 8 bits command, highest bit first, then the wire is high for at least 4 half bits.
The target may answer 2.9 to 9.2 ms after the last bit of a command: 9 bits: 1, 8 bits, then high for 4 half bits. At least 10 ms between a command without an answer, or an answer, and the next command.
A frame of the controller is [address, command]. The target sends one frame for each command: [answer], or an empty frame for no answer. The target reports the commands, the controller reports the answers (one frame for each answer, nothing for no answer).

Wires: `d`: open drain, a resistor makes it high in 10000 ns.

Tested with: chip clock 6 MHz
