## How it works

Rose Bouncer emulates bus protocols and filters traffic. Each of its four cores runs a program of up to 256 instructions from private SRAM. The host assigns one of four roles when it loads the program.

| Role | Behaviour |
|---|---|
| A | Initiate the transfer as controller or sender. |
| B | Respond as target or receiver. |
| Listen | Observe both endpoints and report traffic without driving the bus. |
| Middle | Relay traffic between two bus segments and apply filtering rules. |

A signal instruction identifies the endpoint that owns the action. For example, `edge A scl 0` drives the clock low on A. B and the listener wait for that edge. An inline core waits for the edge on the controller side and reproduces it on the target side.

Each core supports four pins per side, an event timer, a configurable line-code table, bit stuffing, CRCs up to 32 bits, edge tracking, an eight-byte transmit queue and a 16-entry report queue.

**Filtering rules.** Each core has four rules. A rule specifies a byte tag, mask, value and allow or deny action. The program selects when to check a byte. A target can use the rules for address selection. An inline core can stop a transaction, with different effects depending on the bus.

- On an I²C write, the relay can invert the final bit of a denied byte before the target samples it. On a read, the controller has already received the byte. The relay sends NACK and STOP to end the transfer.
- On ordinary SPI, the target can receive a complete command before the core stops forwarding. Guarded pins detect unexpected clock and select transitions during a frame.

