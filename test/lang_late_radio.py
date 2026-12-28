"""Radio and infrared languages, all as the digital signal before the transmitter or after the receiver ("baseband"). Executed inside languages.py (L, D, par, crc8, crc16, hexes are there).
Expected values are worked out here from the published frame formats, not with the programs."""
rev8 = lambda v: int(f'{v:08b}'[::-1], 2)
def pack(b): b = list(b) + [0] * (-len(b) % 8); return [int(''.join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8)]       # first bit = bit 7
def bits_msb(v, n): return [v >> n - 1 - i & 1 for i in range(n)]
def bits_lsb(v, n): return [v >> i & 1 for i in range(n)]
CRYSTAL = (60, 60.001, 59.999, 60.0005, 60)                        # MHz, up to 17 ppm apart from 60: only where the standard wants a clock as good as a crystal: ISO 14443 (the card counts the carrier), Z-Wave 27 ppm, Bluetooth 50 ppm, Mode S 0.05 us per pulse, EnOcean 0.1 %

# ---- weather sensors
def oregon(ch, roll, flags, temp, hum, post):                      # sensor code 1D20: temperature and humidity, 15 nibbles, then the sum of them, then 2 nibbles
    n = [0x1, 0xD, 0x2, 0x0, ch, roll & 15, roll >> 4, flags, abs(temp) % 10, abs(temp) // 10 % 10, abs(temp) // 100, 8 * (temp < 0), hum % 10, hum // 10, 0]
    return n + [sum(n) & 15, sum(n) >> 4 & 15] + post
o1, o2 = oregon(4, 0xB5, 0x8, 275, 63, [0x3, 0xE]), oregon(1, 0x6F, 0xC, -89, 41, [0xA, 0x1])
def nibs(m): return [('nibble', v << 4) for v in m] + [('end', 0)]
L('oregon', 'oregon', 42500, nibs(o1) + nibs(o2), [(int(i == 18), v) for m in (o1, o2) for i, v in enumerate(m)], step=200, down=['d'], params=dict(RATE=10240), title='Oregon Scientific 2.1 weather sensors, baseband (10 times faster)',
  sigrok=('ook:data={d},ook_oregon', 'ook_oregon=field:l2', ['Oregon v2.1 Preamble', 'Sync', 'SensorID: 1d20', 'Ch: 4', 'RollingCode: 5b', 'Flags1: 8', '5', '7', '2', '0', '3', '6', '0', '3', '4', '3', 'e', 'THGN123N,THGR122NX,THGN123N,THGR228N - Temp_Hum', 'Ch 3', 'Batt OK', '+27.5\u2103', 'Hum 63%', 'Checksum OK Calc 43 Rx 43 ',
  'Oregon v2.1 Preamble', 'Sync', 'SensorID: 1d20', 'Ch: 1', 'RollingCode: f6', 'Flags1: c', '9', '8', '0', '8', '1', '4', '0', '0', '5', 'a', '1', 'THGN123N,THGR122NX,THGN123N,THGR228N - Temp_Hum', 'Ch 1', 'Batt Low', '-8.9\u2103', 'Hum 41%', 'Checksum OK Calc 50 Rx 50 ']))

# ---- cards and tags
def crc5epc(bits):
    c = 0b01001
    for b in bits: c = (c << 1 & 31) ^ (0b01001 if (c >> 4 ^ b) & 1 else 0)
    return c
assert crc5epc(bits_msb(int.from_bytes(b'123456789', 'big'), 72)) == 0                                    # check value of the CRC catalogue (CRC-5/EPC-C1G2)
def query(trext, sel, session, target, q): b = [1, 0, 0, 0, 0, 0, 0, trext] + bits_msb(sel, 2) + bits_msb(session, 2) + [target] + bits_msb(q, 4); return pack(b), [('query', v) for v in pack(b)[:2]] + [('crc', b[16] << 5 | crc5epc(b))]
(g1, h1), (g2, h2), (g3, h3) = query(1, 0b01, 0b10, 1, 0b0001), query(0, 0b11, 0b00, 0, 0b1010), query(1, 0b00, 0b11, 0, 0b0000)
L('gen2', 'gen2', 2900, h1 + [('answer', 0x2C), ('answer', 0xA7)] + h2 + [('answer', 0xF0), ('answer', 0x35)] + h3 + [('none', 0)], g1 + g2 + g3, [0x2C, 0xA7, 0xF0, 0x35], step=20, down=['t'],
  pparams=dict(TRCAL=60), title='EPC Gen2 UHF RFID, Query and answer (100 kbit/s, the tag measures TRcal), baseband')
L('gen2-fast', 'gen2', 1250, h2 + [('answer', 0x19), ('answer', 0xE4)] + h1 + [('answer', 0x5E), ('answer', 0x83)], g2 + g1, [0x19, 0xE4, 0x5E, 0x83], step=10, down=['t'], params=dict(TARI=8000, TRCAL=33),
  title='EPC Gen2 UHF RFID, short Tari (8 us), answer with 242 kbit/s, baseband')
def crc_a(b):
    c = 0x6363
    for v in b:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0x8408 if c & 1 else 0)
    return [c & 255, c >> 8]
