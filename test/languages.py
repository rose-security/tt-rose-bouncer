"""The languages: what A and B send, what everybody must report, and what sigrok must read."""
ALL = []
def L(name, prog, us, want, a=(), b=(), **k): ALL.append(dict(name=name, prog=prog, us=us, want=want, a=a, b=b, **k))
def hexes(l): return [f'{x:02X}' for x in l]
par = lambda v, odd=0: (bin(v).count('1') + odd) & 1

M = list(b'Bouncer!\x00\xff\x55')
D = lambda l, t='data': [(t, v) for v in l]
def uart(name, title, baud, us, msg=M, sr='', **p):
    exp = hexes(msg) if p.get('BITS', 8) == 8 else hexes([m & 127 for m in msg])
    w = msg if p.get('BITS', 8) == 8 else [m & 127 | par(m & 127, p['PARITY'] == 2) << 7 for m in msg]
    L(name, 'uart', us, D(w), msg, params=dict(BAUD=baud, **p), title=title, down=['d'] if p.get('INV') else [], sigrok=(f'uart:rx={{d}}:baudrate={baud}' + sr, 'uart=rx-data', exp))
uart('uart-8n1', 'UART 8N1', 115200, 1200)
uart('uart-3M', 'UART at 3 Mbaud', 3000000, 150, step=0) if False else uart('uart-3M', 'UART at 3 Mbaud', 3000000, 150)
uart('uart-8e1', 'UART 8E1 (Modbus, M-Bus, UPDI)', 115200, 1300, PARITY=1, sr=':parity=even')
uart('uart-7o1', 'UART 7O1', 9600, 14000, PARITY=2, BITS=7, sr=':parity=odd:data_bits=7')
uart('sbus', 'SBUS (radio control): 100k 8E2 inverted', 100000, 1600, PARITY=1, STOP2=1, INV=1, sr=':parity=even:stop_bits=2.0:invert_rx=yes')
uart('midi', 'MIDI', 31250, 4200, [0x90, 0x3C, 0x64, 0x80, 0x3C, 0x00])

SB = (0x11, 0x22, 0x33, 0xC5); SA = (0xDE, 0xAD, 0x01, 0x80)
sp = [x for m, s in zip(SA, SB) for x in (('mosi', m), ('miso', s))] + [('end', 0)]
L('spi-mode0', 'spi', 60, sp, list(SA) + [(2, 0)], SB, params=dict(HALF=16), title='SPI mode 0', sigrok=('spi:clk={sck}:mosi={mosi}:miso={miso}:cs={cs}', 'spi=mosi-data:miso-data', tuple(hexes(SA + SB))))

i2w = [('addr', 0xA0), ('reg', 0x10), ('data', 0x55), ('addr', 0xA1), ('rdata', 0x77), ('rdata', 0x2C), ('end', 0)]
L('i2c', 'i2c', 700, i2w, [0xA0, 0x10, 0x55, (3, 0xFF), 0xA1, 0x00, 0xFF, (2, 0)], [0x77, 0x2C], rules={1: [('allow', 'addr', 0xA0, 0xFE)]}, rise=dict(sda=300, scl=300),
  sigrok=('i2c:scl={scl}:sda={sda}', 'i2c', ('Address write: 50', 'Data write: 10', 'Data write: 55', 'Start repeat', 'Address read: 50', 'Data read: 77', 'Data read: 2C', 'NACK', 'Stop')))
