# Serial languages, second group. Run inside languages.py: L, D, uart, par, crc8, crc16, hexes come from there.
import bisect
neg = lambda b: -sum(b) & 255
rev8 = lambda v: int(f'{v & 255:08b}'[::-1], 2)
def last(b): return list(b[:-1]) + [(1, b[-1])]                 # the last byte of a frame has select 1

# Checks that read the wires on their own (from the edges, in microseconds): pauses and bit times, which the records do not show.
def near(x, y, tol): return abs(x - y) <= tol
def level(ed):
    ts = [t / 1000 for t, v in ed]
    return lambda t: ed[max(bisect.bisect_right(ts, t) - 1, 0)][1]
def chars(ed, bit, n=10, idle=1):
    """characters of n bits (start bit to stop bit) -> [(time of the start bit, end of the stop bit, bits between them)]; a bad stop bit gives None"""
    at = level(ed); out = []; end = -1e9
    for t, v in ed:
        t /= 1000
        if v != idle and t > end:
            b = [at(t + (i + .5) * bit) ^ idle ^ 1 for i in range(n)]; end = t + (n - .5) * bit
            out.append((t, t + n * bit, sum(x << i for i, x in enumerate(b[1:-1])) if b[-1] else None))
    return out
def pauses(ch, bit, rules):
    """rules: [(index of a character, shortest, longest pause before it)] in bits"""
    for i, lo, hi in rules:
        g = (ch[i][0] - ch[i - 1][1]) / bit
        if not lo - .3 <= g <= hi + .3: return f'the pause before character {i} is {g:.1f} bits, not {lo} to {hi}'


j1 = [44, 23, 61, 114, 62]; j1.append(neg(j1)); assert j1[-1] == 208      # the example of kvaser.com
j2 = [0x80, 0x54, 0xFF, 0x00]; j2.append(neg(j2) ^ 0x10)                  # wrong checksum
def j1708_check(b, net): return pauses(chars(b.edges(net['d']), 1e6 / 9600), 1e6 / 9600, [(i, 0, 2) for i in range(1, 11) if i != 6] + [(6, 18, 20)])       # priority 4: 10 + 2 * 4 bits
L('j1708', 'j1708', 16500, D(j1) + [('end', 1)] + D(j2) + [('end', 0)], last(j1) + last(j2), title='SAE J1708 truck bus', rise=dict(d=1000), step=100,
  check=j1708_check,
  sigrok=('uart:rx={d}:baudrate=9600', 'uart=rx-data', hexes(j1 + j2)))

# RYRY 21 (figures) and back to letters. ITA2: R = 01010, Y = 10101 (bit 0 first), 2 = 11001 = W, 1 = 11101 = Q
LT, FG, SPC = 0x1F, 0x1B, 0x04
bd = [LT, 0x0A, 0x15, SPC, FG, 0x13, 0x17, SPC, LT, 0x0A, 0x00]; bw = []; fig = 0
for c in bd:
    if c in (LT, FG): fig = int(c == FG); bw.append(('shift', fig))
    else: bw.append((('letter', 'figure')[fig], 0xE0 | c))
L('baudot', 'baudot', 20500, bw, bd, title='Baudot teletype, 5 bits, 1.5 stop bits (100 times faster than 45.45 baud)', params=dict(BIT=220), step=100,
  sigrok=('uart:rx={d}:baudrate=4545:data_bits=5:stop_bits=1.5', 'uart=rx-data', hexes(bd)))

s1 = [0x45, 0xC0, 0x00, 0xDB, 0xDC, 0x03, 0xC0]; s2 = [0xDB, 0xDD, 0xFF]
slip = lambda p: [0xC0] + [x for v in p for x in {0xC0: (0xDB, 0xDC), 0xDB: (0xDB, 0xDD)}.get(v, (v,))] + [0xC0]
L('slip', 'slip', 2300, D(s1) + [('end', 0)] + D(s2) + [('end', 0)], s1 + [(1, 0)] + s2 + [(1, 0)], title='SLIP packets (RFC 1055), byte stuffing',
  sigrok=('uart:rx={d}:baudrate=115200', 'uart=rx-data', hexes(slip(s1) + slip(s2))))