assert crc_a([0x50, 0x00]) == [0x57, 0xCD]                                                                # HLTA, a well-known frame
uid = [0xDE, 0xAD, 0x5B, 0x17]; uid.append(uid[0] ^ uid[1] ^ uid[2] ^ uid[3]); hl = [0x50, 0x00] + crc_a([0x50, 0x00])
# mhz: a real card takes its clock from the reader's carrier, so the time of its answer is exact
L('iso14443a-card', 'iso14443a_card', 2300, [('data', 0x26), ('short', 0)] + D([0x44, 0x00], 'card') + [('cardend', 0)] + D([0x93, 0x20]) + [('end', 0)] + D(uid, 'card') + [('cardend', 0)] + D(hl) + [('end', 0), ('none', 0)],
  [(1, 0x26), 0x93, 0x20, (1, 0)] + hl + [(1, 0)], [0x44, 0x00, (1, 0)] + uid + [(1, 0)], step=20, down=['s'], mhz=CRYSTAL,
  title='ISO 14443A card and reader: REQA, UID, HLTA, baseband with the 847.5 kHz subcarrier')

# ---- aircraft
def crc24(b, poly=0xFFF409, c=0):
    for v in b:
        c ^= v << 16
        for _ in range(8): c = (c << 1 ^ (poly if c & 0x800000 else 0)) & 0xFFFFFF
    return list(c.to_bytes(3, 'big'))
m1 = list(bytes.fromhex('8D406B902015A678D4D220')); assert crc24(m1) == [0xAA, 0x4B, 0xDA]                # the example of the book: a whole message is 8D406B902015A678D4D220AA4BDA
m2 = [11 << 3 | 5, 0x4C, 0xA2, 0xD1]; m3 = [18 << 3 | 2] + list(bytes.fromhex('3FE71B58C38216C1F50E'))    # an all-call reply (56 bits), and a message of format 18
def modes(m): return D(m) + D(crc24(m), 'parity') + [('ok', 1)]
L('adsb', 'adsb', 420, modes(m1) + modes(m2) + modes(m3), m1 + m2 + m3, down=['p'], mhz=CRYSTAL, title='Mode S / ADS-B aircraft transponder, baseband')
m4 = [20 << 3, 0x18, 0x38, 0xD7, 0x20, 0x3C, 0x51, 0xC3, 0x2C, 0xE0, 0x9B]; m5 = [4 << 3, 0x00, 0x17, 0xB9]                              # replies to a radar: formats 20 and 4
def address(m, icao): p = [x ^ y for x, y in zip(crc24(m), icao.to_bytes(3, 'big'))]; return m + p, D(m) + D(p, 'parity') + [('ok', 0)]    # the address is in the parity: the check cannot be right
(a4, v4), (a5, v5) = address(m4, 0x4CA2D1), address(m5, 0x3FE71B)
L('mode-s-address', 'adsb', 300, v4 + v5, a4 + a5, down=['p'], params=dict(ADDRESS=1), mhz=CRYSTAL, title='Mode S replies with address parity (made by the host), baseband')

# ---- remote controls
def keeloq(hop, serial, s3, s0, s1, s2, vlow, rpt):
    b = bits_lsb(hop, 32) + bits_lsb(serial, 28) + [s3, s0, s1, s2, vlow, rpt]; w = [sum(x << k for k, x in enumerate(b[i:i + 8])) for i in range(0, 66, 8)]
    return w, D(w[:8]) + [('last', sum(x << k for k, x in enumerate(b[58:])))]
