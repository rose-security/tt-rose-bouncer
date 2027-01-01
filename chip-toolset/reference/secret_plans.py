"""The 10 secret languages on our chip: programs from our library with other numbers, two with one changed line.   SPDX-License-Identifier: Apache-2.0"""
def _crc(bits, width, poly, start=0, end=0):
    c = start
    for b in bits:
        t = c >> width - 1 & 1 ^ b; c = c << 1 & (1 << width) - 1
        if t: c ^= poly
    return c ^ end
_m = lambda v, n: [v >> i & 1 for i in range(n - 1, -1, -1)]
_l = lambda v, n: [v >> i & 1 for i in range(n)]
_v = lambda b: int(''.join(map(str, b)), 2)
_ones = lambda v: bin(v).count('1')
def _crc16(b): c = _m(_crc([x for v in b for x in _l(v, 8)], 16, 0x1021, 0xFFFF, 0xFFFF), 16); return [_v(c[7::-1]), _v(c[:7:-1])]
def _crc8(b): return _crc([x for v in b for x in _m(v, 8)], 8, 0x2F, 0xFF, 0xFF)
def _crc4(n): return _crc([x for v in n for x in _m(v, 4)], 4, 0xD, 5)


def pairs(P, U, E, A):
    f = []
    def back(t, v):
        f.append(v)
        if len(f) < 3: return []
        x = f[0] | f[1] << 8 | f[2] << 16; f.clear(); return [[x & 0x7FFFFF]] if _ones(x) % 2 else []
    def out(x): v = x[0] | (1 - _ones(x[0]) % 2) << 23; return [v & 255, v >> 8 & 255, v >> 16]
    return P('two_wire_rz', dict(IDLE=0, PULSE=32, PERIOD=96, GAP=900, UNIT=12000000, BYTES=3, REST=0, LSB=1), out, None if A else back)
def falls(P, U, E, A):
    f = [None]
    def back(t, v):
        if t == 'sync': f[:] = []; return []
        if f[:1] == [None] or len(f) == 8: return []
        f.append(round(v / 8) - 10)
        if len(f) == 8 and all(0 <= x < 16 for x in f) and _crc4(f[:7]) == f[7]: return [[f[0], _v([b for x in f[1:7] for b in _m(x, 4)])]]
        return []
    def out(x): n = [x[0]] + [x[1] >> k & 15 for k in range(20, -1, -4)]; return [42] + [k + 4 for k in n + [_crc4(n)]] + [4]
    return P('sent', dict(TICK=4), out, None if A else back)
def levels(P, U, E, A):
    g = U(['data']); return P('level_length', {}, lambda x: x + [_crc8(x), (1, 0)], None if A else lambda t, v: [x[:-1] for x in g(t, v) if _crc8(x[:-1]) == x[-1]])
def square(P, U, E, A):
    g = U(['data']); return P('square_wave', {}, lambda x: x + [(1, ~sum(x) & 255)], None if A else lambda t, v: [x[:-1] for x in g(t, v) if ~sum(x[:-1]) & 255 == x[-1]])
def twoway(P, U, E, A):
    f = []; mine, other = ('m', 's') if A else ('s', 'm')
    def back(t, v):
        if t == other: f.append(v)
        elif t in ('ok', 'none') and f: x = int.from_bytes(bytes(f[-4:]), 'big'); n = len(f); f.clear(); return [[x & 0x7FFFFFFF]] if n == 4 and _ones(x) % 2 == 0 else []
        return []
    return P('opentherm', dict(BIT=100), lambda x: list((x[0] | _ones(x[0]) % 2 << 31).to_bytes(4, 'big')), back, [mine])
def lowlen(P, U, E, A): return P('hdq', dict(UNIT=4000000, ONE=6, MID=12, ZERO=18, PER=24, BREAK=0, GAP=6, STOP=1, BBYTES=3, RW=0, LSB=1), None, E(3, ['rdata']) if A else E(1, ['cmd']), ['cmd'] if A else ['rdata'])
def shake(P, U, E, A):
    def x(b):
        k = 0
        for v in b: k ^= v
        return k
    f = []
    def back(t, v):
        f.append(v)
        if len(f) < f[0] + 2: return []
        r = f[:]; f.clear(); return [r[1:-1]] if x(r) == 0 else []
    def out(b): m = [len(b), *b]; m.append(x(m)); return m if A else m[:-1] + [(1, m[-1])]
    return P('tilink', dict(STEP=4), out, back, ['left' if A else 'right'], names=dict(red='x', white='y'))
def places(P, U, E, A):
    f = []
    def back(t, v):
        if t == 'start': f.clear()
        elif t == 'data': f.append(v)
        elif v and len(f) > 2: r = f[:-2]; f.clear(); return [r]
        return []
    return P('iso15693', dict(CARRIER=12800000), lambda x: [(b >> k & 3) + 1 for b in x + _crc16(x) for k in (0, 2, 4, 6)] + [5], None if A else back)
def encoder(P, U, E, A):
    f = []
    def back(t, v):
        if t == 'cds': f.clear()
        elif t in ('data', 'rest'): f.append(v)
        elif t == 'crc' and v: x = f[0] << 6 | f[1]; return [[x >> 2, x & 3]]
        return []
    return P('biss_c', dict(HALF=30, BYTES=1, REST=6), (lambda x: [(x[0], 0)]) if A else (lambda x: [0, x[0] >> 4, ((x[0] & 15) << 2 | x[1]) << 2]), back if A else E(1, ['cdm']), ['cdm'] if A else ['cds', 'data', 'rest', 'crc'], names=dict(ma='clk', slo='d'))
def marks(P, U, E, A):
    g = U(['data']); return P('hdlc', dict(HALF=60), lambda x: x + _crc16(x) + [(1, 0)], None if A else lambda t, v: [x[:-2] for x in g(t, v) if len(x) > 2 and _crc16(x[:-2]) == x[-2:]])


PLANS = {'s01-pulse-pairs': pairs, 's02-fall-distance': falls, 's03-level-length': levels, 's04-square-wave': square, 's05-two-way': twoway, 's06-low-length': lowlen, 's07-handshake': shake,
         's08-pulse-place': places, 's09-encoder': encoder, 's10-marks': marks}