def nmea(t):
    x = 0
    for c in t: x ^= ord(c)
    return f'{x:02X}'
assert nmea('GPGGA,204502.00,5106.9813,N,11402.2921,W,1,09,0.9,1065.02,M,-16.27,M,,') == '6F'      # a published example
n1 = 'HEHDT,274.0,T'; n2 = 'IIMTW,9,C'
ns = [f'${n1}*{nmea(n1)}\r\n', f'!{n2}*{nmea(n2)[0]}{int(nmea(n2)[1], 16) ^ 1:X}\r\n']
nw = [x for t, ok in zip(ns, (1, 0)) for x in D(t[:-2].encode(), 'char') + [('sum', ok)] + D(b'\r\n', 'char')]
L('nmea', 'nmea', 73000, nw, ''.join(ns).encode(), title='NMEA 0183 (GPS, ship instruments) with checksum', step=500, sigrok=('uart:rx={d}:baudrate=4800', 'uart=rx-data', hexes(''.join(ns).encode())))

def crcd5(b):                                                   # CRC-8/DVB-S2 the usual way: bit 7 first
    c = 0
    for v in b:
        c ^= v
        for _ in range(8): c = (c << 1 ^ (0xD5 if c & 0x80 else 0)) & 255
    return c
assert crcd5(b'123456789') == 0xBC                             # the check value in the CRC catalogue
ch = sum((172 + i * 109) << 11 * i for i in range(16)).to_bytes(22, 'little')      # 16 channels of 11 bits
cf = [[0x16, *ch], [0x08, 0, 0x7C, 0x01, 0x2C, 0, 0x04, 0xB0, 0x5A], [0x7E]]
L('crsf', 'crsf', 1050, [r for f in cf for r in [('sync', 0xC8), ('len', len(f) + 1)] + D(f) + [('crc', crcd5(f)), ('ok', 1)]], [x for f in cf for x in [0xC8, len(f) + 1] + f], title='CRSF (Crossfire, ExpressLRS) with CRC-8',
  sigrok=('uart:rx={d}:baudrate=416666', 'uart=rx-data', hexes([x for f in cf for x in [0xC8, len(f) + 1] + f + [crcd5(f)]])))

ib1 = bytes.fromhex('2040DB05DC055405DC05E803D007D205E803DC05DC05DC05DC05DC05DC05DAF3')      # the example frame of parse_rc_ibus
assert 0xFFFF - sum(ib1[:30]) == int.from_bytes(ib1[30:], 'little')
ib2 = bytes([0x20, 0x40] + [255] * 28); ib2 += (0xFFFF - sum(ib2)).to_bytes(2, 'little'); ib3 = bytearray(ib1); ib3[5] ^= 1
ib4 = bytearray(ib1); ib4[31] ^= 0x80                           # ends with a wrong 0, and the next frame follows at once
L('ibus', 'ibus', 15000, D(ib1) + [('ok', 1)] + D(ib2) + [('ok', 1)] + D(ib3) + [('ok', 0)] + D(ib4) + [('ok', 0)] + D(ib1) + [('ok', 1)], [0x55, *ib1, *ib2, *ib3, *ib4, *ib1], title='FlySky iBUS with 16-bit checksum',
  sigrok=('uart:rx={d}:baudrate=115200', 'uart=rx-data', hexes([0x55, *ib1, *ib2, *ib3, *ib4, *ib1])))

def sport(b):                                                   # the check byte makes the sum 0xFF, with every carry added back in
    s = 0
    for v in b: s += v; s = (s & 255) + (s >> 8)
    return 0xFF - s
