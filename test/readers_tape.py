"""Readers for tapes, disks, time signals and Caller ID, written from the published formats only. Every reader sees only the edges on the wires.
Rules used everywhere: times are the published ones, never the measured ones. 5 % where nothing is published. Short leaders are accepted because the titles say so.
A rest BETWEEN two tape blocks, and where a time code tape turns round, is accepted. Everywhere else the signal must not stop: not inside a block, a codeword or a sector, and not between two minutes.
Sources (o = owner or standard, s = secondary):
 kansas     BYTE Feb 1976, provisional standard, reprint (o)  swtpc.com/mholley/ac30/kansascitystandard.html, deramp.com/swtpc.com/BYTE/Feb1976/Byte_Symposium.htm
 msx        MSX2 Technical Handbook ch. 5.2 (o, transcribed)  konamiman.github.io/MSX2-Technical-Handbook/md/Chapter5a.html; MSX Red Book ch. 4 (s)
 zx         48K reference (s) worldofspectrum.org/faq/reference/48kreference.htm; TZX 1.20 (s) worldofspectrum.net/TZXformat.html
 c64        c64-wiki.com/wiki/Datassette_Encoding (s), pagetable.com/?p=964 (s)
 ltc        SMPTE 12M-1-2008 (o) pub.smpte.org/doc/st12-1/20080207-pub/S012m-1-2008corr.pdf
 mfm        ISO 7487/3 = FIPS 117 (o, 250 kbit/s), ISO 7065/2 = FIPS 115 (o, 500 kbit/s)  nvlpubs.nist.gov/nistpubs/Legacy/FIPS/
 disk2      Beneath Apple DOS ch. 3 (s), DOS 3.3 source in elite.bbcelite.com/apple (s), WOZ 2 reference applesaucefdc.com/woz/reference2 (s)
 pulse-dial CEPT T/CS 49-02 (o) etsi.org/deliver/cept/49/4902CS.PDF; en.wikipedia.org/wiki/Pulse_dialing (s)
 wwvb       NIST SP 432, 2002 (o);  jjy  jjy.nict.go.jp/jjy/trans/index-e.html (o);  msf  NPL MSF 60 kHz Time and Date Code, 2019 (o)
 caller-id  Bellcore CND text (s) epanorama.net/documents/telecom/cid_bellcore.html; ETSI EN 300 659-1 and -3 (o); TI BPRA056 (s)"""
from datetime import datetime, timedelta
class Bad(Exception): pass
def _need(c, m):
    if not c: raise Bad(m)
def _near(x, nom, tol, what): _need(abs(x - nom) <= tol, f'{what}: {x:.2f} us instead of {nom:.2f}')
def _by(bits, lsb=0): _need(len(bits) == 8, f'{len(bits)} bits in a byte'); return int(''.join(map(str, bits[::-1] if lsb else bits)), 2)
def _e(b, w, n): return [(t / 1000, v) for t, v in b.edges(w[n])]                                    # (microseconds, new level); the first entry is the level at the start
def _p(b, w, n, lev): e = _e(b, w, n); return [(e[i][0], e[i + 1][0] - e[i][0]) for i in range(1, len(e) - 1) if e[i][1] == lev]   # (start, length) of all pulses with this level
def _all(b, w, n): e = _e(b, w, n); return [(e[i][0], e[i + 1][0] - e[i][0], e[i][1]) for i in range(1, len(e) - 1)]               # (start, length, level) between any two edges
def _pick(l, noms, t, tol=.05):                                                                      # which published length is it?
    for k, n in noms.items():
        if abs(l - n) <= tol * n: return k
    raise Bad(f'length {l:.3f} us at {t:.1f} us fits none of {({k: round(n, 2) for k, n in noms.items()})}')