i2b = [0xA0, 0x10, 0x55, (2, 0), 0xA0, 0x11, 0x66, (2, 0), 0xA1, 0xFF, (2, 0), 0xA0, 0x12, (2, 0)]
L('i2c-back-to-back', 'i2c', 900, [('addr', 0xA0), ('reg', 0x10), ('data', 0x55), ('end', 0), ('addr', 0xA0), ('reg', 0x11), ('data', 0x66), ('end', 0), ('addr', 0xA1), ('rdata', 0x77), ('end', 0), ('addr', 0xA0), ('reg', 0x12), ('end', 0)], i2b, [0x77], params=dict(FREE=3), rise=dict(sda=300, scl=300),
  title='I2C, four transfers with the shortest legal pause (1.3 us)', sigrok=('i2c:scl={scl}:sda={sda}', 'i2c', ('Address write: 50', 'Data write: 10', 'Data write: 55', 'Stop', 'Address write: 50', 'Data write: 11', 'Data write: 66', 'Stop', 'Address read: 50', 'Data read: 77', 'Stop', 'Address write: 50', 'Data write: 12', 'Stop')))

dm = [0x00, 0x11, 0x80, 0xFF]
L('dmx512', 'break_uart', 900, [('break', 0)] + D(dm) + [('break', 0)] + D([0x17, 0x42]), [(1, 0)] + dm + [(1, 0), 0x17, 0x42], title='DMX512 stage lighting', params=dict(STOPS=2.5),
  sigrok=('dmx512:dmx={d}', 'dmx512=data', tuple(f'{v} / {hex(v)}' for v in dm)) )
def pid(i): return i | par(i & 0x17) << 6 | (par(i & 0x3A) ^ 1) << 7
def lsum(b):
    s = 0
    for v in b: s += v; s -= 255 * (s > 255)
    return ~s & 255
i1, i2 = pid(0x12), pid(0x25); c1, c2 = lsum([i1, 0x34, 0x56]), lsum([i2, 0xAB, 0xCD])
L('lin', 'lin', 11000, [('break', 0), ('id', i1), ('data', 0x34), ('data', 0x56), ('data', c1), ('break', 0), ('id', i2), ('data', 0xAB), ('data', 0xCD), ('data', c2)],
  [(1, 0), 0x55, i1, 0x34, 0x56, c1, (1, 0), 0x55, i2], [0xAB, 0xCD, c2], title='LIN car bus', rise=dict(d=2000), sigrok=('uart:rx={d}:baudrate=19200,lin', 'lin', ['Break condition', 'Sync', 'ID: 12 Parity: 2 (ok)', 'Data: 0x34', 'Data: 0x56', f'Checksum: 0x{c1:02X}', 'Break condition', 'Sync', 'ID: 25 Parity: 0 (ok)', 'Data: 0xAB', 'Data: 0xCD', f'Checksum: 0x{c2:02X}']))
L('onewire', 'onewire', 4500, [('reset', 1), ('byte', 0xCC), ('byte', 0xBE), ('byte', 0x91), ('byte', 0x05)], [(1, 0), 0xCC, 0xBE], [], title='1-Wire', rise=dict(dq=1000),
  bdelay=(3, [0x91, 0x05], [0xFF, 0xFF]), sigrok=('onewire_link:owr={dq},onewire_network', 'onewire_link', ['Reset', 'Presence: true'] + [f'Bit: {v >> i & 1}' for v in (0xCC, 0xBE, 0x91, 0x05) for i in range(8)]))