def stuff(b): return [x for v in b for x in ((0x7D, v ^ 0x20) if v in (0x7D, 0x7E) else (v,))]
sp1 = [0x10, 0x00, 0x02, 0x7E, 0x7D, 0x00, 0x01]; sp1.append(sport(sp1))
sp2 = [0x10, 0x10, 0x01, 0xFF, 0xFF, 0x34, 0x12]; sp2.append(sport(sp2) ^ 4)
assert sport([0, 0, 0, 0, 0, 0, 0]) == 0xFF                     # the "empty" answer of Betaflight ends with 0xFF
def sport_check(b, net): return pauses(chars(b.edges(net['d']), 1e6 / 57600, idle=0), 1e6 / 57600, [(1, 0, 1), (2, 500 * .0576, 700 * .0576)])         # the answer starts 0.5 ms after the poll
L('sport', 'sport', 9500, [('poll', 0xA1)] + D(sp1) + [('ok', 1), ('poll', 0x22)] + D(sp2) + [('ok', 0), ('poll', 0x83), ('none', 0)], [0xA1, 0x22, 0x83], sp1 + sp2,
  title='FrSky S.Port telemetry, byte stuffing and checksum', down=['d'], check=sport_check,
  sigrok=('uart:rx={d}:baudrate=57600:invert_rx=yes', 'uart=rx-data', hexes([0x7E, 0xA1] + stuff(sp1) + [0x7E, 0x22] + stuff(sp2) + [0x7E, 0x83])))

su = lambda b: sum(b) & 255
m1 = [0x02, 0x00, 0x01, 0x05, 0x02, 0x00, 0x07, 0x01, 0x02, 0x05, 0x14, 0xFF]; assert su(m1) == 0x2C          # the example of the MDB specification
m2 = [0x0B, 0x5A]; m3 = [0x08]; mr = [0x81, 0xFE, 0x33]
mw = [('addr', m1[0])] + D(m1[1:] + [su(m1)]) + [('sum', 1), ('last', 0)]
mw += [('addr', m2[0])] + D(m2[1:] + [su(m2)]) + [('sum', 1)] + D(mr, 'answer') + [('last', su(mr)), ('sum', 1), ('ack', 0)]
mw += [('addr', m3[0])] + D([m3[0] ^ 1]) + [('sum', 0), ('none', 0)]
mw += [('addr', m3[0])] + D([su(m3)]) + [('sum', 1), ('last', 0xFF)]          # B has kept its NAK for the next block
def mdb_check(b, net):
    bit = 1e6 / 9600; tx, rx = (chars(b.edges(net[w]), bit, 11) for w in ('mtx', 'mrx'))
    ex = [m1 + [su(m1)], m2 + [su(m2)], [0x00], m3 + [m3[0] ^ 1], m3 + [su(m3)]]; ex = [x | (i == 0 and len(f) > 1) << 8 for f in ex for i, x in enumerate(f)]      # ninth bit 1 = address
    er = [0x100] + mr + [0x100 | su(mr), 0x1FF]                                      # ninth bit 1 = the last byte
    if [c for _, _, c in tx] != ex: return f'the master says {[hex(c or 0) for _, _, c in tx]}'
    if [c for _, _, c in rx] != er: return f'the device says {[hex(c or 0) for _, _, c in rx]}'
    for t, e, c in rx:
        g = t - max(x for _, x, _ in tx + rx if x <= t + 1)
        if g > (5000 if t == rx[0][0] else 5000): return f'an answer came after {g:.0f} us'
    for (_, e, _), (t, _, c) in zip(tx, tx[1:]):
        if c < 0x100 and not any(e < x[0] < t for x in rx) and t - e > 1000: return f'{t - e:.0f} us between two bytes'
L('mdb', 'mdb', 53000, mw, last(m1 + [su(m1)]) + last(m2 + [su(m2)]) + [0x00] + last(m3 + [m3[0] ^ 1]) + last(m3 + [su(m3)]), [(1, 0x00)] + last(mr + [su(mr)]) + [(1, 0xFF)], title='MDB vending machine bus, 9-bit bytes', step=200, check=mdb_check)

def crca(b, c=0):                                               # CRC-16/ARC: bit 0 first, polynomial 0x8005 mirrored
    for v in b:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return c