# ---- tones on tape: start bit 0, 8 bits LSB first, two or more stop bits 1 ----
def _tones(b, w, f0, f1, n0, n1, rest):
    """f0, f1: tone of a 0 and a 1 in Hz; n0, n1: whole waves in one bit; rest: more ones may follow a byte (Kansas City says so, an MSX byte has 11 bits and no more)"""
    half, blocks, cur = {0: 5e5 / f0, 1: 5e5 / f1}, [], []
    for t, l, v in _all(b, w, 'd') + [(0, 1e9, 0)]:
        if l < 1000: cur.append(_pick(l, half, t)); continue                                        # one half wave
        i = 0; out = []                                                                             # no tone any more: the block is over
        while i < len(cur) and cur[i] == 1: i += 1
        _need(i >= 2 * n1, 'no leader of ones')
        def bit():
            nonlocal i
            _need(i < len(cur), 'the block ends inside a byte'); v = cur[i]; n = 2 * (n1 if v else n0)
            _need(cur[i:i + n] == [v] * n, f'a bit without its {n / 2:.0f} whole waves'); i += n; return v
        while i < len(cur):
            _need(bit() == 0, 'no start bit'); out.append(_by([bit() for _ in range(8)], 1)); _need(bit() == bit() == 1, 'no two stop bits')
            n = i
            while i < len(cur) and cur[i] == 1: i += 1
            _need(rest or i == n or (i == len(cur) and i - n == 1), f'{i - n} half waves too many after a byte')   # one more half wave brings the wire back to rest at the block's end
        blocks.append(out); cur = []
    return blocks
def rd_kansas(b, w): return _tones(b, w, 1200, 2400, 4, 8, True)
def rd_msx1200(b, w): return _tones(b, w, 1200, 2400, 1, 2, False)
def rd_msx2400(b, w): return _tones(b, w, 2400, 4800, 1, 2, False)

def rd_zx(b, w):
    """pulses in T states of 3.5 MHz: pilot 2168, sync 667 + 735, a 0 = 2 x 855, a 1 = 2 x 1710, MSB first; flag, data, XOR byte; gives (bytes, XOR is right)"""
    T = {k: n / 3.5 for k, n in dict(pilot=2168, sync1=667, sync2=735, zero=855, one=1710).items()}; p = _all(b, w, 'd') + [(0, 1e9, 0)]; i = 0; out = []
    _need(_e(b, w, 'd')[0][1] == 0, 'TZX: the level before the pilot is low')
    while i < len(p) - 1:
        n = i
        while abs(p[i][1] - T['pilot']) <= .05 * T['pilot']: i += 1
        _need(i - n >= 2, 'no pilot'); _near(p[i][1], T['sync1'], .05 * T['sync1'], 'sync 1'); _near(p[i + 1][1], T['sync2'], .05 * T['sync2'], 'sync 2'); i += 2; bits = []
        while p[i][1] < 1000:
            k = [_pick(p[j][1], {0: T['zero'], 1: T['one']}, p[j][0]) for j in (i, i + 1)]; _need(k[0] == k[1], 'two different pulses in a bit'); bits.append(k[0]); i += 2
        _need(p[i][2] == 1 or i == len(p) - 1, 'TZX: at least 1 ms of the opposite level, then low'); i += 1
        if i < len(p) - 1: _need(p[i][2] == 0, 'the pause is not low'); i += 1
        by = [_by(bits[j:j + 8]) for j in range(0, len(bits), 8)]; x = 0
        for v in by: x ^= v
        out.append((by, x == 0))
    return out

def rd_c64(b, w):
    """one pulse = falling edge to falling edge, two equal halves; S, M, L = 182.7, 265.7, 348.8 us (PAL); byte = L M, 8 bits LSB first, odd parity; 0 = S M, 1 = M S; end = L S.
    A block: countdown 89..81 hex, data, XOR of the data; then the same once more with countdown 09..01. Gives the data."""
    p, i, out, H = _all(b, w, 'd') + [(0, 1e9, 1)], 0, [], dict(S=182.7, M=265.7, L=348.8); tok = ''
    _need(p[0][2] == 0, 'the first edge is not a falling one')
    for (t, lo, _), (t2, hi, _) in zip(p[::2], p[1::2]):
        k = _pick(lo, H, t); tok += k
        if hi > 1000: tok += ' '                                                                    # the tape rests
        else: _need(_pick(hi, H, t2) == k, 'the two halves of a pulse differ')
    for blk in tok.split():
        i = 0; by = []
        while blk[i:i + 1] == 'S': i += 1
        _need(i >= 2, 'no leader')
        while blk[i:i + 2] == 'LM':
            bits = [{'SM': 0, 'MS': 1}.get(blk[j:j + 2]) for j in range(i + 2, i + 20, 2)]; _need(None not in bits, 'no bit'); _need(sum(bits) % 2 == 1, 'parity is not odd'); by.append(_by(bits[:8], 1)); i += 20
        _need(blk[i:i + 2] == 'LS', 'no end-of-data mark'); _need(set(blk[i + 2:]) <= {'S'}, 'only short pulses may follow'); out.append(by)
    _need(out and len(out) % 2 == 0, 'a block without its copy'); data = []
    for one, two in zip(out[::2], out[1::2]):
        _need(one[:9] == list(range(0x89, 0x80, -1)) and two[:9] == list(range(9, 0, -1)), 'countdown'); _need(one[9:] == two[9:], 'the copy differs'); x = 0
        for v in one[9:]: x ^= v
        _need(len(one) > 10 and x == 0, 'XOR byte'); data.append(one[9:-1])
    return data