hum, tem = 652, 351; dh = [hum >> 8, hum & 255, tem >> 8, tem & 255]; dh.append(sum(dh) & 255)
L('dht22', 'dht', 7000, D(dh), [0], dh, title='DHT22 humidity sensor', rise=dict(d=1000), sigrok=('am230x:sda={d}', 'am230x=humidity:temperature:checksum', ['Humidity: 65.2 %', 'Temperature: 35.1 °C', 'Checksum: OK']))
nc = [0x04, 0xFB, 0x08, 0xF7]
L('ir-nec', 'nec', 85000, D(nc) + [('repeat', 0)], nc + [(1, 0)], step=500, title='NEC infrared remote', sigrok=('ir_nec:ir={d}', 'ir_nec=addr:cmd:repeat-code', ['Address: 0x04', 'Command: 0x08', 'Repeat code']))
L('ir-rc5', 'rc5', 30000, [('hi', 0b10010101), ('lo', 0b10011)], [0b10010101, 0b10011000], step=500, title='RC5 infrared remote', sigrok=('ir_rc5:ir={d}', 'ir_rc5=address:command', ['Address: 10 (Satellite TV receiver 2)', 'Command: 51 (Unknown)']))
L('dali', 'dali', 60000, [('addr', 0x03), ('cmd', 0xA0), ('answer', 0xC5), ('addr', 0xFE), ('cmd', 0x80)], [0x03, 0xA0, 0xFE, 0x80], [0xC5], step=500, title='DALI lighting', rise=dict(d=10000), sigrok=('dali:dali={d}', 'dali=raw:reply', ['Startbit: 1', 'Raw data: 03', 'Raw data: A0', 'Startbit: 1', 'Reply: C5', 'Reply: 197', 'Startbit: 1', 'Raw data: FE', 'Raw data: 80']))
rgb = [0x12, 0x80, 0xFF, 0x00, 0x55, 0xAA]
L('ws2812', 'pulse_bits', 450, D(rgb) + [('end', 0)], rgb + [(1, 0)], down=['d'], title='WS2812 LED strip', sigrok=('rgb_led_ws281x:din={d}', 'rgb_led_ws281x=rgb', ['#8012ff', '#5500aa']))
ds = 1046 << 1; ds = ds << 4 | (ds ^ ds >> 4 ^ ds >> 8) & 15
L('dshot600', 'pulse_bits', 200, D([ds >> 8, ds & 255]) + [('end', 0)], [ds >> 8, ds & 255, (1, 0)], down=['d'], title='DShot600 motor control', params=dict(T0H=625, T1H=1250, PERIOD=1667, RESET=40))
wg = 0b1_00010010_0011010001010110_0
L('wiegand26', 'two_wire_rz', 11000, D([wg >> 18, wg >> 10 & 255, wg >> 2 & 255]) + [('rest', wg & 3)], [wg >> 18, wg >> 10 & 255, wg >> 2 & 255, (wg & 3) << 6], title='Wiegand 26-bit door reader',
  sigrok=('wiegand:d0={p}:d1={n}', 'wiegand=bits', list(f'{wg:026b}')[:25]))   # the decoder prints a bit when the next one starts
ar = [0o205, 0x12, 0x34, 0x56]
L('arinc429', 'two_wire_rz', 1200, D(ar + ar), ar + ar, down=['p', 'n'], title='ARINC 429 aircraft bus, 100 kbit/s', params=dict(IDLE=0, PULSE=30, PERIOD=60, GAP=300, UNIT=6000000, BYTES=4, REST=0, LSB=1))

L('spi-mode1', 'spi_cpha1', 60, sp, list(SA) + [(2, 0)], SB, params=dict(HALF=16), down=['sck'], title='SPI mode 1', sigrok=('spi:clk={sck}:mosi={mosi}:miso={miso}:cs={cs}:cpha=1', 'spi=mosi-data:miso-data', tuple(hexes(SA + SB))))
L('spi-mode3', 'spi_cpha1', 60, sp, list(SA) + [(2, 0)], SB, params=dict(HALF=16, CPOL=1), title='SPI mode 3', sigrok=('spi:clk={sck}:mosi={mosi}:miso={miso}:cs={cs}:cpha=1:cpol=1', 'spi=mosi-data:miso-data', tuple(hexes(SA + SB))))
cid = 0x5A5; ext = 0x12345678 & 0x1FFFFFFF; hb = ext >> 18; lb = ext & 0x3FFFF
L('can', 'can', 900, [('id', cid >> 3), ('flags', (cid & 7) << 2), ('len', 3), ('data', 0), ('data', 0xFF), ('data', 0x3C), ('ok', 0),
                       ('id', hb >> 3), ('flags', (hb & 7) << 2 | 3), ('ext', lb >> 10), ('ext', lb >> 2 & 255), ('ext', (lb & 3) << 2), ('len', 1), ('data', 0xA7), ('ok', 0)],
  [cid >> 3, (cid & 7) << 5, 3 << 3, 0, 0xFF, 0x3C, hb >> 3, (hb & 7) << 5 | 3 << 3, lb >> 10, lb >> 2 & 255, (lb & 3) << 6, 1 << 3, 0xA7], title='CAN 2.0A/B, 500 kbit/s', rise=dict(c=50), rxstep=1,
  sigrok=('can:can_rx={c}:nominal_bitrate=500000', 'can=id:full-id:dlc:data:ack-slot:warnings', ['Identifier: 1445 (0x5a5)', 'Data length code: 3', 'Data byte 0: 0x00', 'Data byte 1: 0xff', 'Data byte 2: 0x3c', 'ACK slot: ACK', f'Identifier: {hb} ({hb:#x})', f'Full Identifier: {ext} ({ext:#x})', 'Data length code: 1', 'Data byte 0: 0xa7', 'ACK slot: ACK']))