assert crca(b'123456789') == 0xBB3D                            # the check value in the CRC catalogue
dt = [b'/ISk5\\2MT382-1000\r\n\r\n1-0:1.7.0(01.193*kW)\r\n!', b'/ISk5\\2MT382-1000\r\n\r\n1-0:1.7.0(00.250*kW)\r\n!']
dt = [t + f'{crca(t) ^ x:04X}\r\n'.encode() for t, x in zip(dt, (0, 0x0100))]
L('dsmr-p1', 'dsmr_p1', 10400, [r for t, ok in zip(dt, (1, 0)) for r in D(t[:-2], 'char') + [('crc', ok)] + D(b'\r\n', 'char')], b''.join(dt), [0, 0], title='DSMR P1 smart meter port with CRC-16', down=['d', 'req'],
  sigrok=('uart:rx={d}:baudrate=115200:invert_rx=yes', 'uart=rx-data', hexes(b''.join(dt))))

def sd1(da, sa, fc): b = [da, sa, fc]; return [0x10] + b + [su(b), 0x16]
def sd2(da, sa, fc, *d): b = [da, sa, fc, *d]; return [0x68, len(b), len(b), 0x68] + b + [su(b), 0x16]
assert sd1(0x22, 0x02, 0x49) == [0x10, 0x22, 0x02, 0x49, 0x6D, 0x16]      # a telegram in the tests of profirust
pt = [(sd1(5, 2, 0x49), sd1(2, 5, 0x00)), ([0xDC, 0x02, 0x02], None), (sd2(5, 2, 0x5D, 0xA5, 0x16, 0xDC), sd2(2, 5, 0x08, 0x00, 0xFF)), (sd2(5, 2, 0x7D, 0x33), [0xE5]), (sd1(9, 2, 0x49), [])]
pw = []
for q, r in pt:
    pw += D(q, 'req') + [('end', 1)]
    if r: pw += D(r, 'resp') + [('end', 1)]
    elif r == []: pw += [('none', 0)]
def pb_check(b, net):
    i = 0; r = []
    for q, a in pt:
        for n, x, lo, hi in ((0, q, 33, 400), (1, a or [], 11, 300)):
            r += [(i + k, *((lo, hi) if k == 0 else (0, .1))) for k in range(len(x)) if i + k]; i += len(x)
    return pauses(chars(b.edges(net['d']), 1 / 1.5, 11), 1 / 1.5, r)
L('profibus', 'profibus', 960, pw, [x for q, r in pt for x in last(q)], [x for q, r in pt if r for x in last(r)], title='Profibus DP 1.5 Mbit/s', step=5, check=pb_check,
  sigrok=('uart:rx={d}:baudrate=1500000:parity=even', 'uart=rx-data', hexes([x for q, r in pt for x in q + (r or [])])))

def sdicrc(t):                                                  # the CRC that a sensor adds: three printable characters
    c = crca(t); return bytes([0x40 | c >> 12, 0x40 | c >> 6 & 63, 0x40 | c & 63])
assert sdicrc(b'0+3.14') == b'OqZ'                              # the example of the specification
sq = [(b'0C!', b'000502\r\n'), (b'0D0!', b'0+3.14' + sdicrc(b'0+3.14') + b'\r\n'), (b'3I!', b'')]
sw = [r for q, a in sq for r in [('break', 0)] + D(q, 'cmd') + (D(a, 'resp') or [('none', 0)])]
def sdi_check(b, net):
    bit = 1e6 / 19200; ed = b.edges(net['d']); hi = [(t / 1000, (u - t) / 1000 / bit) for (t, v), (u, _) in zip(ed, ed[1:]) if v]; br = [(t, n) for t, n in hi if n > 10.5]
    if len(br) != 3 or min(n for t, n in br) < 14.4: return f'breaks: {br}'
    ch = chars([e for e in ed if not any(near(e[0] / 1000, t, 1) or near(e[0] / 1000, t + n * bit, 1) for t, n in br)], bit, 10, idle=0); k = 0
    for (t, n), (q, a) in zip(br, sq):
        if ch[k][0] - t - n * bit < 10 * bit: return 'the wait after a break is too short'
        k += len(q)
        if a and not 10 * bit <= ch[k][0] - ch[k - 1][1] <= 18 * bit: return f'the answer came after {(ch[k][0] - ch[k - 1][1]) / bit:.1f} bits'
        k += len(a)