(k1, w1), (k2, w2) = keeloq(0x9C3A51E7, 0x5B0D2A6, 0, 0, 1, 0, 0, 0), keeloq(0x9C3A51E7, 0x5B0D2A6, 0, 0, 1, 0, 0, 1)
L('keeloq', 'keeloq', 56000, w1 + w2, k1 + k2, step=200, down=['d'], params=dict(TE=100), pparams=dict(TE=400), title='KeeLoq code word (car keys, door openers), baseband, TE = 100 us, receivers measure TE')

# ---- building radio
def telegram(b): return D(b) + [('end', 1)]
e1 = [0xA5, 0x08, 0x5F, 0xE4, 0x0A, 0x01, 0x82, 0x5D, 0xAB, 0x80]; e2 = [0xD5, 0x09, 0x05, 0x13, 0xC7, 0x3E, 0x80]
L('enocean', 'enocean', 2600, telegram(e1 + [crc8(e1)]) + telegram(e2 + [crc8(e2)]), e1 + [(1, 0)] + e2 + [(1, 0)], step=20, down=['d'], mhz=CRYSTAL, title='EnOcean radio telegram (ERP1, hash = CRC-8), baseband')
e3 = e2[:-1] + [0x00]; e3.append(sum(e3) & 255); e4 = [0xF6, 0x50, 0xFE, 0xF7, 0x2B, 0x9D, 0x30]; e4.append(sum(e4) & 255)
L('enocean-sum', 'enocean', 2300, telegram(e3) + telegram(e4), e3[:-1] + [(1, e3[-1])] + e4[:-1] + [(1, e4[-1])], step=20, down=['d'], params=dict(CRC8=0), mhz=CRYSTAL, title='EnOcean radio telegram (ERP1, hash = sum, made by the host), baseband')
def zw(home, src, control, seq, dst, data=()):                     # -> what the host sends, and the whole frame with its checksum
    b = list(home.to_bytes(4, 'big')) + [src, control, seq, 10 + len(data), dst] + list(data); c = 0xFF
    for v in b: c ^= v
    return b, b + [c]
z1, f1 = zw(0xC5A2173E, 0x01, 0x41, 0x06, 0x0D, [0x25, 0x01, 0xFF]); z2, f2 = zw(0xC5A2173E, 0x0D, 0x03, 0x06, 0x01)       # switch on, acknowledge
z3, f3 = zw(0xC5A2173E, 0x01, 0x01, 0x07, 0xFF, [0x20, 0x02]); z4, f4 = zw(0xC5A2173E, 0x01, 0x41, 0x08, 0x2B, [0x25, 0x02])   # to all: no answer wanted. To a node that is not there
# mhz: G.9959 table 7-2 allows 27 ppm
L('zwave', 'zwave', 36000, D(f1, 'a') + [('ok', 1)] + D(f2, 'b') + [('ok', 1)] + D(f3, 'a') + [('ok', 1)] + D(f4, 'a') + [('ok', 1), ('none', 0)], z1 + z3 + z4, z2, step=100, down=['d'], mhz=CRYSTAL,
  title='Z-Wave frame and acknowledge (data rate R2, 40 kbit/s), baseband')

# ---- infrared
def rcmm(v, n): return [v >> i & 3 for i in range(n - 2, -1, -2)] + [(1, 0)], [('nibble', v >> i & 15) for i in range(n - 4, -1, -4)] + [('end', 0)]
r1_, r2_, r3_ = rcmm(0x91B, 12), rcmm(0x0E0D27, 24), rcmm(0x26C5F03A, 32)
L('rcmm', 'rcmm', 40000, r1_[1] + r2_[1] + r3_[1], r1_[0] + r2_[0] + r3_[0], step=100, title='RC-MM infrared remote (12, 24 and 32 bits)')
dk = [list(bytes.fromhex(s)) for s in ('11da2700c50000d7', '11da270042000054', '11da270000493c0050000006600000c180008e')]           # recorded from a real remote control
for s in dk: assert sum(s[:-1]) & 255 == s[-1]
L('daikin-ir', 'daikin_ir', 27000, [('start', 0)] + [r for s in dk for r in D(s) + [('end', 0)]], [x for s in dk for x in s + [(1, 0)]] + [(1, 0)], step=100, params=dict(SPEED=20), title='Daikin air conditioner infrared remote (280 bits, 20 times faster)')