def rq(ap, rd, a): v = 1 | ap << 1 | rd << 2 | (a >> 2 & 3) << 3; return v | par(v >> 1 & 15) << 5 | 0x80
L('swd', 'swd', 200, [('request', rq(0, 1, 0)), ('ack', 4)] + D([0x77, 0x14, 0xA0, 0x0B], 'rdata') + [('request', rq(0, 0, 4)), ('ack', 4)] + D([0, 0, 0, 0x50], 'wdata'),
  [rq(0, 1, 0), rq(0, 0, 4), 0, 0, 0, 0x50], [1, 0x77, 0x14, 0xA0, 0x0B, 1], title='ARM SWD', sigrok=('swd:swclk={clk}:swdio={dio}:strict_start=no', 'swd', ['IDCODE', 'OK', '0x0ba01477', 'W CTRL/STAT', 'OK', '0x50000000']))
def mh(op, phy, reg): v = 1 << 14 | op << 12 | phy << 7 | reg << 2 | 2; return [v >> 8, v & 255]
L('mdio', 'mdio', 200, [('head', mh(1, 5, 0x12)[0]), ('reg', 5 << 5 | 0x12)] + D([0xBE, 0xEF], 'wdata') + [('head', mh(2, 5, 3)[0]), ('reg', 5 << 5 | 3)] + D([0x12, 0x34], 'rdata'),
  mh(1, 5, 0x12) + [0xBE, 0xEF] + mh(2, 5, 3), [0x12, 0x34], title='MDIO (Ethernet PHY)', params=dict(HALF=20), sigrok=('mdio:mdc={mdc}:mdio={mdio}', 'mdio=decode', ['WRITE: BEEF PHYAD: 05 REGAD: 18', 'READ:  1234 PHYAD: 05 REGAD: 03']))
au = [0x12, 0x34, 0xAB, 0xCD, 0x80, 0x01, 0x7F, 0xFE]
L('i2s', 'i2s', 90, [(('left', 'left', 'right', 'right')[i % 4], v) for i, v in enumerate(au)], au, title='I2S audio', sigrok=('i2s:sck={sck}:ws={ws}:sd={sd}', 'i2s=left:right', ['Left channel: 00001234', 'Right channel: 0000abcd', 'Left channel: 00008001', 'Right channel: 00007ffe']))
L('ps2-command', 'ps2', 7500, [('command', 0xED), ('command', 0xF4), ('key', 0xFA)], [4000.0, 0xFA], [0xED, 0xF4], title='PS/2, the computer sends commands to the keyboard', rise=dict(clk=1000, dat=1000), step=50)
L('ps2', 'ps2', 8000, [('key', 0x1C), ('key', 0xF0), ('key', 0x1C)], [0x1C, 0xF0, 0x1C], title='PS/2 keyboard and mouse', rise=dict(clk=1000, dat=1000), step=50, sigrok=('ps2:clk={clk}:data={dat}', 'ps2=word', ('Data: 1c',)))   # sigrok's decoder drops the start bit of the second key: only the first one is compared
L('microwire', 'microwire', 120, [('head', 0x45), ('wdata', 0xCA), ('wdata', 0xFE), ('head', 0x85), ('rdata', 0x12), ('rdata', 0x34)], [0x45, 0xCA, 0xFE, 0x85], [0x12, 0x34], title='Microwire (93Cxx memory)', params=dict(HALF=30),
  sigrok=('microwire:cs={cs}:sk={sk}:si={di}:so={do},eeprom93xx:addresssize=6', 'eeprom93xx', ['Write word', 'Address: 0x0005', 'Data: 0xcafe', 'Read word', 'Address: 0x0005', 'Data: 0x1234']))