L('sdi12', 'sdi12', 24000, sw, [x for q, a in sq for x in [(1, 0)] + list(q)], b''.join(a for q, a in sq), title='SDI-12 sensor bus (16 times faster than 1200 baud)', params=dict(BAUD=19200), down=['d'], step=200, check=sdi_check,
  sigrok=('uart:rx={d}:baudrate=19200:data_bits=7:parity=even:invert_rx=yes', 'uart=rx-data', hexes([x for q, a in sq for x in b'\0' + q + a])))      # a break looks like a 0 character

def crcj(b):                                                    # CRC-8/SAE-J1850
    c = 0xFF
    for v in b:
        c ^= v
        for _ in range(8): c = (c << 1 ^ (0x1D if c & 0x80 else 0)) & 255
    return c ^ 0xFF
assert crcj(b'123456789') == 0x4B                              # the check value in the CRC catalogue
jp = [([0xC4, 0x10, 0xF5, 0x12, 0x34], 0x10), ([0x61, 0x6A, 0xF1, 0x01, 0x00], 0xFF), ([0x84, 0xFF, 0x01], None)]
def pwm_check(b, net):                                           # the wires rise in 0.5 us, behind the chip in the middle a pulse is two rise times longer: 1 us
    ed = b.edges(net['b']); low = [(t / 1000, (u - t) / 1000) for (t, v), (u, _) in zip(ed, ed[1:]) if not v]; end = -1e9; k = -1; got = []
    for f, i in jp:
        k += 1; t, w = low[k]
        if t - end < 96 or not -1 < w - 32 < 1.5: return f'start of frame after {t - end:.1f} us, {w:.1f} us long'
        by = f + [crcj(f)]; at = t + 48
        for n, x in enumerate(by + ([] if i is None else [i])):
            if n == len(by): at += 24                                              # the answer starts 48 us after the last bit
            for j in range(7, -1, -1):
                k += 1; t, w = low[k]
                if not near(t, at, 1.5) or not -1 < w - (8 if x >> j & 1 else 16) < 1.5: return f'byte {n} bit {j}: {w:.1f} us at {t - at:+.1f} us'
                at = t + 24
        end = t
L('j1850-pwm', 'j1850_pwm', 5400, [r for f, i in jp for r in D(f + [crcj(f)]) + [('crc', 1)] + ([] if i is None else [('ifr', i)])], [x for f, i in jp for x in f + [(1, 0)]], [i for f, i in jp if i is not None],
  title='SAE J1850 PWM with in-frame response', rise=dict(b=500), step=20, check=pwm_check)

ps = [[0x155, None, 0x3FF], [0x201, 0x0FE, 0x000]]                # two sync pulses, three slots each

# Manchester
def manch(ed, bit, nbits):
    """ed: [(us, level)] from the first active edge of a frame. A level pair (v, not v) is a bit v. -> bits, time of the end"""
    t0 = ed[0][0]; at = level([(t * 1000, v) for t, v in ed]); r = []
    for i in range(nbits):
        x, y = at(t0 + (i + .25) * bit), at(t0 + (i + .75) * bit)
        if x == y: return None, None
        r.append(x)
    return r, t0 + nbits * bit
def frames(ed, quiet):
    """cut the edges of an idle-low wire into frames with at least `quiet` us of rest between them"""
    out = []; last = -1e9
    for t, v in ed:
        t /= 1000
        if v and (not out or t - last > quiet): out.append([])
        if out: out[-1].append((t, v))
        last = t
    return out
def psi5_check(b, net):
    pulses = [t / 1000 for t, v in b.edges(net['sync']) if v]; got = []
    for f in frames(b.edges(net['d']), 12):                     # a frame starts in the middle of its first bit
        f = [(f[0][0] - 4, 0)] + f; r, e = manch(f, 8, 13); t0 = f[0][0]; p = max(x for x in pulses if x <= t0)
        if r is None or r[:2] != [0, 0] or sum(r[2:]) & 1: return f'bad PSI5 frame at {t0:.1f} us: {r}'
        slot = min(range(3), key=lambda i: abs(t0 - p - (44, 181.3, 328.9)[i]))
        if not near(t0 - p, (44, 181.3, 328.9)[slot], 4): return f'slot {slot + 1} starts {t0 - p:.1f} us after the pulse'
        got.append((pulses.index(p), slot, sum(x << i for i, x in enumerate(r[2:12]))))
    exp = [(i, j, v) for i, p in enumerate(ps) for j, v in enumerate(p) if v is not None]
    if not near(pulses[1] - pulses[0], 500, 5): return f'sync period {pulses[1] - pulses[0]:.1f} us'
    if got != exp: return f'the wires say {got}, expected {exp}'