# ---- cars
def crc8i(b, init):                                                # as crc8, with a start value
    for v in b:
        init ^= v
        for _ in range(8): init = (init << 1 ^ (7 if init & 0x80 else 0)) & 255
    return init
def tyre(ident, pressure, temp, status, state):
    b = list(ident.to_bytes(4, 'big')) + [status << 7 | pressure >> 1, (pressure & 1) << 7 | temp >> 1, (temp & 1) << 7 | state, pressure ^ 255]; return b, D(b) + [('crc', crc8i(b, 0x80)), ('ok', 1)]
(ty1, tw1), (ty2, tw2) = tyre(0xCAFEBABE, 0xBC, 0x41, 1, 0), tyre(0x35A7C41D, 0x9B, 0x3E, 0, 0x29)
assert ty1 == list(bytes.fromhex('cafebabede208043')) and crc8i(ty1, 0x80) == 0x0C                        # the example frame of txtpms: cafebabede2080430c
L('tpms', 'tpms', 18000, tw1 + tw2, ty1 + ty2, step=100, down=['d'], params=dict(HALF=52), pparams=dict(HALF=50), title='Tyre pressure sensor (Toyota, PMV-C210), baseband, sender 4 % slower than the receivers expect')

# ---- Bluetooth Low Energy. The whitening is the host's work, so it is done here
def ble_white(ch, n):                                              # x^7 + x^4 + 1, place 0 = 1, places 1 to 6 = channel, highest bit first
    r = [1] + bits_msb(ch, 6); out = []
    for _ in range(n): o = r[6]; out.append(o); r = [o] + r[:6]; r[4] ^= o
    return out
def ble_crc(bits, c):
    for x in bits: c = (c << 1 & 0xFFFFFF) ^ (0x65B if (c >> 23 ^ x) & 1 else 0)
    return c
def ble_start(ch, length):
    """START for ble_adv.bn: the start value which gives the whitened CRC of whitened bytes. The CRC of an all-zero packet, whitened, and then the division backwards"""
    n = 8 * (length + 2); w = ble_white(ch, n + 24); c = ble_crc([0] * n, 0x555555) ^ int(''.join(map(str, w[n:])), 2) ^ ble_crc(w[:n], 0)
    for _ in range(n): c = (c ^ 0x65B) >> 1 | 0x800000 if c & 1 else c >> 1
    return c
def ble(ch, pdu):
    """-> whitened bytes, and all bits on the air from the header to the CRC"""
    b = [x for v in pdu for x in bits_lsb(v, 8)]; b += bits_msb(ble_crc(b, 0x555555), 24); b = [x ^ y for x, y in zip(b, ble_white(ch, len(b)))]
    return [sum(x << k for k, x in enumerate(b[i:i + 8])) for i in range(0, 8 * len(pdu), 8)], b
adva = [0xA6, 0xA5, 0xA4, 0xA3, 0xA2, 0xC1]; sample = [0x42, 0x09] + adva + [1, 2, 3]                        # sample data 4.2.1: ADV_NONCONN_IND on channel 38.
# Its advertising data 01 02 03 is not a well-formed list (the length 3 at the end has nothing behind it), but this is the published packet, so it stays as it is
assert ''.join(map(str, ble(38, sample)[1])) == '0010100100110011010001111010000110111111101111101100001001110010010110001110010100110101111101111111001110100101'
def ble_setup(name, ch, pdus, us, title):
    q = [v for p in pdus for v in ble(ch, p)[0]]; n = len(pdus[0]); assert all(len(p) == n and p[1] == n - 2 for p in pdus)
    L(name, 'ble_adv', us, [r for p in pdus for r in D(ble(ch, p)[0]) + [('ok', 1)]], q, step=20, down=['d'], mhz=CRYSTAL, params=dict(LEN=n - 2, START=ble_start(ch, n - 2)), title=title)
ble_setup('ble-adv', 38, [sample, [0x42, 0x09] + adva + [0x02, 0x0A, 0xF4]], 700, 'Bluetooth LE advertising packet (channel 38), baseband, whitening by the host')
ble_setup('ble-adv-name', 37, [[0x40, 0x14] + adva + [2, 1, 6, 10, 9] + list(b'Bouncer!!')], 480, 'Bluetooth LE advertising packet with a name (channel 37), baseband, whitening by the host')
