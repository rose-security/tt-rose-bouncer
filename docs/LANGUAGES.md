# What it speaks

156 tested setups from 127 programs. Made by `tools/langdoc.py` from the last full run of `test/run.py`.

- **One bus:** three chips on the same wires (A, B and a listener), clocks up to 1 % apart. All three must report the same.
- **Middle:** five chips. The one in the middle joins two separate wires and passes everything on. All five must report the same.
- **Read from outside by:** if all our chips had the same mistake, they would still understand each other. So somebody else has to read the wires too: a decoder of the free logic analyser software sigrok, written by other people, or our own independent reader (`test/lang_*.py`), written from the published format without using our programs.
- **After noise:** `test/noise.py` damages a transfer with random spikes. *By itself:* the next transfer or the one after it is right again, in all runs. *Restart:* in some runs the host had to start the cores again, for example because the language does not say how long a silence may be. *-:* this setup cannot simply be repeated.
- **Words:** program size. The memory of one core holds 256.

| Setup | Program | Words | One bus | Middle | After noise | Read from outside by |
|---|---|---|---|---|---|---|
| UART 8N1 | [uart.bn](../programs/uart.bn) | 20 | ok | ok | by itself | sigrok: uart |
| UART at 3 Mbaud | [uart.bn](../programs/uart.bn) | 20 | ok | ok | by itself | sigrok: uart |
| UART 8E1 (Modbus, M-Bus, UPDI) | [uart.bn](../programs/uart.bn) | 29 | ok | ok | by itself | sigrok: uart |
| UART 7O1 | [uart.bn](../programs/uart.bn) | 29 | ok | ok | by itself | sigrok: uart |
| SBUS (radio control): 100k 8E2 inverted | [uart.bn](../programs/uart.bn) | 29 | ok | ok | by itself | sigrok: uart |
| MIDI | [uart.bn](../programs/uart.bn) | 20 | ok | ok | by itself | sigrok: uart |
| SPI mode 0 | [spi.bn](../programs/spi.bn) | 23 | ok | ok | by itself | sigrok: spi |
| I2C | [i2c.bn](../programs/i2c.bn) | 121 | ok | ok | by itself | sigrok: i2c |
| I2C, four transfers with the shortest legal pause (1.3 us) | [i2c.bn](../programs/i2c.bn) | 121 | ok | ok | restart | sigrok: i2c |
| DMX512 stage lighting | [break_uart.bn](../programs/break_uart.bn) | 24 | ok | ok | by itself | sigrok: dmx512 |
| LIN car bus | [lin.bn](../programs/lin.bn) | 59 | ok | ok | by itself | sigrok: uart + lin |
| 1-Wire | [onewire.bn](../programs/onewire.bn) | 43 | ok | ok | by itself | sigrok: onewire_link + onewire_network |
| DHT22 humidity sensor | [dht.bn](../programs/dht.bn) | 31 | ok | ok | by itself | sigrok: am230x |
| NEC infrared remote | [nec.bn](../programs/nec.bn) | 38 | ok | ok | by itself | sigrok: ir_nec |
| RC5 infrared remote | [rc5.bn](../programs/rc5.bn) | 27 | ok | ok | by itself | sigrok: ir_rc5 |
| DALI lighting | [dali.bn](../programs/dali.bn) | 41 | ok | ok | by itself | sigrok: dali |
| WS2812 LED strip | [pulse_bits.bn](../programs/pulse_bits.bn) | 20 | ok | ok | by itself | sigrok: rgb_led_ws281x |
| DShot600 motor control | [pulse_bits.bn](../programs/pulse_bits.bn) | 20 | ok | ok | by itself | own reader |
| Wiegand 26-bit door reader | [two_wire_rz.bn](../programs/two_wire_rz.bn) | 40 | ok | ok | restart | sigrok: wiegand |
| ARINC 429 aircraft bus, 100 kbit/s | [two_wire_rz.bn](../programs/two_wire_rz.bn) | 32 | ok | ok | by itself | own reader |
| SPI mode 1 | [spi_cpha1.bn](../programs/spi_cpha1.bn) | 22 | ok | ok | by itself | sigrok: spi |
| SPI mode 3 | [spi_cpha1.bn](../programs/spi_cpha1.bn) | 22 | ok | ok | by itself | sigrok: spi |
| CAN 2.0A/B, 500 kbit/s | [can.bn](../programs/can.bn) | 98 | ok | ok | by itself | sigrok: can |
| ARM SWD | [swd.bn](../programs/swd.bn) | 76 | ok | ok | restart | sigrok: swd |
| MDIO (Ethernet PHY) | [mdio.bn](../programs/mdio.bn) | 58 | ok | ok | restart | sigrok: mdio |
| I2S audio | [i2s.bn](../programs/i2s.bn) | 48 | ok | ok | - | sigrok: i2s |
| PS/2, the computer sends commands to the keyboard | [ps2.bn](../programs/ps2.bn) | 80 | ok | ok | restart | own reader |
| PS/2 keyboard and mouse | [ps2.bn](../programs/ps2.bn) | 80 | ok | ok | restart | sigrok: ps2 |
| Microwire (93Cxx memory) | [microwire.bn](../programs/microwire.bn) | 45 | ok | ok | by itself | sigrok: microwire + eeprom93xx |
| Sony SIRC infrared remote | [sirc.bn](../programs/sirc.bn) | 32 | ok | ok | by itself | own reader |
| JTAG | [jtag.bn](../programs/jtag.bn) | 16 | ok | ok | - | sigrok: jtag |
| Modbus RTU | [modbus.bn](../programs/modbus.bn) | 81 | ok | ok | restart | sigrok: uart + modbus |
| HDQ battery gauge | [hdq.bn](../programs/hdq.bn) | 43 | ok | ok | restart | own reader |
| Joybus (N64 / GameCube controller) | [hdq.bn](../programs/hdq.bn) | 33 | ok | ok | restart | own reader |
| SENT car sensors | [sent.bn](../programs/sent.bn) | 19 | ok | ok | - | own reader |
| Servo pulses | [servo.bn](../programs/servo.bn) | 22 | ok | ok | by itself | sigrok: pwm |
| Quadrature encoder | [quad.bn](../programs/quad.bn) | 38 | ok | ok | by itself | sigrok: graycode |
| HX711 scale | [hx711.bn](../programs/hx711.bn) | 23 | ok | ok | restart | own reader |
| SSI absolute encoder | [ssi.bn](../programs/ssi.bn) | 30 | ok | ok | restart | own reader |
| NES / SNES controller | [snes.bn](../programs/snes.bn) | 23 | ok | ok | by itself | sigrok: spi |
| USB 1.1 low speed | [usb_ls.bn](../programs/usb_ls.bn) | 68 | ok | ok | - | sigrok: usb_signalling + usb_packet |
| HDMI CEC | [cec.bn](../programs/cec.bn) | 36 | ok | ok | by itself | sigrok: cec |
| IrDA SIR | [pulse_uart.bn](../programs/pulse_uart.bn) | 16 | ok | ok | by itself | own reader |
| KNX TP building bus | [pulse_uart.bn](../programs/pulse_uart.bn) | 26 | ok | ok | by itself | own reader |
| HDLC / SDLC | [hdlc.bn](../programs/hdlc.bn) | 43 | ok | ok | restart | own reader |
| SD card command line | [sdcmd.bn](../programs/sdcmd.bn) | 81 | ok | ok | restart | sigrok: sdcard_sd |
| SAE J1850 VPW | [j1850.bn](../programs/j1850.bn) | 32 | ok | ok | by itself | own reader |
| UART with automatic speed | [autobaud.bn](../programs/autobaud.bn) | 21 | ok | ok | by itself | sigrok: uart |
| TM1637 display | [tm1637.bn](../programs/tm1637.bn) | 27 | ok | ok | by itself | own reader |
| SMBus / PMBus with packet error code | [i2c.bn](../programs/i2c.bn) | 129 | ok | ok | restart | sigrok: i2c |
| USB Power Delivery (BMC) | [usbpd.bn](../programs/usbpd.bn) | 62 | ok | ok | restart | sigrok: usb_power_delivery |
| DCC model railway | [dcc.bn](../programs/dcc.bn) | 48 | ok | ok | by itself | own reader |
| ISO 7816 smart card (T = 0) | [iso7816.bn](../programs/iso7816.bn) | 33 | ok | ok | by itself | sigrok: uart |
| ISO 7816, wrong parity is answered with the error signal | [iso7816.bn](../programs/iso7816.bn) | 33 | ok | ok | by itself | own reader |
| MIL-STD-1553B | [mil1553.bn](../programs/mil1553.bn) | 150 | ok | ok | - | own reader |
| SPI mode 2 | [spi_cpha0.bn](../programs/spi_cpha0.bn) | 23 | ok | ok | by itself | sigrok: spi |
| SPI, least significant bit first | [spi_cpha0.bn](../programs/spi_cpha0.bn) | 23 | ok | ok | by itself | sigrok: spi |
| SPI, 3-wire (one data wire) | [spi_3wire.bn](../programs/spi_3wire.bn) | 45 | ok | ok | by itself | sigrok: spi |
| SPI flash, dual I/O read (0xBB) | [spi_dual.bn](../programs/spi_dual.bn) | 61 | ok | ok | by itself | sigrok: spi + spiflash |
| SPI flash, dual I/O, continuous read without a command | [spi_dual.bn](../programs/spi_dual.bn) | 61 | ok | ok | - | own reader |
| 9-bit SPI display (ILI9341, ST7735) | [lcd_9bit.bn](../programs/lcd_9bit.bn) | 32 | ok | ok | by itself | sigrok: spi |
| APA102 / DotStar LED strip | [apa102.bn](../programs/apa102.bn) | 34 | ok | ok | restart | sigrok: spi |
| WS2801 LED chain | [ws2801.bn](../programs/ws2801.bn) | 23 | ok | ok | by itself | sigrok: spi + rgb_led_spi |
| 74HC595 / 74HC165 shift register chain | [shift595.bn](../programs/shift595.bn) | 33 | ok | ok | restart | sigrok: spi |
| MAX7219 LED display driver | [max7219.bn](../programs/max7219.bn) | 36 | ok | ok | by itself | sigrok: spi + max7219 |
| TLC5620 four-channel DAC | [tlc5620.bn](../programs/tlc5620.bn) | 30 | ok | ok | by itself | sigrok: tlc5620 |
| DS1302 clock chip | [ds1302.bn](../programs/ds1302.bn) | 55 | ok | ok | by itself | own reader |
| Left-justified audio, 24 bits | [left_justified.bn](../programs/left_justified.bn) | 43 | ok | ok | - | sigrok: spi |
| TDM audio, 4 channels, both directions | [tdm.bn](../programs/tdm.bn) | 31 | ok | ok | - | sigrok: tdm_audio |
| PCM telephone audio, short frame sync | [pcm_short.bn](../programs/pcm_short.bn) | 32 | ok | ok | by itself | sigrok: tdm_audio |
| PDM microphones, left and right on one wire | [pdm.bn](../programs/pdm.bn) | 19 | ok | ok | - | sigrok: spi |
| Game Boy link cable | [gameboy_link.bn](../programs/gameboy_link.bn) | 16 | ok | ok | restart | sigrok: spi |
| S88 model railway feedback | [s88.bn](../programs/s88.bn) | 31 | ok | ok | restart | own reader |
| IBM PC/XT keyboard | [xt_keyboard.bn](../programs/xt_keyboard.bn) | 28 | ok | ok | by itself | own reader |
| XT keyboard, copies with 9 clocks | [xt_keyboard.bn](../programs/xt_keyboard.bn) | 28 | ok | ok | by itself | own reader |
| Magnetic card reader, track 2 | [track2.bn](../programs/track2.bn) | 56 | ok | ok | by itself | own reader |
| BiSS-C position encoder | [biss_c.bn](../programs/biss_c.bn) | 76 | ok | ok | by itself | own reader |
| EnDat 2.1 / 2.2 position encoder | [endat.bn](../programs/endat.bn) | 85 | ok | ok | by itself | own reader |
| Silicon Labs C2 programming port | [c2.bn](../programs/c2.bn) | 75 | ok | ok | restart | own reader |
| PIC in-circuit programming (ICSP) | [pic_icsp.bn](../programs/pic_icsp.bn) | 69 | ok | ok | restart | own reader |
| AVR in-system programming (ISP) | [avr_isp.bn](../programs/avr_isp.bn) | 33 | ok | ok | by itself | sigrok: spi + avr_isp |
| Spy-Bi-Wire (MSP430) | [sbw.bn](../programs/sbw.bn) | 29 | ok | ok | - | own reader |
| AVR PDI (XMEGA programming) | [avr_pdi.bn](../programs/avr_pdi.bn) | 72 | ok | ok | by itself | sigrok: avr_pdi |
| AVR PDI with a BREAK | [avr_pdi.bn](../programs/avr_pdi.bn) | 72 | ok | ok | by itself | own reader |
| Sensirion SHT1x humidity sensor | [sht1x.bn](../programs/sht1x.bn) | 70 | ok | ok | restart | own reader |
| I2C with 10-bit addresses | [i2c.bn](../programs/i2c.bn) | 121 | ok | ok | by itself | sigrok: i2c |
| I2C memory with 16-bit address (24C32 to 24C512) | [eeprom_i2c.bn](../programs/eeprom_i2c.bn) | 67 | ok | ok | restart | sigrok: i2c + eeprom24xx |
| SCCB camera control | [sccb.bn](../programs/sccb.bn) | 59 | ok | ok | restart | sigrok: i2c |
| SCCB, a camera that never pulls the 9th bit low | [sccb.bn](../programs/sccb.bn) | 59 | ok | ok | restart | sigrok: i2c |
| Commodore serial bus (C64, 1541) | [iec.bn](../programs/iec.bn) | 92 | ok | ok | restart | sigrok: iec |
| PlayStation controller | [playstation.bn](../programs/playstation.bn) | 33 | ok | ok | by itself | sigrok: spi |
| AX.25 / HDLC with NRZI | [ax25.bn](../programs/ax25.bn) | 91 | ok | ok | by itself | own reader |
| LocalTalk (AppleTalk) | [localtalk.bn](../programs/localtalk.bn) | 254 | ok | ok | by itself | own reader |
| LonWorks TP/FT-10 | [lon.bn](../programs/lon.bn) | 94 | ok | ok | by itself | own reader |
| AES3 / S/PDIF digital audio, 48 kHz | [aes3.bn](../programs/aes3.bn) | 112 | ok | ok | - | sigrok: spdif |
| USB full speed, packets that end with a stuff bit | [usb_fs.bn](../programs/usb_fs.bn) | 197 | ok | ok | restart | own reader |
| USB 1.1 full speed (12 Mbit/s) | [usb_fs.bn](../programs/usb_fs.bn) | 197 | ok | ok | - | sigrok: usb_signalling + usb_packet |
| FlexRay, 10 Mbit/s | [flexray.bn](../programs/flexray.bn) | 132 | ok | ok | - | sigrok: flexray |
| FlexRay, 2.5 Mbit/s, longer frames | [flexray.bn](../programs/flexray.bn) | 132 | ok | ok | - | sigrok: flexray |
| SpaceWire, 10 Mbit/s | [spacewire.bn](../programs/spacewire.bn) | 97 | ok | ok | - | own reader |
| AS-Interface | [asi.bn](../programs/asi.bn) | 75 | ok | ok | by itself | own reader |
| SENT SPC car sensors | [spc.bn](../programs/spc.bn) | 53 | ok | ok | by itself | own reader |
| Maerklin-Motorola model trains | [motorola.bn](../programs/motorola.bn) | 63 | ok | ok | by itself | own reader |
| CAN FD, 500 kbit/s and 2 Mbit/s | [can_fd.bn](../programs/can_fd.bn) | 122 | ok | ok | - | sigrok: can |
| CAN FD, 500 kbit/s and 1 Mbit/s, 16 bytes | [can_fd.bn](../programs/can_fd.bn) | 122 | ok | ok | - | sigrok: can |
| RC6 infrared remote (mode 0) | [rc6.bn](../programs/rc6.bn) | 49 | ok | ok | by itself | sigrok: ir_rc6 |
| Samsung infrared remote (32 bits) | [ir_space.bn](../programs/ir_space.bn) | 41 | ok | ok | by itself | own reader |
| JVC infrared remote, repeat without leading burst | [ir_space.bn](../programs/ir_space.bn) | 40 | ok | ok | by itself | own reader |
| Kaseikyo infrared remote (Panasonic, 48 bits) | [ir_space.bn](../programs/ir_space.bn) | 41 | ok | ok | by itself | own reader |
| RCA infrared remote (12 bits and their inverse) | [ir_space.bn](../programs/ir_space.bn) | 41 | ok | ok | by itself | own reader |
| LEGO Power Functions infrared remote | [ir_space.bn](../programs/ir_space.bn) | 41 | ok | ok | by itself | own reader |
| Sharp / Denon infrared remote (frame and inverted frame) | [sharp.bn](../programs/sharp.bn) | 50 | ok | ok | restart | own reader |
| EV1527 433 MHz remote, receivers learn the clock | [ev1527.bn](../programs/ev1527.bn) | 33 | ok | ok | by itself | own reader |
| PT2262 433 MHz remote (tri-state digits) | [pt2262.bn](../programs/pt2262.bn) | 39 | ok | ok | by itself | sigrok: rc_encode |
| Nexa / Proove 433 MHz socket | [nexa.bn](../programs/nexa.bn) | 39 | ok | ok | by itself | own reader |
| Somfy RTS blinds | [somfy.bn](../programs/somfy.bn) | 43 | ok | ok | by itself | own reader |
| RC PPM sum signal (8 channels) | [ppm.bn](../programs/ppm.bn) | 26 | ok | ok | by itself | own reader |
| HC-SR04 ultrasonic distance sensor | [hcsr04.bn](../programs/hcsr04.bn) | 26 | ok | ok | by itself | own reader |
| ZACwire (TSic temperature sensors) | [zacwire.bn](../programs/zacwire.bn) | 34 | ok | ok | by itself | own reader |
| Morse code | [morse.bn](../programs/morse.bn) | 41 | ok | ok | by itself | sigrok: morse |
| DCF77 time signal (1000 times faster) | [dcf77.bn](../programs/dcf77.bn) | 66 | ok | ok | - | own reader |
| IRIG-B time code (100 times faster) | [irigb.bn](../programs/irigb.bn) | 64 | ok | ok | by itself | own reader |
| POCSAG radio pager (38400 baud, real ones have up to 2400) | [pocsag.bn](../programs/pocsag.bn) | 84 | ok | ok | by itself | own reader |
| Qi wireless charging messages | [qi.bn](../programs/qi.bn) | 84 | ok | ok | by itself | sigrok: qi |
| Magnetic stripe card (track 2), receivers learn the speed | [magstripe.bn](../programs/magstripe.bn) | 88 | ok | ok | by itself | own reader |
| EM4100 RFID tag (8 times faster) | [em4100.bn](../programs/em4100.bn) | 78 | ok | ok | by itself | sigrok: em4100 |
| FDX-B animal tag, ISO 11784 (4 times faster) | [fdxb.bn](../programs/fdxb.bn) | 111 | ok | ok | by itself | own reader |
| ISO 15693 reader (1 out of 4) | [iso15693.bn](../programs/iso15693.bn) | 93 | ok | ok | by itself | own reader |
| ISO 14443A reader (modified Miller) | [iso14443a.bn](../programs/iso14443a.bn) | 65 | ok | ok | by itself | sigrok: miller |
| STM8 SWIM debug port | [swim.bn](../programs/swim.bn) | 77 | ok | ok | restart | own reader |
| Apple Desktop Bus | [adb.bn](../programs/adb.bn) | 77 | ok | ok | restart | own reader |
| Bidirectional DShot600 | [bdshot.bn](../programs/bdshot.bn) | 68 | ok | ok | restart | own reader |
| S/PDIF / AES3 digital audio, 32 kHz | [spdif.bn](../programs/spdif.bn) | 148 | ok | ok | - | sigrok: spdif |
| S/PDIF, 48 kHz (one block of 8 bytes from the queue) | [spdif.bn](../programs/spdif.bn) | 148 | ok | ok | - | own reader |
| SAE J1708 truck bus | [j1708.bn](../programs/j1708.bn) | 63 | ok | ok | by itself | sigrok: uart |
| Baudot teletype, 5 bits, 1.5 stop bits (100 times faster than 45.45 baud) | [baudot.bn](../programs/baudot.bn) | 45 | ok | ok | by itself | sigrok: uart |
| SLIP packets (RFC 1055), byte stuffing | [slip.bn](../programs/slip.bn) | 66 | ok | ok | by itself | sigrok: uart |
| NMEA 0183 (GPS, ship instruments) with checksum | [nmea.bn](../programs/nmea.bn) | 87 | ok | ok | by itself | sigrok: uart |
| CRSF (Crossfire, ExpressLRS) with CRC-8 | [crsf.bn](../programs/crsf.bn) | 111 | ok | ok | by itself | sigrok: uart |
| FlySky iBUS with 16-bit checksum | [ibus.bn](../programs/ibus.bn) | 188 | ok | ok | by itself | sigrok: uart |
| FrSky S.Port telemetry, byte stuffing and checksum | [sport.bn](../programs/sport.bn) | 164 | ok | ok | restart | sigrok: uart |
| MDB vending machine bus, 9-bit bytes | [mdb.bn](../programs/mdb.bn) | 205 | ok | ok | restart | own reader |
| DSMR P1 smart meter port with CRC-16 | [dsmr_p1.bn](../programs/dsmr_p1.bn) | 95 | ok | ok | by itself | sigrok: uart |
| Profibus DP 1.5 Mbit/s | [profibus.bn](../programs/profibus.bn) | 93 | ok | ok | - | sigrok: uart |
| SDI-12 sensor bus (16 times faster than 1200 baud) | [sdi12.bn](../programs/sdi12.bn) | 64 | ok | ok | by itself | sigrok: uart |
| SAE J1850 PWM with in-frame response | [j1850_pwm.bn](../programs/j1850_pwm.bn) | 69 | ok | ok | by itself | own reader |
| PSI5 airbag sensors, three time slots | [psi5.bn](../programs/psi5.bn) | 73 | ok | ok | by itself | own reader |
| OpenTherm heating control (25 times faster than 1 kbit/s) | [opentherm.bn](../programs/opentherm.bn) | 68 | ok | ok | by itself | own reader |
| Modbus ASCII with LRC | [modbus_ascii.bn](../programs/modbus_ascii.bn) | 162 | ok | ok | by itself | sigrok: uart |
| ISO 9141-2 K-line, 5-baud wake-up (pauses 100 times shorter) | [kline.bn](../programs/kline.bn) | 256 | ok | ok | - | sigrok: uart |
| KWP2000 K-line, fast wake-up (pauses 25 times shorter) | [kline.bn](../programs/kline.bn) | 186 | ok | ok | - | sigrok: uart |
| Parallel bus, 3 data lines and clock | [parallel.bn](../programs/parallel.bn) | 18 | ok | ok | by itself | sigrok: parallel |
| SDA 2506 EEPROM | [sda2506.bn](../programs/sda2506.bn) | 45 | ok | ok | by itself | sigrok: sda2506 |
| T55xx RFID tag, write | [t55xx.bn](../programs/t55xx.bn) | 92 | ok | ok | by itself | sigrok: t55xx |
| EM4305 RFID tag (reader to tag) | [em4305.bn](../programs/em4305.bn) | 150 | ok | ok | by itself | sigrok: em4305 |
| DSI (lamps) | [dsi.bn](../programs/dsi.bn) | 31 | ok | ok | by itself | sigrok: dsi |