def rd_ltc(b, w):
    """80 bits per picture, 30 pictures: cell 416.67 us, a 1 has an edge in the middle. Clock edges within 1 %, middle within 0.5 % of a cell (9.6.3). Sync word at the end, even number of zeros (9.2.3).
    From the first edge to the last there are only whole codewords, one directly after the other, each one picture later. The wire may rest only where the tape turns round; then bit 79 comes first."""
    C = 1e6 / 2400; F = '0011111111111101'; p = _all(b, w, 'd') + [(0, 1e9, 0)]; runs = []; cur = ''; i = 0; out = []
    while i < len(p):
        t, l, _ = p[i]
        if abs(l - C) <= .01 * C: cur += '0'; i += 1; continue
        if abs(l - C / 2) <= .005 * C and abs(l + p[i + 1][1] - C) <= .01 * C: cur += '1'; i += 2; continue
        _need(l > 1000, f'a pulse of {l:.3f} us at {t:.1f} us'); _need(cur and len(cur) % 80 == 0, f'{len(cur)} cells before {t:.1f} us are no whole codewords'); runs.append(cur); cur = ''; i += 1
    way = []
    for s in runs:
        back = s[:16] == F[::-1]; way.append(back); pics = []
        for k in range(0, len(s), 80):
            c = s[k:k + 80]; c = c[::-1] if back else c; _need(c[64:] == F, 'no sync word'); _need(c.count('0') % 2 == 0, 'odd number of zeros'); g = lambda a, n: int(c[a:a + n][::-1], 2)
            hh, mm, ss, ff = [g(u, 4) + 10 * g(z, n) for u, z, n in ((48, 56, 2), (32, 40, 3), (16, 24, 3), (0, 8, 2))]; _need(hh < 24 and mm < 60 and ss < 60 and ff < 30 and max(g(a, 4) for a in (0, 16, 32, 48)) < 10, 'no time of day')
            _need(c[10] == '0', 'drop frame at 30.00 pictures'); _need(c[11] == '0' and c[43] + c[58] + c[59] == '000', 'colour or binary group flag'); pics.append(((hh * 60 + mm) * 60 + ss) * 30 + ff)
            out.append(('back' if back else 'on', f'{hh:02}:{mm:02}:{ss:02}:{ff:02}', ''.join(f'{g(a, 4):X}' for a in range(4, 64, 8))))
        _need(all((y - x) % 2592000 == (-1 if back else 1) % 2592000 for x, y in zip(pics, pics[1:])), 'the pictures are not consecutive')
    _need(all(x != y for x, y in zip(way, way[1:])), 'a rest although the tape does not turn round'); return out

# ---- disks: a falling edge is a flux change ----
def _crc(by):
    c = 0xffff                                                                                      # x16 + x12 + x5 + 1, starts with ones, the three A1 bytes count
    for v in by:
        c ^= v << 8
        for _ in range(8): c = (c << 1 ^ 0x1021 if c & 0x8000 else c << 1) & 0xffff
    return c