L('ir-sirc', 'sirc', 45000, [('command', 0x15 << 1), ('device', 0x01 << 3)], [0x15, 0x01], step=500, title='Sony SIRC infrared remote')

def tck(l): l = l + [(0, 0)] * (-len(l) % 8); b = [x for c in l for x in c]; return [int(''.join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8)]
def shift(v, n, st): return [(1, 0)] * (2 if st == 'ir' else 1) + [(0, 0)] * 2 + [(int(i == n - 1), v >> i & 1) for i in range(n)] + [(1, 0), (0, 0)]
jt = tck([(1, 0)] * 5 + [(0, 0)] + shift(0xE, 4, 'ir') + shift(0x3BA00477, 32, 'dr')); jd = [0xA5 ^ i * 29 & 255 for i in range(len(jt) // 2)]
sp2 = lambda v: [sum((v >> 7 - i & 1) << 7 - 2 * (i & 3) for i in r) for r in (range(4), range(4, 8))]
L('jtag', 'jtag', 260, [y for i, d in enumerate(jd) for y in (('in', jt[2 * i]), ('in', jt[2 * i + 1]), ('tdo', d))], jt, [x for d in jd for x in sp2(d)], params=dict(HALF=90), title='JTAG',
  sigrok=('jtag:tck={tck}:tms={tms}:tdi={tdi}:tdo={tdo}', 'jtag=bitstring-tdi', ['IR TDI: 1110 (0xe), 4 bits', 'DR TDI: 00111011101000000000010001110111 (0x3ba00477), 32 bits']))
def crc16(b):
    c = 0xFFFF
    for v in b:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return [c & 255, c >> 8]
mq, mr = [0x11, 0x03, 0x00, 0x6B, 0x00, 0x02], [0x11, 0x03, 0x04, 0xAE, 0x41, 0x56, 0x52]
L('modbus', 'modbus', 16000, D(mq + crc16(mq), 'req') + [('end', 1)] + D(mr + crc16(mr), 'resp') + [('end', 1)], mq + [(1, 0)], mr + [(1, 0)], step=100, title='Modbus RTU', sigrok=('uart:rx={d}:baudrate=19200,modbus:scchannel=RX:cschannel=RX', 'modbus', ('Function 3: Read Holding Registers', 'Start at address 0x6B / 30108', 'Read 2 units of data', 'CRC correct', 'Byte count: 4')))
L('hdq', 'hdq', 12000, [('cmd', 0x08), ('rdata', 0x35), ('cmd', 0x82), ('wdata', 0xC5)], [0x08, 0x82, 0xC5], [0x35], step=100, rise=dict(d=1000), title='HDQ battery gauge')
L('joybus', 'hdq', 330, [('cmd', 0x01)] + D([0x80, 0x10, 0x7F, 0xE0], 'rdata'), [0x01], [0x80, 0x10, 0x7F, 0xE0], rise=dict(d=100), title='Joybus (N64 / GameCube controller)',
  params=dict(UNIT=10000000, ONE=10, MID=20, ZERO=30, PER=40, BREAK=0, GAP=8, STOP=1, BBYTES=4, RW=0, LSB=0))
sn = [9, 0, 5, 10, 15, 3, 12, 1]
L('sent', 'sent', 1300, [('sync', 0)] + D(sn, 'nibble') + [('sync', 0)] + D([7], 'nibble'), [50] + [n + 6 for n in sn] + [50, 13, 6], quiet=[0], norm=dict(nibble=(8, -12)), title='SENT car sensors')
def servo_ok(o): return [round(float(x[:-1]), 2) if x[-1] == '%' else x for x in o] == [34.48, '2.9 ms', 44.12, '3.4 ms']      # 1.0 of 2.9 ms, 1.5 of 3.4 ms
sv = [0, 125, 255]
L('servo', 'servo', 14000, [x for v in sv for x in (('hi', 1000 + 4 * v >> 8), ('lo', (1000 + 4 * v & 255) // 4))], [v + 1 for v in sv], quiet=[0], norm=dict(lo=(4, 0)), down=['d'], params=dict(FRAME=4000), step=50, mhz=(60, 60.003, 59.997, 60.001, 60), title='Servo pulses', sigrok=('pwm:data={d}', 'pwm', servo_ok))   # crystal clocks: the pulse length is the message
qs = [0b00101101, 0b00101101, 0b00011110, 0b00000000]
L('quadrature', 'quad', 60, [('up', 0)] * 7 + [('up', 0)] + [('down', 0)] * 4, qs, quiet=[0], down=['a', 'b'], title='Quadrature encoder', sigrok=('graycode:d0={a}:d1={b}', 'graycode=count', ['0', '1', '2', '3', '4', '5', '6', '7', '8', '7', '6', '5']))
L('hx711', 'hx711', 140, D([0x12, 0x34, 0x56, 0x80, 0x00, 0x01]), [1, 1], [0x12, 0x34, 0x56, 0x80, 0x00, 0x01], title='HX711 scale')
L('ssi', 'ssi', 120, [('data', 0xB3), ('rest', 0b10110), ('data', 0x01), ('rest', 0b00001)], [0, 0], [0xB3, 0b10110000, 0x01, 0b00001000], title='SSI absolute encoder')
L('snes', 'snes', 500, D([0xEF, 0x7F, 0xFF, 0x3F]), [0, 0], [0xEF, 0x7F, 0xFF, 0x3F], title='NES / SNES controller', sigrok=('spi:clk={clk}:miso={d}:cs={latch}:wordsize=16', 'spi=miso-data', ['EF7F', 'FF3F']))
def crc16usb(b):
    c = 0xFFFF
    for v in b:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return [~c & 255, ~c >> 8 & 255]
get = [0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x08, 0x00]; dsc = [0x12, 0x01, 0x10, 0x01, 0xFF, 0xFF, 0xFF, 0x08]
pk = [[0x80, 0x2D, 0x00, 0x10], [0x80, 0xC3] + get + crc16usb(get), [0x80, 0xD2], [0x80, 0x69, 0x00, 0x10], [0x80, 0x4B] + dsc + crc16usb(dsc), [0x80, 0xD2]]
L('usb-ls', 'usb_ls', 600, [r for i, p in enumerate(pk) for r in D(p, 'bdata' if i in (2, 4) else 'adata') + [('end', 0)]], pk[0] + [(1, 0)] + pk[1] + [(1, 0x80), 150.0] + pk[3] + [(1, 0x80)] + pk[5] + [(1, 0)], [(1, 0)] + pk[2] + [(1, 0)] + pk[4] + [(1, 0)] + [(1, 0)],
  mute={0: ['adata'], 1: ['bdata']}, alias=dict(bdata='adata'), down=['dp'], title='USB 1.1 low speed', sigrok=('usb_signalling:dp={dp}:dm={dm}:signalling=low-speed,usb_packet:signalling=low-speed', 'usb_packet=packet-setup:packet-data0:packet-data1:packet-ack:packet-in', ['SETUP ADDR 0 EP 0', 'DATA0 [ 80 06 00 01 00 00 08 00 ]', 'ACK', 'IN ADDR 0 EP 0', 'DATA1 [ 12 01 10 01 FF FF FF 08 ]', 'ACK']))
L('cec', 'cec', 90000, [('data', 0x04), ('ack', 0), ('data', 0x82), ('ack', 0), ('data', 0x10), ('ack', 0)], [0x04, 0x82, (1, 0x10)], step=500, rise=dict(c=20000), title='HDMI CEC', norm={}, sigrok=('cec:cec={c}', 'cec', ('04:82:10', 'HDR: TV, Playback_1 | OPC: ACTIVE_SOURCE | OPS: 0x10 | R: ACK')))
ir = [0x00, 0x55, 0xFF, 0xA3]
L('irda', 'pulse_uart', 5000, D(ir), ir, step=100, title='IrDA SIR')
L('knx', 'pulse_uart', 6500, D([0xBC, 0x11, 0x01, 0x08]), [0xBC, 0x11, 0x01, 0x08], params=dict(PULSE=35, PARITY=1, STOP=3), step=100, title='KNX TP building bus')
hd = [0xFF, 0x03, 0xFF, 0x7E, 0x1F]
L('hdlc', 'hdlc', 130, D(hd) + [('end', 0)] + D([0xFC, 0xF8]) + [('end', 0)], hd + [(1, 0)] + [0xFC, 0xF8, (1, 0)], params=dict(HALF=30), title='HDLC / SDLC')
sc = [0x48, 0, 0, 1, 0xAA]; sd = [0x08, 0, 0, 1, 0xAA]; s2 = [0x51, 0, 0, 0x10, 0]; s3 = [0x11, 0, 0, 9, 0]
L('sdcard', 'sdcmd', 300, [r for c, d in ((sc, sd), (s2, s3)) for r in [('cmd', c[0])] + D(c[1:], 'arg') + [('crc', 1)] + D(d, 'resp') + [('crc', 1)]], sc + s2, sd + s3, params=dict(HALF=30), title='SD card command line',
  sigrok=('sdcard_sd:cmd={cmd}:clk={clk}', 'sdcard_sd', ('Command: SEND_IF_COND (8)', 'Argument: 0x000001aa', 'Argument: 0x00001000', 'Transmission: card')))
vp = [0x48, 0x6B, 0x10, 0xF1, 0x00, 0xFF, 0xDD]
L('j1850', 'j1850', 7000, D(vp) + [('end', 0)], vp + [(1, 0)], down=['d'], step=100, title='SAE J1850 VPW')
L('autobaud', 'autobaud', 1200, D(M), M, params=dict(BAUD=115200), pparams=dict(BAUD=9600), title='UART with automatic speed', sigrok=('uart:rx={d}:baudrate=115200', 'uart=rx-data', hexes([0x55] + M)))
L('tm1637', 'tm1637', 350, D([0x40]) + [('end', 0)] + D([0xC0, 0x3F, 0x06]) + [('end', 0)], [0x40, (2, 0), 0xC0, 0x3F, 0x06, (2, 0)], rise=dict(clk=200, dio=200), title='TM1637 display')
def crc8(b):
    c = 0
    for v in b:
        c ^= v
        for _ in range(8): c = (c << 1 ^ (7 if c & 0x80 else 0)) & 255
    return c
pr = [0xA0, 0x8D, 0xA1, 0x1A, 0x02]; pe = crc8(pr)
L('pmbus', 'i2c', 700, [('addr', 0xA0), ('reg', 0x8D), ('addr', 0xA1), ('rdata', 0x1A), ('rdata', 0x02), ('rdata', pe), ('end', 0)], [0xA0, 0x8D, (3, 0xFF), 0xA1, 0, 0, 0xFF, (2, 0)], [0x1A, 0x02, pe], params=dict(PEC=1), rise=dict(sda=300, scl=300),
  title='SMBus / PMBus with packet error code', sigrok=('i2c:scl={scl}:sda={sda}', 'i2c', ('Address write: 50', 'Data write: 8D', 'Address read: 50', 'Data read: 1A', 'Data read: 02', f'Data read: {pe:02X}')))
E5 = [0x1E, 0x09, 0x14, 0x15, 0x0A, 0x0B, 0x0E, 0x0F, 0x12, 0x13, 0x16, 0x17, 0x1A, 0x1B, 0x1C, 0x1D]
def pd(hdr, objs=()):
    import zlib
    b = bytes([hdr & 255, hdr >> 8]) + b''.join(o.to_bytes(4, 'little') for o in objs); b += zlib.crc32(b).to_bytes(4, 'little')
    sy = [0x18, 0x18, 0x18, 0x11] + [E5[n] for v in b for n in (v & 15, v >> 4)] + [0x0D]; bits = [s >> i & 1 for s in sy for i in range(5)]
    by = [int(''.join(map(str, (bits[i:i + 8] + [0] * 8)[:8])), 2) for i in range(0, len(bits), 8)]; return by[:-1] + [(1, by[-1])]
g1 = pd(0x0161, ()); g2 = pd(0x1161, (0x0801912C,))
L('usb-pd', 'usbpd', 2500, D(g1[:-1]) + [('last', 0)] + D(g2[:-1]) + [('last', 0)], g1 + g2, down=['cc'], title='USB Power Delivery (BMC)', sigrok=('usb_power_delivery:cc1={cc}', 'usb_power_delivery', ('SOP', 'H:0161', '(r2) SRC[0]: GOOD CRC', 'H:1161', 'EOP')))

L('dcc', 'dcc', 26000, D([0x03, 0x3F, 0x3C]) + [('end', 0)] + D([0xFF, 0x00, 0xFF]) + [('end', 0)], [0x03, 0x3F, (1, 0x3C), 0xFF, 0x00, (1, 0xFF)], down=['d'], step=100, title='DCC model railway')
L('iso7816', 'iso7816', 5700, D([0x3B, 0x65, 0x00, 0xFF]), [0x3B, 0x65, 0x00, 0xFF], rise=dict(d=1000), step=50, title='ISO 7816 smart card (T = 0)', sigrok=('uart:rx={d}:baudrate=10752:parity=even:stop_bits=2.0', 'uart=rx-data', hexes([0x3B, 0x65, 0x00, 0xFF])))
L('iso7816-error', 'iso7816', 3200, [('data', 0x3B), ('nack', 0), ('data', 0x3B), ('nack', 0)], [0x3B, 0x3B], params=dict(ODD=1), pparams=dict(ODD=0), rise=dict(d=1000), step=50, title='ISO 7816, wrong parity is answered with the error signal')
def w16(v, t): return [(t + 'h', v >> 8), (t + 'l', v & 255)]
cm, st = 5 << 11 | 1 << 10 | 3 << 5 | 2, 5 << 11; cr = 5 << 11 | 3 << 5 | 1
L('mil1553', 'mil1553', 260, w16(cm, 'cmd') + w16(st, 'status') + w16(0x1234, 'bdata') + w16(0xFFFF, 'bdata') + w16(cr, 'cmd') + w16(0xA5C3, 'adata') + w16(st, 'status'),
  [cm >> 8, cm & 255, (1, 0), 80.0, cr >> 8, cr & 255, 0xA5, 0xC3, (1, 0)], [st >> 8, 0, 0x12, 0x34, 0xFF, 0xFF, (1, 0), st >> 8, 0, (1, 0)], down=['p', 'n'], alias=dict(statush='cmdh', statusl='cmdl', bdatah='adatah', bdatal='adatal'), title='MIL-STD-1553B')

# More languages, one file per group. They use L, D, uart, hexes, par, crc8, crc16 ... from above. Each file has its own names.
import glob as _g, os as _o
for _f in sorted(_g.glob(_o.path.join(_o.path.dirname(_o.path.abspath(__file__)), 'lang_*.py'))): exec(compile(open(_f).read(), _f, 'exec'), dict(globals()))