**SPI flash gate.** A dedicated path uses the controller’s clock. For a denied command, the gate suppresses the eighth pulse so the flash receives only seven bits. The host can also restrict address regions for up to four commands. The gate resets closed. The [formal analysis](VERIFICATION.md#4-flash-gate) describes the flash model, delay assumptions and supported timing.

**Ethernet.** The design supports 100 Mbit/s RMII with an external PHY and 10 Mbit/s 10BASE-T with on-chip Manchester encoding and decoding. Stopped cores can provide up to 4 KB of frame storage. For the default 10BASE-T configuration, use a 60 MHz oscillator within the 100 ppm clock tolerance.

With two RMII PHYs the filter forwards traffic in both directions with five clocks (100 ns) of pin-to-pin latency. Up to 16 rules inspect bytes 0–58. The filter truncates rejected frames before the 64-byte minimum. The receiver can observe the prefix and should discard the short frame.

**Program guard and timing.** Once armed, the guard checks the program checksum, instruction encodings, jump destinations and termination before allowing a core to start. It does not authenticate the host. If an instruction marked `!` misses its deadline, the core releases the pins, stops and reports the error.

See the [protocol table](LANGUAGES.md), [specification](SPEC.md), [programming guide](PROGRAMMING.md) and [verification report](VERIFICATION.md).

## How to test

The host uses SPI mode 0 on `ui[0]` (cs_n), `ui[1]` (sck), `ui[2]` (mosi) and `uo[0]` (miso). The SPI clock must run at most one eighth as fast as the chip clock. Each transfer starts with a 16-bit header containing a write bit, a three-bit space and a 12-bit address. Data words are 32 bits. Reads include eight dummy bits before the data.

Reset and reload the chip after power-up or after switching back from another design on the board.

**UART loopback.** Assemble the program on a computer for a 60 MHz chip clock.

```sh
python3 tools/basm.py --json programs/uart.bn BAUD=115200 > uart.json
```

Copy `uart.json` and `host/bouncer.py` to the MicroPython board. Configure `spi` for mode 0 and `cs` as a chip-select output initially high. The example uses two cores on `uio[0]` and waits for both bytes to arrive.

```python
import json
import time
from bouncer import Bouncer, over_spi

with open('uart.json') as source:
    uart = json.load(source)
chip = Bouncer(over_spi(spi, cs))
chip.load(0, uart, 'A', {'d': 0})
chip.load(1, uart, 'B', {'d': 0})
chip.start(0, 1)
chip.send(0, b'Hi')
time.sleep_ms(1)
print(chip.receive(1))  # [('data', 72, ''), ('data', 105, '')]
```

**Register sequence.** Each line is one SPI transfer with the space, address and data words in hexadecimal.

```bouncer uart
read  2 002 -> 424E4331          device identifier "BNC1"
write 0 000 PROGRAM              the words that basm.py prints, into core 0
write 0 100 PROGRAM              and into core 1
write 1 000 10 10 0 FFFF         core 0: role 0 (A), program pin 0 = uio[0], no second side, report everything
write 1 100 11 10 0 FFFF         core 1: role 1 (B)
write 2 000 3                    start both. uio[0] goes high: the line rests
write 1 004 48                   send "H". It appears on uio[0]
read  1 105 -> 80480000          core 1 has received it. Bit 31: there is a report, bits 27:24: its label (0 = data)
```

The first configuration word is `(idle << 4) | role`. The assembler supplies `idle`. Each program pin occupies five bits in the pin map. Bit 4 enables it and bits 3–0 select `uio` (0–7) or a `ui`/`uo` pair (8–15). The fourth word enables reports by tag. Reset disables all tags.

`uo[1]` goes high when a core has a pending report.

**Flash gate.** This example allows only Read ID (`0x9F`) and Sector Erase (`0x20`), with erase disabled in the first 1 MB. The gate registers use space 2.

```bouncer gate
write 2 003 0                    gate closed
write 2 004 0 0 0 80000000       the allow list, one bit per command. The first word holds E0-FF
write 2 004 0 0 1 0              the last word holds 00-1F
write 2 005 20                   commands whose address is checked, up to four
write 2 006 1FFFE                bit 16: check the first of them. Bits 15:0: the allowed parts, 1 MB each (256 KB each with bit 20)
write 2 003 1                    filter on
read  2 007 -> 0                 the log of commands: empty so far
```

**Ethernet transmission.** Use the PHY’s 50 MHz reference as the chip clock for 100 Mbit/s RMII. Control registers use space 3.

1. Hold the PHY in reset, write 1 to address 0 to select RMII, then release reset. Until RMII is selected, `tx_en` is high.
2. Stop the cores that own the frame memory. Write at least 60 bytes excluding the checksum to space 0, four bytes per word, most significant byte first.
3. Write `(bytes << 16) | first_word` to address 3. The chip adds the preamble and checksum.

**Ethernet reception.** Write `(last_word << 16) | first_word` to address 1 and 5 to address 0. A pending frame raises `uo[1]`. Address 2 holds the write pointer in bits 25–16 and the read pointer in bits 9–0. The first word of each stored frame includes its length.

**Ethernet filtering.** Configure rules in space 1, addresses 8–11 of each core. Set the inspection window in space 3, address 5, then write 9 to space 3, address 0. For example, rule `0x30FF86` in core 0 with window `0x4C` rejects X-to-Y frames whose byte at offset 12 equals `0x86`. This includes untagged IPv6 (`0x86DD`) and any other frame with the same byte. The rule does not check byte 13.

**Program guard.** Write the program followed by its CRC-32. Write `(1 << 31) | (core << 8) | words` to space 3, address 6. Bit `core` in the same register indicates acceptance.

## External hardware

The UART loopback uses the shared `uio` pin and requires no external peripheral.

- Open-drain buses such as I²C, 1-Wire and CEC require a pull-up resistor, for example 4.7 kΩ to 3.3 V.
- Inline filtering on shared push-pull data lines such as SWD, C2, EnDat and SD card requires a series resistor. Both endpoints may drive the line briefly after a block.
- Use the appropriate transceiver for CAN, RS-485, MIL-STD-1553, KNX and DALI. For separate TXD and RXD, map the signal to pin `8 + k` with `k` from 3 to 7. Connect `uo[k]` to TXD and RXD to `ui[k]`. For `k` from 4 to 7, set the flash gate to mode 2 first to release the outputs. RS-485 requires automatic direction control. RS-232 requires a level shifter.
- 100 Mbit/s Ethernet requires one RMII PHY, or two for inline filtering. 10BASE-T requires a transformer and termination resistors for transmission and a comparator for reception.