def _mfm(b, w, cell, drift):
    """12 x 00, 3 x A1 without a clock between bits 4 and 3, FE, C H R N, CRC, 22 x 4E, 12 x 00, 3 x A1, FB or F8, data, CRC, at least 54 x 4E"""
    f = [t for t, l in _p(b, w, 'd', 0)]; s = '1'; half = 0
    for x, y in zip(f, f[1:]):
        r = (y - x) / cell; n = 2 if .8 <= r <= 1.2 else 3 if 1.3 <= r <= 1.65 else 4 if 1.85 <= r <= 2.25 else 0; _need(n, f'{y - x:.2f} us between two flux changes at {x:.1f} us'); s += '0' * (n - 1) + '1'; half += n
    _need(abs((f[-1] - f[0]) / half * 2 / cell - 1) <= drift, 'the bit cell is out of its long-term limit')
    A1 = '0100010010001001'; a = s.find(A1 * 3) % 16; words = [s[i:i + 16] for i in range(a, len(s) - 15, 16)]; by = []; last = '0'
    for q in words:
        d = q[1::2]; ok = ''.join('1' if x == y == '0' else '0' for x, y in zip(last + d, d)); _need(q[::2] == ok or q == A1, 'a wrong clock bit'); by.append((int(d, 2), q == A1 and q[::2] != ok)); last = d[-1]
    v = [x for x, _ in by]; star = [i for i, (_, m) in enumerate(by) if m]; _need(star == [12, 13, 14, 56, 57, 58], f'address marks at bytes {star}')
    _need(v[:12] == [0] * 12 and v[15] == 0xFE and _crc(v[12:22]) == 0, 'sector header or its CRC'); _need(v[22:44] == [0x4E] * 22 and v[44:56] == [0] * 12, 'gap 2')
    n = 128 << v[19]; _need(v[59] in (0xFB, 0xF8), 'data mark'); _need(_crc(v[56:62 + n]) == 0, 'data CRC'); _need(set(v[62 + n:]) == {0x4E}, 'gap 3'); _need(len(v) - 62 - n >= 54, f'only {len(v) - 62 - n} whole bytes 4E after the data, ISO says 54'); return [tuple(v[16:20]), {0xFB: 'data', 0xF8: 'deleted data'}[v[59]], v[60:60 + n]]
def rd_mfm(b, w): return _mfm(b, w, 4, .035)
def rd_mfm_hd(b, w): return _mfm(b, w, 2, .03)

