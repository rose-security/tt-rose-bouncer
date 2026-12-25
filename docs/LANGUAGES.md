# What it speaks

53 tested setups from 41 programs. Made by `tools/langdoc.py` from the last full run of `test/run.py`.

- **One bus:** three chips on the same wires (A, B and a listener), clocks up to 1 % apart. All three must report the same.
- **Middle:** five chips. The one in the middle joins two separate wires and passes everything on. All five must report the same.
- **sigrok:** the free logic analyser software, written by other people, reads the wires and must get the same message.
- **Words:** program size. The memory of one core holds 256.

| Setup | Program | Words | One bus | Middle | sigrok decoder |
|---|---|---|---|---|---|
| UART 8N1 | [uart.bn](../programs/uart.bn) | 19 | ok | ok | uart |
| UART at 3 Mbaud | [uart.bn](../programs/uart.bn) | 19 | ok | ok | uart |
| UART 8E1 (Modbus, M-Bus, UPDI) | [uart.bn](../programs/uart.bn) | 28 | ok | ok | uart |
| UART 7O1 | [uart.bn](../programs/uart.bn) | 28 | ok | ok | uart |
| SBUS (radio control): 100k 8E2 inverted | [uart.bn](../programs/uart.bn) | 28 | ok | ok | uart |
| MIDI | [uart.bn](../programs/uart.bn) | 19 | ok | ok | uart |
| SPI mode 0 | [spi.bn](../programs/spi.bn) | 23 | ok | ok | spi |
| I2C | [i2c.bn](../programs/i2c.bn) | 110 | ok | ok | i2c |
| DMX512 stage lighting | [break_uart.bn](../programs/break_uart.bn) | 24 | ok | ok | dmx512 |
| LIN car bus | [lin.bn](../programs/lin.bn) | 48 | ok | ok | uart + lin |
| 1-Wire | [onewire.bn](../programs/onewire.bn) | 42 | ok | ok | onewire_link + onewire_network |
| DHT22 humidity sensor | [dht.bn](../programs/dht.bn) | 29 | ok | ok | am230x |
| NEC infrared remote | [nec.bn](../programs/nec.bn) | 37 | ok | ok | ir_nec |
| RC5 infrared remote | [rc5.bn](../programs/rc5.bn) | 26 | ok | ok | ir_rc5 |
| DALI lighting | [dali.bn](../programs/dali.bn) | 40 | ok | ok | dali |
| WS2812 LED strip | [pulse_bits.bn](../programs/pulse_bits.bn) | 20 | ok | ok | rgb_led_ws281x |
| DShot600 motor control | [pulse_bits.bn](../programs/pulse_bits.bn) | 20 | ok | ok | none exists or not used |
| Wiegand 26-bit door reader | [two_wire_rz.bn](../programs/two_wire_rz.bn) | 39 | ok | ok | wiegand |
| ARINC 429 aircraft bus, 100 kbit/s | [two_wire_rz.bn](../programs/two_wire_rz.bn) | 31 | ok | ok | none exists or not used |
| SPI mode 1 | [spi_cpha1.bn](../programs/spi_cpha1.bn) | 21 | ok | ok | spi |
| SPI mode 3 | [spi_cpha1.bn](../programs/spi_cpha1.bn) | 21 | ok | ok | spi |
| CAN 2.0A/B, 500 kbit/s | [can.bn](../programs/can.bn) | 98 | ok | ok | can |
| ARM SWD | [swd.bn](../programs/swd.bn) | 75 | ok | ok | swd |
| MDIO (Ethernet PHY) | [mdio.bn](../programs/mdio.bn) | 57 | ok | ok | mdio |
| I2S audio | [i2s.bn](../programs/i2s.bn) | 47 | ok | ok | i2s |
| PS/2 keyboard and mouse | [ps2.bn](../programs/ps2.bn) | 80 | ok | ok | ps2 |
| Microwire (93Cxx memory) | [microwire.bn](../programs/microwire.bn) | 40 | ok | ok | microwire + eeprom93xx |
| Sony SIRC infrared remote | [sirc.bn](../programs/sirc.bn) | 25 | ok | ok | none exists or not used |
| JTAG | [jtag.bn](../programs/jtag.bn) | 15 | ok | ok | jtag |
| Modbus RTU | [modbus.bn](../programs/modbus.bn) | 81 | ok | ok | uart + modbus |
| HDQ battery gauge | [hdq.bn](../programs/hdq.bn) | 43 | ok | ok | none exists or not used |
| Joybus (N64 / GameCube controller) | [hdq.bn](../programs/hdq.bn) | 33 | ok | ok | none exists or not used |
| SENT car sensors | [sent.bn](../programs/sent.bn) | 18 | ok | ok | none exists or not used |
| Servo pulses | [servo.bn](../programs/servo.bn) | 21 | ok | ok | pwm |
| Quadrature encoder | [quad.bn](../programs/quad.bn) | 37 | ok | ok | graycode |
| HX711 scale | [hx711.bn](../programs/hx711.bn) | 22 | ok | ok | none exists or not used |
| SSI absolute encoder | [ssi.bn](../programs/ssi.bn) | 28 | ok | ok | none exists or not used |
| NES / SNES controller | [snes.bn](../programs/snes.bn) | 21 | ok | ok | spi |
| USB 1.1 low speed | [usb_ls.bn](../programs/usb_ls.bn) | 68 | ok | ok | usb_signalling + usb_packet |
| HDMI CEC | [cec.bn](../programs/cec.bn) | 35 | ok | ok | cec |
| IrDA SIR | [pulse_uart.bn](../programs/pulse_uart.bn) | 16 | ok | ok | none exists or not used |
| KNX TP building bus | [pulse_uart.bn](../programs/pulse_uart.bn) | 26 | ok | ok | none exists or not used |
| HDLC / SDLC | [hdlc.bn](../programs/hdlc.bn) | 43 | ok | ok | none exists or not used |
| SD card command line | [sdcmd.bn](../programs/sdcmd.bn) | 80 | ok | ok | sdcard_sd |
| SAE J1850 VPW | [j1850.bn](../programs/j1850.bn) | 32 | ok | ok | none exists or not used |
| UART with automatic speed | [autobaud.bn](../programs/autobaud.bn) | 20 | ok | ok | uart |
| TM1637 display | [tm1637.bn](../programs/tm1637.bn) | 26 | ok | ok | none exists or not used |
| SMBus / PMBus with packet error code | [i2c.bn](../programs/i2c.bn) | 118 | ok | ok | i2c |
| USB Power Delivery (BMC) | [usbpd.bn](../programs/usbpd.bn) | 62 | ok | ok | usb_power_delivery |
| DCC model railway | [dcc.bn](../programs/dcc.bn) | 43 | ok | ok | none exists or not used |
| ISO 7816 smart card (T = 0) | [iso7816.bn](../programs/iso7816.bn) | 33 | ok | ok | uart |
| ISO 7816, wrong parity is answered with the error signal | [iso7816.bn](../programs/iso7816.bn) | 33 | ok | ok | none exists or not used |
| MIL-STD-1553B | [mil1553.bn](../programs/mil1553.bn) | 150 | ok | ok | none exists or not used |