L('psi5', 'psi5', 1050, [r for p in ps for r in [('sync', 0)] + [x for v in p for x in ([('none', 0)] if v is None else [('low', v & 255), ('high', v >> 8)])]], [0, 0],
  [x for p in ps for v in p for x in ([(1, 0)] if v is None else [v & 255, v >> 8])], title='PSI5 airbag sensors, three time slots', down=['sync', 'd'], step=20, check=psi5_check)

def ot(mt, did, val):                                           # a frame of OpenTherm: parity, type, 0000, data id, value
    f = mt << 28 | did << 16 | val; return list((f | par(f) << 31).to_bytes(4, 'big'))
oq = [(ot(0, 0, 0x0300), ot(4, 0, 0x0301)), (ot(1, 1, 0x3C80), ot(5, 1, 0x3C80)), (ot(0, 25, 0)[:3] + [1], None)]
def ot_check(b, net, bit=40):
    evs = []
    for w in 'ms':
        for f in frames(b.edges(net[w]), 3 * bit):
            r, e = manch(f, bit, 34)
            if r is None or r[0] != 1 or r[33] != 1: return f'bad OpenTherm frame on {w}: {r}'
            evs.append((f[0][0], e, w, list(sum(x << 31 - i for i, x in enumerate(r[1:33])).to_bytes(4, 'big'))))
    evs.sort(); exp = [(w, list(x)) for q, a in oq for w, x in (('m', q), ('s', a)) if x]
    if [(w, x) for _, _, w, x in evs] != exp: return f'the wires say {evs}'
    for (_, e, w, _), (s, _, w2, _) in zip(evs, evs[1:]):
        if w2 == 's' and not 20 * bit <= s - e <= 800 * bit: return f'the answer came after {(s - e) / bit:.1f} bits'
        if w2 == 'm' and s - e < 100 * bit: return f'the next question came after {(s - e) / bit:.1f} bits'
L('opentherm', 'opentherm', 30500, [r for q, a in oq for r in D(q, 'm') + [('ok', 1 ^ (par(int.from_bytes(q, 'big'))))] + (D(a, 's') + [('ok', 1)] if a else [('none', 0)])], [x for q, a in oq for x in q], [x for q, a in oq if a for x in a],
  title='OpenTherm heating control (25 times faster than 1 kbit/s)', params=dict(BIT=40, TRIES=1), down=['m', 's'], step=100, check=ot_check)

def ma(b, spoil=0): return (':' + bytes([*b, neg(b) ^ spoil]).hex().upper() + '\r\n').encode()
maq = [(ma([0x11, 0x03, 0x00, 0x6B, 0x00, 0x03]), ma([0x11, 0x83, 0x02]), 1), (ma([0xEF], 0x10), b'', 0), (ma([0x12, 0x07]), ma([0x12, 0x07, 0x9C], 1), 1)]
assert ma([0xF7, 0x03, 0x13, 0x89, 0x00, 0x0A]) == b':F7031389000A60\r\n'                         # a known example: LRC 0x60
def mrec(t, tag, ok): return D(t[:-1], tag) + [('lrc', ok)] + D(t[-1:], tag)
L('modbus-ascii', 'modbus_ascii', 47000, mrec(maq[0][0], 'req', 1) + mrec(maq[0][1], 'resp', 1) + mrec(maq[1][0], 'req', 0) + [('none', 0)] + mrec(maq[2][0], 'req', 1) + mrec(maq[2][1], 'resp', 0),
  b''.join(q for q, a, k in maq), b''.join(a for q, a, k in maq), params=dict(LIMIT=30), step=200, title='Modbus ASCII with LRC', sigrok=('uart:rx={d}:baudrate=19200:data_bits=7:parity=even', 'uart=rx-data', hexes(b''.join(q + a for q, a, k in maq))))