def rd_disk2(b, w):
    """a flux change is a 1 us pulse, 4 us per bit, never more than two zeros in a row, no hole; between the fields only self-sync bytes FF of 10 bits:
    at least five before the address field, 5 to 10 between address and data field, at least 14 after it; address field 4-and-4, data field 6-and-2"""
    for t, l in _p(b, w, 'd', 0): _near(l, 1, .05, 'read pulse')
    f = [t for t, l in _p(b, w, 'd', 0)]; s = '1' + ''.join('0' * (_pick(y - x, {1: 4, 2: 8, 3: 12}, x) - 1) + '1' for x, y in zip(f, f[1:])); ny = []; r = n = 0
    wt = [x for x in range(0x96, 0x100) if x not in (0xAA, 0xD5) and any(x >> i & 3 == 3 for i in range(6)) and sum(x >> i & 3 == 0 for i in range(7)) <= 1]; _need(len(wt) == 64, 'table'); out = []; i = 0
    for c in s:
        r = r << 1 | int(c); n += 1
        if r & 128: ny.append((r, n)); r = n = 0                                                    # (byte, bits since the byte before): the two extra zeros of a sync byte count for the next one
    def gap(lo, hi, what):
        nonlocal i
        k = i
        while i < len(ny) and ny[i][0] == 255: i += 1
        _need(lo <= i - k <= hi, f'{i - k} self-sync bytes {what}'); _need(ny[k][1] == 8 and all(n == 10 for _, n in ny[k + 1:i + 1]), 'a self-sync byte that has not 10 bits')
    def field(mark, size):
        nonlocal i
        v = [x for x, _ in ny[i:i + size + 6]]; _need(v[:3] == mark and v[-3:] == [0xDE, 0xAA, 0xEB], 'field begin or end'); _need(all(n == 8 for _, n in ny[i + 1:i + size + 6]), 'a byte that has not 8 bits'); i += size + 6; return v[3:-3]
    gap(5, 999, 'before the address field'); d = field([0xD5, 0xAA, 0x96], 8); _need(all(x & 0xAA == 0xAA for x in d), 'not 4-and-4')
    vol, trk, sec, chk = [(d[i] << 1 | 1) & d[i + 1] for i in range(0, 8, 2)]; _need(chk == vol ^ trk ^ sec and trk < 35 and sec < 16, 'address checksum'); out.append((vol, trk, sec))
    gap(5, 10, 'between the fields'); d = field([0xD5, 0xAA, 0xAD], 343); _need(set(d) <= set(wt), 'not 6-and-2'); x = 0; six = []
    for q in d: x ^= wt.index(q); six.append(x)
    _need(x == 0, 'data checksum'); two = six[85::-1]; out.append([six[86 + i] << 2 | (two[i % 86] >> 2 * (i // 86) & 1) << 1 | two[i % 86] >> 2 * (i // 86) + 1 & 1 for i in range(256)])
    gap(14, 999, 'after the data field'); _need(i == len(ny), 'something else on the track'); return out

def rd_dial(b, w):
    """500 times faster. Loop closed = 1. A digit is a row of breaks: 10 +- 1 per second, break 58-66 % (CEPT 49-02 b), 0 = ten breaks. The pause between digits is not published there; 300 ms or more is taken as one."""
    p = _all(b, w, 'loop'); K = 500 / 1000; calls = [[]]; n = 0; _need(_e(b, w, 'loop')[0][1] == 1, 'the call does not start with a closed loop')
    dig = lambda n: str(n % 10) if n <= 10 else 'no digit'
    for i, (t, l, v) in enumerate(p):
        ms = l * K
        if v == 0 and ms > 200: calls.append([]); _need(n == 0, 'hung up inside a digit')                         # open for long: hung up
        elif v == 0:
            n += 1; nxt = p[i + 1][1] * K if i + 1 < len(p) else 1e9
            if nxt < 300: _need(1000 / 11 <= ms + nxt <= 1000 / 9, f'{1000 / (ms + nxt):.1f} pulses per second'); _need(.58 <= ms / (ms + nxt) <= .66, 'break ratio')
            else: _need(58 / 1.1 <= ms <= 66 / .9, 'last break'); calls[-1].append(dig(n)); n = 0
    _need(_e(b, w, 'loop')[-1][1] == 0, 'the line is not open at the end'); return calls

# ---- time signals, 1000 times faster: milliseconds become microseconds ----
def _seconds(b, w, lev, noms, tol):
    p = _p(b, w, 'd', lev); s = [_pick(l, noms, t) for t, l in p]
    for (t, l), k in zip(p, s): _near(l, noms[k], tol(noms[k]), f'second at {t:.1f}')
    return p, ''.join(s)
def _bcd(bits, weights): return sum(int(x) * y for x, y in zip(bits, weights))
def _sixty(p, s, what):
    """P0 of the minute before, then whole minutes with marks at 0, 9, 19 ... 59; one mark or bit every second without any rest"""
    _need(s[:2] == 'MM' and len(s) % 60 == 1, f'{what}: {len(s)} seconds')
    for (x, _), (y, _) in zip(p, p[1:]): _near(y - x, 1000, 6, f'one second at {x:.1f}')
    mins = [s[i:i + 60] for i in range(1, len(s), 60)]; _need(all([k for k in range(60) if m[k] == 'M'] == [0, 9, 19, 29, 39, 49, 59] for m in mins), 'position marks'); return mins
def _follow(when, what):
    """times as datetime in the order sent, None = this minute has a wrong parity"""
    _need(all(y is None or x is None or y - x == timedelta(minutes=1) for x, y in zip(when, when[1:])), f'{what}: the minutes are not consecutive')
def rd_wwvb(b, w):
    """power goes down at the second for 200 (0), 500 (1), 800 ms (mark); day of year 1 to 366"""
    out = []; when = []
    for m in _sixty(*_seconds(b, w, 0, {'0': 200, '1': 500, 'M': 800}, lambda n: .05 * n), 'wwvb'):
        _need(all(m[k] == '0' for k in (4, 10, 11, 14, 20, 21, 24, 34, 35, 44, 54)), 'a reserved bit is set'); B = lambda t, u: _bcd(m[t[0]:t[1] + 1], t[2:]) * 10 + _bcd(m[u:u + 4], (8, 4, 2, 1))
        mi, h, y = B((1, 3, 4, 2, 1), 5), B((12, 13, 2, 1), 15), B((45, 48, 8, 4, 2, 1), 50); d = 100 * _bcd(m[22:24], (2, 1)) + B((25, 28, 8, 4, 2, 1), 30); sg = {'101': '+', '010': '-'}.get(m[36:39]); _need(sg and mi < 60 and h < 24 and 1 <= d <= 366 and y < 100, 'no time')
        _need((m[55] == '1') == (y % 4 == 0), 'leap year bit'); out.append(f'20{y:02} day {d} {h:02}:{mi:02} UT1{sg}0.{_bcd(m[40:44], (8, 4, 2, 1))} leap second {m[56]} summer {m[57:59]}'); when.append(datetime(2000 + y, 1, 1, h, mi) + timedelta(days=d - 1))
    _follow(when, 'wwvb'); return out
def rd_jjy(b, w):
    """power goes up at the second for 800 (0), 500 (1), 200 ms (mark), +- 5 ms; PA1 and PA2 make hour and minute even; SU1, SU2 are 0"""
    out = []; when = []
    for m in _sixty(*_seconds(b, w, 1, {'0': 800, '1': 500, 'M': 200}, lambda n: 5), 'jjy'):
        _need(all(m[k] == '0' for k in (4, 10, 11, 14, 20, 21, 24, 34, 35, 38, 40, 55, 56, 57, 58)), 'a bit that is always 0 is set'); four = (8, 4, 2, 1)
        mi = 10 * _bcd(m[1:4], (4, 2, 1)) + _bcd(m[5:9], four); h = 10 * _bcd(m[12:14], (2, 1)) + _bcd(m[15:19], four); d = 100 * _bcd(m[22:24], (2, 1)) + 10 * _bcd(m[25:29], four) + _bcd(m[30:34], four); y = 10 * _bcd(m[41:45], four) + _bcd(m[45:49], four)
        _need(mi < 60 and h < 24 and 1 <= d <= 366 and mi not in (15, 45), 'no time'); par = (m[12:19].count('1') % 2 == int(m[36]), m[1:9].count('1') % 2 == int(m[37])); out.append((f'20{y:02} day {d} weekday {_bcd(m[50:53], (4, 2, 1))} {h:02}:{mi:02} leap {m[53:55]}', par)); x = datetime(2000 + y, 1, 1, h, mi) + timedelta(days=d - 1); when.append(x if all(par) else None)
        _need(x.isoweekday() % 7 == _bcd(m[50:53], (4, 2, 1)), 'the weekday does not fit the date')
    _follow(when, 'jjy'); return out
def rd_msf(b, w):
    """carrier off at the second; second 0: 500 ms; others 100 ms, then bit A (100-200) and bit B (200-300), off = 1; odd parity 54B-57B"""
    e = _e(b, w, 'd'); off = _p(b, w, 'd', 0); t = off[0][0]; s = []; out = []; j = 0
    while j < len(off):
        l = off[j][1]; nx = off[j + 1] if j + 1 < len(off) else (1e12, 0); k = _pick(l, {'00': 100, '10': 200, '11': 300, 'M': 500}, off[j][0])
        if k == '00' and nx[0] - off[j][0] < 500: _near(nx[0] - off[j][0], 200, 10, 'bit B begins'); _near(nx[1], 100, 5, 'bit B'); k = '01'; j += 1; nx = off[j + 1] if j + 1 < len(off) else (1e12, 0)
        if nx[0] < 1e12: _near(nx[0] - t, 1000, 6, 'one second')
        s.append(k); t = nx[0]; j += 1
    _need(len(s) % 60 == 0, f'{len(s)} seconds'); when = []; flags = []
    for z in range(0, len(s), 60):
        m = s[z:z + 60]; _need(m[0] == 'M' and 'M' not in m[1:], 'minute mark'); A = 'M' + ''.join(x[0] for x in m[1:]); B = 'M' + ''.join(x[1] for x in m[1:]); _need(A[1:17] == '0' * 16 and B[17:53] == '0' * 36 and B[59] == '0' and A[52:60] == '01111110', 'fixed bits')
        pos, neg = B[1:9].rstrip('0'), B[9:17].rstrip('0'); _need('0' not in pos + neg and not (pos and neg), 'DUT1 code'); W = (80, 40, 20, 10, 8, 4, 2, 1); f = lambda a, z: _bcd(A[a:z + 1], W[8 - (z + 1 - a):])
        y, mo, dy, wd, h, mi = [f(*x) for x in ((17, 24), (25, 29), (30, 35), (36, 38), (39, 44), (45, 51))]; par = tuple((A[a:z + 1].count('1') + int(B[p])) % 2 == 1 for a, z, p in ((17, 24, 54), (25, 35, 55), (36, 38, 56), (39, 51, 57)))
        out.append((f'20{y:02}-{mo:02}-{dy:02} weekday {wd} {h:02}:{mi:02} DUT1 {len(pos) - len(neg):+d} change {B[53]} summer {B[58]}', par)); flags.append((B[53], B[58])); x = datetime(2000 + y, mo, dy, h, mi) if all(par) else None
        _need(x is None or x.isoweekday() % 7 == wd, 'the weekday does not fit the date'); when.append(x and x - timedelta(hours=int(B[58])))                                  # UK time minus summer time = UTC
    _need(all(x[1] == y[1] or (x[0] == y[0] == '1') for x, y in zip(flags, flags[1:])), 'summer time changes without the notice 53B'); _need(all(not (x[1] != y[1] and z[0] == '1') for x, y, z in zip(flags, flags[1:], flags[2:])), '53B stays after the change')
    _follow(when, 'msf'); return out

def rd_cid(b, w):
    """1 = 1200 Hz, 0 = 2200 Hz, both +- 1 %, 1200 bit/s, no jump of the phase; 0101..., ones, then bytes 0 + LSB first + 1, at most 10 stop bits (TI); type, length, data, checksum (sum of all = 0), then 1 to 10 more ones (ETSI 300 659-1, 5.3)"""
    e = _e(b, w, 'd'); t = [x for x, _ in e]; bits = []; k = 0; ph = 0.; T = t[0]                                       # edge number k lies at k half waves
    while k < len(t) - 1:
        fit = []
        for bit, hz in ((1, 1200), (0, 2200)):
            end = ph + 2 * hz / 1200; ks = range(int(ph + 1e-6) + 1, int(end + 1e-6) + 1); h = 5e5 / hz
            if ks[-1] < len(t): fit.append((max(abs(t[j] - T - (j - ph) * h) for j in ks), bit, end, ks[-1], h))
        _need(fit and min(fit)[0] <= .01 * 1e6 / 1200, f'no 1200 or 2200 Hz bit at {T:.1f} us'); _, bit, ph, k, h = min(fit); bits.append(bit); T = t[k] + (ph - k) * h
    _near((T - t[0]) / len(bits), 1e6 / 1200, .01 * 1e6 / 1200, 'one bit'); s = ''.join(map(str, bits)); i = 0; by = []
    while s[i:i + 2] == '01': i += 2
    _need(i >= 8, 'no channel seizure'); j = s.index('0', i); _need(j - i >= 10, 'no mark signal'); i = j
    while i < len(s): _need(s[i] == '0' and s[i + 9:i + 10] == '1', 'start or stop bit'); by.append(_by(bits[i + 1:i + 9], 1)); j = s.find('0', i + 9); j = len(s) if j < 0 else j; more = j - i - 10; _need(more < 10 or j == len(s), 'more than 10 stop bits'); i = j
    _need(1 <= more <= 10, f'{more} more ones after the last stop bit instead of 1 to 10')
    _need(by[1] == len(by) - 3, 'message length'); _need(sum(by) % 256 == 0, 'checksum'); return by[:-1]
def rd_cid_number(b, w):
    m = rd_cid(b, w); _need(m[0] == 4, 'not type 04h'); s = bytes(m[2:]).decode('ascii'); _need(s[:8].isdigit() and 1 <= int(s[:2]) <= 12 and 1 <= int(s[2:4]) <= 31 and int(s[4:6]) < 24 and int(s[6:8]) < 60, 'date and time'); _need(s[8:] in ('P', 'O') or s[8:].isdigit(), 'number'); return s[:2], s[2:4], s[4:6], s[6:8], s[8:]
def rd_cid_waiting(b, w):
    """ETSI EN 300 659-3: type 82h; parameter 0Bh = lamp (FFh on, 00h off), 13h = number of messages"""
    m = rd_cid(b, w); _need(m[0] == 0x82, 'not type 82h'); i = 2; out = {}
    while i < len(m): _need(m[i] in (0x0B, 0x13) and m[i + 1] == 1, 'parameter'); out[{0x0B: 'lamp', 0x13: 'messages'}[m[i]]] = m[i + 2]; i += 3
    _need(out.get('lamp') in (0, 255), 'lamp value'); return out

SECTOR = list(bytes.fromhex('0000ffffa101d7206eb7004992db246dbb044d96df2871ba08519ae32c75be07559ee73079c20b54a2eb347dc60f58a1ef3881ca135ca5ee3c85ce1760a9f23b89d21b64adf63f88d61f68b1fa438cd5236cb5fe4790d92270b9024b94dd266fbd064f98e12a73bc0a539ce52e77c0'
    '0957a0e9327bc40d56a4ed367fc8115aa3f13a83cc155ea7f03e87d01962abf43d8bd41d66aff8418ad8216ab3fc458ed7256eb7004992db2472bb044d96df2871bf08519ae32c75be0c559ee73079c20b59a2eb347dc60f58a6ef3881ca135ca5f33c85ce1760a9f24089d21b64adf63f8dd61f68b1fa438cda236cb5fe4790d92770b9024b94dd2674bd064f98e12a73'))
READERS = {
    'kansas': (rd_kansas, [[53, 226], [11]]),
    'msx-tape': (rd_msx1200, [[211, 74], [26, 228]]),
    'msx-tape-2400': (rd_msx2400, [[208, 53, 142], [7, 242]]),
    'zx-tape': (rd_zx, [([0, 3, 74, 0 ^ 3 ^ 74], True), ([255, 161, 52, 255 ^ 161 ^ 52], True)]),
    'zx-tape-copy': (rd_zx, [([0, 3, 74, 73], True), ([255, 161, 90], False)]),                     # 255 ^ 161 = 94, not 90: the wrong one
    'c64-tape': (rd_c64, [[169, 7, 96]]),
    'ltc': (rd_ltc, [(way, f'17:42:36:{ff}', 'A9822162') for way, ff in (('on', 28), ('on', 29), ('back', 29), ('back', 28), ('on', 28), ('on', 29))]),
    'mfm': (rd_mfm, [(39, 1, 5, 1), 'data', SECTOR]),
    'mfm-hd': (rd_mfm_hd, [(39, 1, 5, 1), 'deleted data', SECTOR[::-1]]),
    'disk2': (rd_disk2, [(254, 17, 11), SECTOR]),
    'pulse-dial': (rd_dial, [['3', '0', '7', '1', '9', '2', '8', '5', '4', '6'], ['2', 'no digit', '0']]),
    'wwvb': (rd_wwvb, ['2028 day 189 23:57 UT1-0.3 leap second 0 summer 11', '2028 day 189 23:58 UT1-0.3 leap second 0 summer 11']),
    'jjy': (rd_jjy, [('2026 day 362 weekday 1 16:18 leap 00', (True, True)), ('2026 day 362 weekday 1 16:19 leap 00', (True, True)), ('2026 day 362 weekday 1 14:20 leap 00', (False, True))]),
    'msf': (rd_msf, [('2026-10-25 weekday 0 01:59 DUT1 +2 change 1 summer 1', (True,) * 4), ('2026-10-25 weekday 0 01:00 DUT1 +2 change 1 summer 0', (True,) * 4), ('2026-10-21 weekday 0 01:01 DUT1 +2 change 0 summer 0', (True, False, True, True))]),
    'caller-id': (rd_cid_number, ('12', '28', '17', '05', 'P')),
    'caller-id-mwi': (rd_cid_waiting, {'lamp': 255, 'messages': 98}),
}