## Not a program: Ethernet

100 Mbit/s (RMII) and 10 Mbit/s (10BASE-T) have their own block, see [SPEC.md](SPEC.md), section 11. Tested by `sim/eth.cpp`.

## The programs

| Program | About |
|---|---|
| [adb.bn](../programs/adb.bn) | Apple Desktop Bus (keyboards and mice of old Macs) |
| [aes3.bn](../programs/aes3.bn) | AES3 / S/PDIF digital audio, 48 kHz, 16 bit stereo, 3.072 Mbit/s |
| [apa102.bn](../programs/apa102.bn) | APA102 / DotStar LED strip |
| [asi.bn](../programs/asi.bn) | AS-Interface (sensors and actuators on a yellow two-wire cable), 167 kbit/s |
| [autobaud.bn](../programs/autobaud.bn) | UART that learns its speed |
| [avr_isp.bn](../programs/avr_isp.bn) | AVR in-system programming (ISP) |
| [avr_pdi.bn](../programs/avr_pdi.bn) | AVR PDI: programming and debug port of XMEGA chips |
| [ax25.bn](../programs/ax25.bn) | AX.25 / HDLC with NRZI on one wire, 9600 bit/s (packet radio, between the TNC and the modem; also SDLC loops) |
| [baudot.bn](../programs/baudot.bn) | Teletype with the 5-bit Baudot code (ITA2) |
| [bdshot.bn](../programs/bdshot.bn) | Bidirectional DShot (drone motor controllers) |
| [biss_c.bn](../programs/biss_c.bn) | BiSS-C position encoder |
| [break_uart.bn](../programs/break_uart.bn) | Serial frames that start with a long low "break": DMX512 (stage lights) |
| [c2.bn](../programs/c2.bn) | Silicon Labs C2 |
| [can.bn](../programs/can.bn) | CAN 2.0 A and B: bit stuffing, CRC-15, arbitration, acknowledge, 11 and 29 bit identifiers |
| [can_fd.bn](../programs/can_fd.bn) | CAN FD with bit rate switch, 500 kbit/s then 2 Mbit/s |
| [cec.bn](../programs/cec.bn) | HDMI CEC (TV remote control bus) |
| [crsf.bn](../programs/crsf.bn) | CRSF (TBS Crossfire, ExpressLRS radio control) |
| [dali.bn](../programs/dali.bn) | DALI lighting bus |
| [dcc.bn](../programs/dcc.bn) | DCC model railway track signal |
| [dcf77.bn](../programs/dcf77.bn) | DCF77 time signal (radio clocks in Europe) |
| [dht.bn](../programs/dht.bn) | DHT22 / AM2302 humidity sensor |
| [ds1302.bn](../programs/ds1302.bn) | DS1302 clock chip |
| [dsi.bn](../programs/dsi.bn) | DSI, the Digital Serial Interface for lamps (Tridonic; the forerunner of DALI) |
| [dsmr_p1.bn](../programs/dsmr_p1.bn) | DSMR P1, the customer port of smart meters (Netherlands, Belgium, Luxembourg, Sweden) |
| [eeprom_i2c.bn](../programs/eeprom_i2c.bn) | I2C memory with a 16-bit address (24C32 to 24C512) |
| [em4100.bn](../programs/em4100.bn) | EM4100 / EM4102 RFID tag (125 kHz access cards) |
| [em4305.bn](../programs/em4305.bn) | EM4205/EM4305 |
| [endat.bn](../programs/endat.bn) | EnDat 2.1 / 2.2 position encoder (Heidenhain) |
| [ev1527.bn](../programs/ev1527.bn) | EV1527 learning-code remotes (433 MHz door sensors, key fobs) |
| [fdxb.bn](../programs/fdxb.bn) | FDX-B animal tag (ISO 11784/11785, pets and cattle, 134.2 kHz) |
| [flexray.bn](../programs/flexray.bn) | FlexRay frame of the static segment, 10 Mbit/s |
| [gameboy_link.bn](../programs/gameboy_link.bn) | Game Boy link cable |
| [hcsr04.bn](../programs/hcsr04.bn) | HC-SR04 ultrasonic distance sensor |
| [hdlc.bn](../programs/hdlc.bn) | HDLC / SDLC on two wires (clock, data) |
| [hdq.bn](../programs/hdq.bn) | One wire, every bit starts with a falling edge, a short low is a 1 and a long low is a 0 |
| [hx711.bn](../programs/hx711.bn) | HX711 scale chip |
| [i2c.bn](../programs/i2c.bn) | I2C, 7-bit addresses, repeated start, clock stretching, arbitration |
| [i2s.bn](../programs/i2s.bn) | Digital audio on three wires |
| [ibus.bn](../programs/ibus.bn) | FlySky iBUS (radio control receivers) |
| [iec.bn](../programs/iec.bn) | Commodore serial bus (IEC) |
| [ir_space.bn](../programs/ir_space.bn) | Infrared remotes with a burst of fixed length and a pause that is the bit (Samsung, JVC, Kaseikyo, RCA, LEGO), at the output of an IR receiver (idle high) |
| [irigb.bn](../programs/irigb.bn) | IRIG-B time code (B002, DC level) |
| [iso14443a.bn](../programs/iso14443a.bn) | ISO 14443A reader to card (MIFARE, NFC, 13.56 MHz), 106 kbit/s modified Miller code |
| [iso15693.bn](../programs/iso15693.bn) | ISO 15693 reader to tag (13.56 MHz vicinity cards), 1 out of 4 coding |
| [iso7816.bn](../programs/iso7816.bn) | ISO 7816-3 smart card, T = 0 |
| [j1708.bn](../programs/j1708.bn) | SAE J1708 truck bus (used by J1587) |
| [j1850.bn](../programs/j1850.bn) | SAE J1850 VPW (GM and Chrysler cars, 10.4 kbit/s) |
| [j1850_pwm.bn](../programs/j1850_pwm.bn) | SAE J1850 PWM (Ford cars, 41.6 kbit/s) |
| [jtag.bn](../programs/jtag.bn) | JTAG (IEEE 1149.1) |
| [kline.bn](../programs/kline.bn) | K-line, the diagnosis wire of cars |
| [lcd_9bit.bn](../programs/lcd_9bit.bn) | 9-bit SPI of small displays (ILI9341, ST7735 |
| [left_justified.bn](../programs/left_justified.bn) | Left-justified digital audio |
| [lin.bn](../programs/lin.bn) | LIN 2.x, complete frames |
| [localtalk.bn](../programs/localtalk.bn) | LocalTalk (AppleTalk, 230.4 kbit/s) |
| [lon.bn](../programs/lon.bn) | LonWorks TP/FT-10 (building automation), 78.125 kbit/s |
| [magstripe.bn](../programs/magstripe.bn) | Magnetic stripe cards, track 2 (ISO 7811) |
| [max7219.bn](../programs/max7219.bn) | MAX7219 / MAX7221 LED display driver |
| [mdb.bn](../programs/mdb.bn) | MDB / ICP, the bus in vending machines (coin changer, card reader) |
| [mdio.bn](../programs/mdio.bn) | MDIO, IEEE 802.3 clause 22 (Ethernet PHY registers) |
| [microwire.bn](../programs/microwire.bn) | Microwire (93Cxx EEPROMs) |
| [mil1553.bn](../programs/mil1553.bn) | MIL-STD-1553B (aircraft, spacecraft), 1 Mbit/s, on the two receiver wires of a transceiver (both low = quiet) |
| [modbus.bn](../programs/modbus.bn) | Modbus RTU. The program adds and checks the CRC, and finds the end of a frame by the silence |
| [modbus_ascii.bn](../programs/modbus_ascii.bn) | Modbus ASCII: 19200 baud, 7 data bits, even parity |
| [morse.bn](../programs/morse.bn) | Morse code |
| [motorola.bn](../programs/motorola.bn) | Maerklin-Motorola (digital model trains) |
| [nec.bn](../programs/nec.bn) | NEC infrared remote control, as seen at the output of an IR receiver (idle high) |
| [nexa.bn](../programs/nexa.bn) | Nexa / Proove / KaKu self-learning sockets (433 MHz) |
| [nmea.bn](../programs/nmea.bn) | NMEA 0183 (GPS receivers, ship instruments) |
| [onewire.bn](../programs/onewire.bn) | 1-Wire (Dallas/Maxim) |
| [opentherm.bn](../programs/opentherm.bn) | OpenTherm, thermostat (A, master) and boiler (B, slave) |
| [parallel.bn](../programs/parallel.bn) | Parallel bus with a clock |
| [pcm_short.bn](../programs/pcm_short.bn) | PCM telephone audio with short frame sync |
| [pdm.bn](../programs/pdm.bn) | PDM microphones |
| [pic_icsp.bn](../programs/pic_icsp.bn) | PIC in-circuit serial programming (ICSP) |
| [playstation.bn](../programs/playstation.bn) | PlayStation controller |
| [pocsag.bn](../programs/pocsag.bn) | POCSAG radio pager |
| [ppm.bn](../programs/ppm.bn) | RC PPM sum signal |
| [profibus.bn](../programs/profibus.bn) | Profibus DP, the fieldbus of many factories |
| [ps2.bn](../programs/ps2.bn) | PS/2 keyboard and mouse |
| [psi5.bn](../programs/psi5.bn) | PSI5, airbag and chassis sensors in cars (mode P10P-500/3L) |
| [pt2262.bn](../programs/pt2262.bn) | PT2262 remote control encoder (433 MHz sockets, garage doors) |
| [pulse_bits.bn](../programs/pulse_bits.bn) | One wire, every bit is one high pulse, long = 1, short = 0 |
| [pulse_uart.bn](../programs/pulse_uart.bn) | Serial line where a 0 is a short low pulse |
| [qi.bn](../programs/qi.bn) | Qi wireless charging, messages from the phone to the charger (the demodulated load signal) |
| [quad.bn](../programs/quad.bn) | Quadrature encoder (motors, knobs) |
| [rc5.bn](../programs/rc5.bn) | RC5 infrared |
| [rc6.bn](../programs/rc6.bn) | RC6 infrared, mode 0 |
| [s88.bn](../programs/s88.bn) | S88 feedback bus of model railways |
| [sbw.bn](../programs/sbw.bn) | Spy-Bi-Wire |
| [sccb.bn](../programs/sccb.bn) | SCCB, the control bus of OmniVision cameras |
| [sda2506.bn](../programs/sda2506.bn) | Siemens SDA 2506 |
| [sdcmd.bn](../programs/sdcmd.bn) | SD card / MMC command line |
| [sdi12.bn](../programs/sdi12.bn) | SDI-12, one-wire bus for soil, water and weather sensors |
| [sent.bn](../programs/sent.bn) | SENT (SAE J2716), car sensors |
| [servo.bn](../programs/servo.bn) | Servo / RC pulse |
| [sharp.bn](../programs/sharp.bn) | Sharp and Denon infrared |
| [shift595.bn](../programs/shift595.bn) | 74HC595 / 74HC165 shift register chain |
| [sht1x.bn](../programs/sht1x.bn) | Sensirion SHT1x / SHT7x humidity sensor |
| [sirc.bn](../programs/sirc.bn) | Sony SIRC infrared, 12 bits, as seen at the output of an IR receiver (idle high) |
| [slip.bn](../programs/slip.bn) | SLIP (RFC 1055) |
| [snes.bn](../programs/snes.bn) | NES / SNES controller |
| [somfy.bn](../programs/somfy.bn) | Somfy RTS blinds and awnings (433.42 MHz) |
| [spacewire.bn](../programs/spacewire.bn) | SpaceWire data-strobe link (space probes), 10 Mbit/s, one direction |
| [spc.bn](../programs/spc.bn) | SENT SPC (car sensors on one shared wire) |
| [spdif.bn](../programs/spdif.bn) | S/PDIF and AES3 digital audio |
| [spi.bn](../programs/spi.bn) | SPI mode 0, MSB first, full duplex |
| [spi_3wire.bn](../programs/spi_3wire.bn) | 3-wire SPI: one data wire for both directions, as on ADXL345 and LIS3DH motion sensors |
| [spi_cpha0.bn](../programs/spi_cpha0.bn) | SPI with CPHA = 0 and either clock polarity and bit order (mode 0 or 2, most or least significant bit first) |
| [spi_cpha1.bn](../programs/spi_cpha1.bn) | SPI with CPHA = 1 (modes 1 and 3) |
| [spi_dual.bn](../programs/spi_dual.bn) | Dual I/O flash read (command 0xBB) |
| [sport.bn](../programs/sport.bn) | FrSky S.Port telemetry (radio control) |
| [ssi.bn](../programs/ssi.bn) | SSI absolute encoder |
| [swd.bn](../programs/swd.bn) | ARM Serial Wire Debug |
| [swim.bn](../programs/swim.bn) | SWIM, the one-wire debug port of STM8 microcontrollers |
| [t55xx.bn](../programs/t55xx.bn) | T5557, T5567, ATA5577 ("T55xx") |
| [tdm.bn](../programs/tdm.bn) | TDM audio |
| [tlc5620.bn](../programs/tlc5620.bn) | TLC5620 four-channel DAC: 11-bit words {channel[1:0], range, value[7:0]}, taken at the falling clock edge |
| [tm1637.bn](../programs/tm1637.bn) | TM1637 display and key chip |
| [track2.bn](../programs/track2.bn) | Magnetic card reader, track 2 (ABA) |
| [two_wire_rz.bn](../programs/two_wire_rz.bn) | Two wires, a pulse on one of them is one bit |
| [uart.bn](../programs/uart.bn) | Serial line (UART) |
| [usb_fs.bn](../programs/usb_fs.bn) | USB 1.1 full speed, 12 Mbit/s |
| [usb_ls.bn](../programs/usb_ls.bn) | USB 1.1 low speed (1.5 Mbit/s) |
| [usbpd.bn](../programs/usbpd.bn) | USB Power Delivery on the CC wire |
| [ws2801.bn](../programs/ws2801.bn) | WS2801 LED driver chain |
| [xt_keyboard.bn](../programs/xt_keyboard.bn) | IBM PC/XT keyboard |
| [zacwire.bn](../programs/zacwire.bn) | ZACwire of the TSic temperature sensors (TSic 206, 306, ...) |