def sm(b): return list(b) + [su(b)]
kr = [(sm([0x68, 0x6A, 0xF1, 0x01, 0x0C]), sm([0x48, 0x6B, 0x10, 0x41, 0x0C, 0x1A, 0xF8]), 1), (sm([0x68, 0x6A, 0xF1, 0x03])[1:-1] + [0x00], None, 0)]
def krec(l): return [r for q, a, ok in l for r in D(q, 'req') + [('sum', ok)] + (D(a, 'resp') + [('sum', 1)] if a else []) + [('end', 0)]]
assert sm([0x68, 0x6A, 0xF1, 0x01, 0x00])[-1] == 0xC4 and sm([0xC1, 0x33, 0xF1, 0x81])[-1] == 0x66 and sm([0x83, 0xF1, 0x11, 0xC1, 0x8F, 0xEF])[-1] == 0xC4      # published messages
# sigrok's 115200-type decoder reads every low piece of the slow address as a break: 0x33 has three of them (start bit, bits 2-3, bits 6-7)
def k_check(b, net):                                             # one "millisecond" lasts 10 us here
    bit = 1e6 / 10400; ed = b.edges(net['d']); at = level(ed); t = ed[0][0] / 1000 if not ed[0][1] else ed[1][0] / 1000
    a = [at(t + (i + .5) * 2000) for i in range(10)]
    if a != [0] + [0x33 >> i & 1 for i in range(8)] + [1]: return f'the slow address reads {a}'
    ch = [c for c in chars([e for e in ed if e[0] / 1000 > t + 18500], bit)]; q, r = len(kr[0][0]), len(kr[0][1]); ms = lambda i: (ch[i][0] - ch[i - 1][1]) / 10
    p = [('W1', (ch[0][0] - t) / 10 - 2000, 60, 300), ('W2', ms(1), 5, 20), ('W3', ms(2), 0, 20), ('W4', ms(3), 25, 50), ('W4', ms(4), 25, 50), ('P3', ms(5), 55, 5000)]
    p += [('P4', ms(i), 5, 20) for i in range(6, 5 + q)] + [('P2', ms(5 + q), 25, 50)] + [('P1', ms(i), -.7, 20) for i in range(6 + q, 5 + q + r)] + [('P3', ms(5 + q + r), 55, 5000)]
    for n, g, lo, hi in p:                                      # P1 = 0: a tenth of a bit (10 us) less is only the tolerance of the clocks
        if not lo - .3 <= g <= hi: return f'{n} = {g:.1f} ms, not {lo} to {hi}'
L('iso9141', 'kline', 49000, [('wake', 0x33), ('key', 0x55), ('key', 0x08), ('key', 0x08), ('inv', 0xF7), ('inv', 0xCC), ('ok', 1)] + krec(kr), [0x33] + [x for q, a, k in kr for x in last(q)], [0x55, 0x08, 0x08] + [x for q, a, k in kr if a for x in last(a)],
  title='ISO 9141-2 K-line, 5-baud wake-up (pauses 100 times shorter)', params=dict(MS=10), rise=dict(d=2000), step=100, check=k_check,
  sigrok=('uart:rx={d}:baudrate=10400', 'uart=rx-data', hexes([0, 0, 0, 0x55, 8, 8, 0xF7, 0xCC] + [x for q, a, k in kr for x in q + (a or [])])))
kf = [(sm([0xC1, 0x33, 0xF1, 0x81]), sm([0x83, 0xF1, 0x11, 0xC1, 0x8F, 0xEF]), 1), (sm([0xC2, 0x33, 0xF1, 0x01, 0x0C]), None, 1)]
L('kwp2000', 'kline', 28500, [('wake', 0)] + krec(kf), [x for q, a, k in kf for x in last(q)], [x for q, a, k in kf if a for x in last(a)], title='KWP2000 K-line, fast wake-up (pauses 25 times shorter)', params=dict(FAST=1, MS=40), rise=dict(d=2000), step=100,
  sigrok=('uart:rx={d}:baudrate=10400', 'uart=rx-data', hexes([0] + [x for q, a, k in kf for x in q + (a or [])])))