## The programs

| Program | About |
|---|---|
| [autobaud.bn](../programs/autobaud.bn) | UART that learns its speed |
| [break_uart.bn](../programs/break_uart.bn) | Serial frames that start with a long low "break": DMX512 (stage lights) |
| [can.bn](../programs/can.bn) | CAN 2.0 A and B: bit stuffing, CRC-15, arbitration, acknowledge, 11 and 29 bit identifiers |
| [cec.bn](../programs/cec.bn) | HDMI CEC (TV remote control bus) |
| [dali.bn](../programs/dali.bn) | DALI lighting bus |
| [dcc.bn](../programs/dcc.bn) | DCC model railway track signal |
| [dht.bn](../programs/dht.bn) | DHT22 / AM2302 humidity sensor |
| [hdlc.bn](../programs/hdlc.bn) | HDLC / SDLC on two wires (clock, data) |
| [hdq.bn](../programs/hdq.bn) | One wire, every bit starts with a falling edge, a short low is a 1 and a long low is a 0 |
| [hx711.bn](../programs/hx711.bn) | HX711 scale chip |
| [i2c.bn](../programs/i2c.bn) | I2C, 7-bit addresses, repeated start, clock stretching, arbitration |
| [i2s.bn](../programs/i2s.bn) | Digital audio on three wires |
| [iso7816.bn](../programs/iso7816.bn) | ISO 7816-3 smart card, T = 0 |
| [j1850.bn](../programs/j1850.bn) | SAE J1850 VPW (GM and Chrysler cars, 10.4 kbit/s) |
| [jtag.bn](../programs/jtag.bn) | JTAG (IEEE 1149.1) |
| [lin.bn](../programs/lin.bn) | LIN 2.x, complete frames |
| [mdio.bn](../programs/mdio.bn) | MDIO, IEEE 802.3 clause 22 (Ethernet PHY registers) |
| [microwire.bn](../programs/microwire.bn) | Microwire (93Cxx EEPROMs) |
| [mil1553.bn](../programs/mil1553.bn) | MIL-STD-1553B (aircraft, spacecraft), 1 Mbit/s, on the two receiver wires of a transceiver (both low = quiet) |
| [modbus.bn](../programs/modbus.bn) | Modbus RTU. The program adds and checks the CRC, and finds the end of a frame by the silence |
| [nec.bn](../programs/nec.bn) | NEC infrared remote control, as seen at the output of an IR receiver (idle high) |
| [onewire.bn](../programs/onewire.bn) | 1-Wire (Dallas/Maxim) |
| [ps2.bn](../programs/ps2.bn) | PS/2 keyboard and mouse |
| [pulse_bits.bn](../programs/pulse_bits.bn) | One wire, every bit is one high pulse, long = 1, short = 0 |
| [pulse_uart.bn](../programs/pulse_uart.bn) | Serial line where a 0 is a short low pulse |
| [quad.bn](../programs/quad.bn) | Quadrature encoder (motors, knobs) |
| [rc5.bn](../programs/rc5.bn) | RC5 infrared |
| [sdcmd.bn](../programs/sdcmd.bn) | SD card / MMC command line |
| [sent.bn](../programs/sent.bn) | SENT (SAE J2716), car sensors |
| [servo.bn](../programs/servo.bn) | Servo / RC pulse |
| [sirc.bn](../programs/sirc.bn) | Sony SIRC infrared, 12 bits, as seen at the output of an IR receiver (idle high) |
| [snes.bn](../programs/snes.bn) | NES / SNES controller |
| [spi.bn](../programs/spi.bn) | SPI mode 0, MSB first, full duplex |
| [spi_cpha1.bn](../programs/spi_cpha1.bn) | SPI with CPHA = 1 (modes 1 and 3) |
| [ssi.bn](../programs/ssi.bn) | SSI absolute encoder |
| [swd.bn](../programs/swd.bn) | ARM Serial Wire Debug |
| [tm1637.bn](../programs/tm1637.bn) | TM1637 display and key chip |
| [two_wire_rz.bn](../programs/two_wire_rz.bn) | Two wires, a pulse on one of them is one bit |
| [uart.bn](../programs/uart.bn) | Serial line (UART) |
| [usb_ls.bn](../programs/usb_ls.bn) | USB 1.1 low speed (1.5 Mbit/s) |
| [usbpd.bn](../programs/usbpd.bn) | USB Power Delivery on the CC wire |
