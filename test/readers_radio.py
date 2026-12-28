"""Readers for the radio, card and infrared recordings. Each is written from the published format only; every time is checked against the published value.
strict=0 leaves out only the few checks marked 'strict'; it shows if the rest of a recording is right."""
class Bad(Exception): pass
def _need(c, m):
    if not c: raise Bad(m)
def _near(x, nom, tol, what): _need(abs(x - nom) <= tol + 1e-9, f'{what}: {x:.3f} us instead of {nom:.3f}')
def _by(bits, lsb=0): _need(len(bits) == 8, f'{len(bits)} bits in a byte'); return int(''.join(map(str, bits[::-1] if lsb else bits)), 2)
def _bytes(bits, lsb=0): _need(len(bits) % 8 == 0, f'{len(bits)} bits are no whole bytes'); return [_by(bits[i:i + 8], lsb) for i in range(0, len(bits), 8)]
def _bits(by, n=None): return [x >> k & 1 for x in by for k in range(7, -1, -1)][:n]
def _e(b, w, n): return [(t / 1000, v) for t, v in b.edges(w[n])]                                    # (microseconds, new level); the first entry is the level at the start
def _p(b, w, n, lev): e = _e(b, w, n); return [(e[i][0], e[i + 1][0] - e[i][0]) for i in range(1, len(e) - 1) if e[i][1] == lev]   # (start, length) of all pulses with this level
def _runs(e, idle, quiet):
    """The transmissions on a wire: lists of (start, length, level). A wire at the idle level for longer than quiet ends one."""
    _need(e[0][1] == idle, 'wire does not start at its idle level'); out = [[]]
    for (t, v), (t2, _) in zip(e[1:], e[2:]):
        if v == idle and t2 - t > quiet: out.append([])
        else: out[-1].append((t, t2 - t, v))
    _need(e[-1][1] == idle, 'wire does not end at its idle level'); return out
def _nrz(run, unit, tol, what):
    """Levels, one per unit. tol(n) is the allowed error of a pulse of n units."""
    out = []
    for t, x, v in run:
        n = round(x / unit); _need(n > 0, f'{what}: pulse of {x:.3f} us at {t:.2f}'); _near(x, n * unit, tol(n), f'{what}, pulse at {t:.2f} us'); out += [v] * n
    return out
def _rate(run, unit, limit, what):
    """Mean clock error over one transmission, limit in parts per million."""
    x = run[-1][0] + run[-1][1] - run[0][0]; n = round(sum(round(r[1] / unit) for r in run)); ppm = (x / n / unit - 1) * 1e6
    _need(abs(ppm) <= limit, f'{what}: transmission at {run[0][0]:.2f} us has a bit time {ppm:+.0f} ppm off, {limit} allowed')
def _crc(bits, width, poly, reg):
    for x in bits: f = reg >> width - 1 & 1 ^ x; reg = (reg << 1 & (1 << width) - 1) ^ (poly if f else 0)
    return reg

# EPC Gen2 (GS1, version 2.0.1): reader to tag = PIE, 6.3.1.2; tag to reader = FM0, 6.3.1.3; T1, T2 = table 6.16
def rd_gen2(b, w, strict=1):
    low, t, out, ends = _p(b, w, 'r', 0), _e(b, w, 't'), [], []; _need(_e(b, w, 'r')[0][1] == 1 and t[0][1] == 0, 'idle levels')
    start = [i for i, (_, x) in enumerate(low) if x > 1.5 * 6.25] + [len(low)]; _need(start[0] == 0, 'no delimiter at the start')
    tr = [y for y in t[1:]]
    for i, j in zip(start, start[1:]):
        _near(low[i][1], 12.5, .05 * 12.5, 'delimiter'); rise = [a + x for a, x in low[i:j]]; sym = [y - x for x, y in zip(rise, rise[1:])]
        tari, rtcal, trcal = sym[:3]; pw = [x for _, x in low[i + 1:j]]; tol = .01 * tari
        _need(6.25 * .99 <= tari <= 25 * 1.01, f'Tari {tari:.3f} us'); _need(all(max(.265 * tari, 2) <= x <= .525 * tari for x in pw), f'PW {min(pw):.3f}..{max(pw):.3f} us')
        _need(2.5 * tari - tol <= rtcal <= 3 * tari + tol, f'RTcal {rtcal:.3f} us'); _need(1.1 * rtcal - tol <= trcal <= 3 * rtcal + tol, f'TRcal {trcal:.3f} us')
        q = []
        for s in sym[3:]: q.append(int(s > rtcal / 2)); _near(s, rtcal - tari if q[-1] else tari, tol, f'data-{q[-1]}')
        _need(len(q) == 22 and q[:4] == [1, 0, 0, 0], f'no Query: {q}'); _need(_crc(q, 5, 0b01001, 0b01001) == 0, 'CRC-5'); _need(q[5:7] == [0, 0], 'not FM0: not judged here')
        tpri = trcal / (64 / 3 if q[4] else 8); frt = next(f for lim, f in ((24.75, .19), (25.25, .10), (50, .10), (75, .07), (202, .04)) if trcal <= lim) if not q[4] else .10
        end = low[j][0] if j < len(low) else float('inf'); a = [x for x in tr if rise[-1] < x[0] < end]
        if not a: out.append([''.join(map(str, q[:17])), None]); continue
        t1 = max(rtcal, 10 * tpri); _need(t1 * (1 - frt) - 2 <= a[0][0] - rise[-1] <= t1 * (1 + frt) + 2, f'T1 {a[0][0] - rise[-1]:.2f} us instead of {t1:.2f}')
        h = _nrz([(x[0], y[0] - x[0], x[1]) for x, y in zip(a, a[1:])], tpri / 2, lambda n: frt * n * tpri / 2, 'FM0'); n = (12 * q[7] + 6 + 17) * 2; mean = (a[-1][0] - a[0][0]) / len(h)
        _need(a[-1][1] == 0 and n - 2 <= len(h) <= n, f'{len(h)} half bits instead of {n}'); h += [0] * (n - len(h))                                 # a low dummy bit cannot be seen
        pre = [1, 0] * 12 * q[7] + [1, 1, 0, 1, 0, 0, 1, 0, 0, 0, 1, 1]; _need(h[len(pre) - 12:len(pre)] == pre[-12:], 'FM0 preamble 1010v1'); d, last = [], 1
        _need(not strict or h[:len(pre)] == pre, f'strict: pilot tone is not 12 zeros but the half bits {"".join(map(str, h[:len(pre) - 12]))}')
        for k in range(len(pre), n, 2): _need(h[k] != last, 'FM0: no change at a bit border'); d.append(int(h[k] == h[k + 1])); last = h[k + 1]
        _need(d[-1] == 1, 'dummy bit'); pos, k = {0: a[0][0]}, 0                                                                                    # duty cycle and frequency variation, 6.3.1.3.2.1 and table 6.9
        for x, y in zip(a, a[1:]): k += round((y[0] - x[0]) / mean); pos[k] = y[0]
        for k in range(len(pre), n - 2, 2): 
            if k in pos and k + 2 in pos: _near(pos[k + 2] - pos[k], 2 * mean, .025 * 2 * mean, 'FM0 bit against the mean')
            if k in pos and k + 4 in pos and h[k:k + 2] == h[k + 2:k + 4] or h[k:k + 4] in ([1, 1, 0, 0], [0, 0, 1, 1]) and k + 4 in pos:
                hi = sum(min(y[0], pos[k + 4]) - max(x[0], pos[k]) for x, y in zip(a, a[1:]) if x[1] and x[0] < pos[k + 4] and y[0] > pos[k]); _need(.45 <= hi / (pos[k + 4] - pos[k]) <= .55, 'FM0 duty cycle')
        if end < float('inf'): _need(end - (a[0][0] + n * mean) >= 3 * tpri, 'T2 shorter than 3 Tpri')
        out.append([''.join(map(str, q[:17])), _bytes(d[:-1])])
    return out

# ISO 14443 type A, 106 kbit/s. Part 3 (frame delay time, table 2) from the ISO sample; coding and the pause of 2..3 us from Texas Instruments; frames from Rohde & Schwarz 1MA113; CRC_A from the RevEng catalogue
def rd_iso14443a(b, w, strict=1):
    fc = 13.56; tb = 128 / fc; low = _p(b, w, 'r', 0); sub = _p(b, w, 's', 1); fr = []; _need(_e(b, w, 'r')[0][1] == 1 and _e(b, w, 's')[0][1] == 0, 'idle levels')
    def by(c):
        if len(c) == 7: return [_by(c + [0], 1)]
        _need(len(c) % 9 == 0, f'{len(c)} bits in a frame'); o = []
        for i in range(0, len(c), 9): _need(sum(c[i:i + 9]) % 2 == 1, 'parity is not odd'); o.append(_by(c[i:i + 8], 1))
        return o
    def split(p, gap):
        o = [[p[0]]]
        for x, y in zip(p, p[1:]): o.append([y]) if y[0] - x[0] > gap else o[-1].append(y)
        return o
    def steps(st):                                                                                  # positions in half bits
        o = [0]
        for x, y in zip(st, st[1:]): n = round((y - x) / (tb / 2)); _near(y - x, n * tb / 2, .05 * tb, 'step on the bit grid'); o.append(o[-1] + n)
        return o
    for f in split(low, 2.5 * tb):
        for _, x in f: _need(2 <= x <= 3, f'pause of {x:.3f} us')
        at = steps([x for x, _ in f]); cell = {p // 2: 'ZX'[p % 2] for p in at}; _need(len(cell) == len(at), 'two pauses in one bit'); m = max(cell); s = [cell.get(k, 'Y') for k in range(m + 1)] + ['Y']
        _need(s[0] == 'Z', 'start of communication'); c = []
        for k in range(1, len(s)): c.append(int(s[k] == 'X')); _need(c[-1] or s[k] == ('Y' if s[k - 1] == 'X' else 'Z') or k == len(s) - 1, 'Miller rule for 0')
        c = c[:-1] if s[m] == 'X' else c[:-2]                                                        # end of communication: a 0 (Y after a 1, else Z), then Y
        fr.append((f[0][0], f[-1][0] + f[-1][1], 'reader', by(c), c[-1]))
    for f in split(sub, 2.5 * tb):
        g = split(f, 1.6 * 16 / fc); h = []; at = steps([x[0][0] for x in g])
        for x, p in zip(g, at):
            _need(len(x) in (4, 8), f'{len(x)} subcarrier pulses together'); h += [0] * (p - len(h)) + [1] * (len(x) // 4)
            if strict:
                for (u, _), (v, _) in zip(x, x[1:]): _near(v - u, 16 / fc, .05 * 16 / fc, f'strict: subcarrier period at {u:.2f} us')
        h += [0] * (len(h) % 2); c = [h[i:i + 2] for i in range(0, len(h), 2)]; _need(all(x in ([1, 0], [0, 1]) for x in c) and c[0] == [1, 0], 'card Manchester code'); c = [x[0] for x in c[1:]]
        fr.append((f[0][0], f[-1][0] + f[-1][1], 'card', by(c), c[-1]))
    fr.sort()
    for x, y in zip(fr, fr[1:]):
        d = y[0] - x[1]
        if x[2] == 'reader' and y[2] == 'card': n = (1236 if x[4] else 1172) / fc; _need(not strict or n - 1 / fc <= d <= n + .4 + 1 / fc, f'strict: frame delay time {d:.3f} us instead of {n:.3f}..{n + .4:.3f}')
        if x[2] == 'card': _need(d >= 1172 / fc, f'card to reader {d:.2f} us')
    for x in fr:
        if x[2] == 'reader' and x[3][0] == 0x50: _need(_crc(sum((_bits([k])[::-1] for k in x[3]), []), 16, 0x1021, 0xC6C6) == 0, 'CRC_A')          # 0x6363 mirrored: the bits come LSB first
        if x[2] == 'card' and len(x[3]) == 5: _need(x[3][0] ^ x[3][1] ^ x[3][2] ^ x[3][3] == x[3][4], 'BCC')
    return [[x[2], x[3]] for x in fr]

# Mode S replies: ICAO Annex 10 volume IV, 3.1.2.2.5 (pulses, +-0.05 us) and 3.1.2.3.3 (parity)
def _modes(b, w):
    e = _e(b, w, 'p'); out = []; i = 1; _need(e[0][1] == 0, 'idle level')
    while i < len(e):
        t0 = e[i][0]; d = []; j = i
        while j < len(e) and e[j][0] < t0 + 120.2: j += 1
        n = 112 if e[j - 1][0] - t0 > 8.2 and any(abs(x - t0 - 8) < .1 and v for x, v in e[i:j]) else 56; halves = [0] * (16 + 2 * n)
        while e[j - 1][0] > t0 + 8.2 + n: j -= 1
        for (x, v), (y, _) in zip(e[i:j], e[i + 1:j]):
            if not v: continue
            k = round((x - t0) * 2); m = round((y - x) * 2); _need(m in (1, 2), f'pulse of {y - x:.3f} us'); _near(x - t0, k / 2, .05, 'pulse position'); _near(y - x, m / 2, .05, 'pulse length')
            for q in range(k, k + m): halves[q] = 1
        _need(halves[:16] == [1, 0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0], 'preamble')
        for k in range(16, len(halves), 2): _need(halves[k] != halves[k + 1], 'pulse position code'); d.append(halves[k])
        by = _bytes(d); out.append((by, _crc(d[:-24], 24, 0xFFF409, 0) ^ int.from_bytes(bytes(by[-3:]), 'big'))); i = j   # formats 16 to 31 (first bit 1) are long; overlay = parity XOR field
    return out
def rd_adsb(b, w):
    r = _modes(b, w)
    for by, x in r: _need(by[0] >> 3 in (11, 17, 18) and x == 0, f'parity of DF {by[0] >> 3}')
    return [by for by, _ in r]
def rd_modes_address(b, w):                                                                         # AP = parity XOR address
    r = _modes(b, w)
    for by, _ in r: _need(by[0] >> 3 in (0, 4, 5, 16, 20, 21), 'format without AP field')
    return [[by[:-3], list(x.to_bytes(3, 'big'))] for by, x in r]

# KeeLoq: Microchip HCS301, DS21143B, figure 4-1, 4-2, table 8-4. TE = 100 us is the typical value of the fastest rate (65..165 us)
def rd_keeloq(b, w):
    te = 100; e = _e(b, w, 'd'); out = []; i = 1; _need(e[0][1] == 0, 'idle level')
    while i < len(e):
        x = [(e[k + 1][0] - e[k][0]) for k in range(i, min(i + 156, len(e) - 1))]; _need(e[i][1] == 1 and len(x) >= 155, 'code word too short')
        for v in x[:23]: _near(v, te, .05 * te, 'preamble')
        _near(x[23], 10 * te, .5 * te, 'header'); d = []
        for k in range(66):
            hi = x[24 + 2 * k]; bit = int(hi < 1.5 * te); d.append(bit); _near(hi, (1 if bit else 2) * te, .05 * te * (1 if bit else 2), 'high part of a bit'); rest = (2 if bit else 1) * te
            if k < 65: _near(x[25 + 2 * k], rest, .05 * rest, 'low part of a bit')
            elif len(x) == 156: _need(x[155] >= .95 * (rest + 39 * te), 'guard time shorter than 39 TE')
        out.append(_bytes(d[:64], 1) + d[64:]); i += 156                                            # LSb first: 32 encrypted, 28 serial, 4 buttons, VLOW, RPT
    return out

# EnOcean Radio Protocol 1, V1.2: a 1 is low power, a 0 is high power
def rd_enocean(b, w):
    out = []
    for r in _runs(_e(b, w, 'd'), 0, 60):
        for t, x, _ in r: _need(7.5 * round(x / 8) <= x + .5 * (round(x / 8) - 1) and abs(x - 8 * round(x / 8)) <= .5, f'bit time: {x:.3f} us')
        _rate(r, 8, 1000, 'data rate 124.875..125.125 kbit/s'); d = [1] + [1 - v for v in _nrz(r, 8, lambda n: .5, 'bit')]                        # the first 1 of the preamble looks like the pause
        _need(d[:8] == [1, 0] * 4, 'preamble'); _need(d[8:12] == [1, 0, 0, 1], 'start of frame, variant 2'); d = d[12:]; by = []
        _need(len(d) % 12 == 0, f'{len(d)} bits are no whole bytes')
        for i in range(0, len(d), 12):
            x = d[i:i + 12]; _need(x[3] == 1 - x[2] and x[7] == 1 - x[6], 'inverse bit'); _need(x[10:] == ([1, 0] if i + 12 == len(d) else [0, 1]), 'sync / end of frame'); by.append(_by(x[:3] + x[4:7] + x[8:10]))
        _need(by[-1] == (_crc(_bits(by[:-1]), 8, 7, 0) if by[-2] & 0x80 else sum(by[:-1]) & 255), 'hash'); _need(len(by) <= 21, 'too long'); out.append(by)
    return out

# Z-Wave: ITU-T G.9959 (01/2015), R2: 7.1.2.2, 7.1.3, 8.1.3
def rd_zwave(b, w, strict=1):
    out = []; prev = None
    for r in _runs(_e(b, w, 'd'), 0, 900):
        d = [0] + _nrz(r, 25, lambda n: .05 * 25 * n, 'NRZ bit'); k = 0                              # the first 0 of the preamble looks like the pause
        while d[k:k + 2] == [0, 1]: k += 2
        _need(k % 8 == 0 and k >= 80, f'preamble of {k} bits'); d = d[k:]; _need(d[:8] == [1, 1, 1, 1, 0, 0, 0, 0], 'start of frame'); d = d[8:]; d += [0] * (72 - len(d)); n = _by(d[56:64]); _need(10 <= n <= 64, f'length {n}')
        _need(len(d) <= 8 * n, 'longer than its length field'); d += [0] * (8 * n - len(d)); by = _bytes(d); x = 0xFF
        if strict: _rate(r, 25, 27 + 60, 'strict: data rate')                                                 # 27 ppm, and up to 60 ppm from the simulated board: it keeps half a clock in whole picoseconds
        for v in by[:-1]: x ^= v
        _need(x == by[-1], 'checksum'); end = r[0][0] + (k - 1 + 8 + 8 * n) * 25
        if by[5] & 15 == 3: _need(prev and prev[0][5] & 0x40 and by[:4] == prev[0][:4] and by[4] == prev[0][8] and by[8] == prev[0][4] and by[6] & 15 in (0, prev[0][6] & 15), 'acknowledge does not fit'); _need(r[0][0] - 25 - prev[1] >= 1000, 'acknowledge earlier than 1 ms')
        out.append(by); prev = (by, end)
    return out

# RC-MM: SB-Projects (times, order, modes), Linux ir-rcmm-decoder.c (32 bits, closing pulse). The wire is low during a mark. 
def rd_rcmm(b, w):
    out = []; quiet = 1000
    for r in _runs(_e(b, w, 'd'), 1, quiet):
        x = [v[1] for v in r]; _near(x[0], 416.7, .05 * 416.7, 'header mark'); _near(x[1], 277.8, .05 * 277.8, 'header space'); s = []
        for k in range(2, len(x), 2): _near(x[k], 166.7, .05 * 166.7, 'mark')
        for v in x[3::2]: n = round((v - 277.8) / 166.7); _need(0 <= n <= 3, f'space {v:.1f}'); _near(v, 277.8 + n * 166.67, .05 * (277.8 + n * 166.67), 'space'); s.append(n)
        _need(len(x) % 2 == 1 and len(s) in (6, 12, 16), f'{2 * len(s)} bits'); out.append(s)
    return out

# Daikin, 280 bits: three measured descriptions; each time must fit one of them within 5 %. IRremoteESP8266 / gist mildsunrise / blafois (bits only). The wire is low during a mark.
DAIKIN = dict(mark=(428, 450, 452), zero=(428, 420, 419), one=(1280, 1286), hmark=(3650, 3500), hspace=(1623, 1700), gap=(29000 + 428, 25000, 35000))
def rd_daikin(b, w, faster=20):
    e = _e(b, w, 'd'); _need(e[0][1] == 1 and e[-1][1] == 1, 'idle level'); x = [y[0] - z[0] for z, y in zip(e[1:], e[2:])]; i = 0; out = []
    def fits(v, *kinds):
        for k in kinds:
            if any(abs(v * faster - n) <= .05 * n for n in DAIKIN[k]): return k
        raise Bad(f'{v * faster:.0f} us (x{faster}) is none of {kinds}')
    def bits(i):
        d = []
        while 1:
            fits(x[i], 'mark')
            if i + 1 == len(x): return d, i + 1
            k = fits(x[i + 1], 'zero', 'one', 'gap'); i += 2
            if k == 'gap': return d, i
            d.append(int(k == 'one'))
    d, i = bits(0); _need(d == [0] * 5, 'leader is not five zeros')
    while i < len(x):
        fits(x[i], 'hmark'); fits(x[i + 1], 'hspace'); d, i = bits(i + 2); by = _bytes(d, 1); _need(by[:4] == [0x11, 0xDA, 0x27, 0], 'header bytes'); _need(sum(by[:-1]) & 255 == by[-1], 'checksum'); out.append(by)
    _need([len(v) for v in out] == [8, 8, 19], 'sections'); return out

# Toyota PMV-C210: rtl_433 tpms_toyota.c (52 us, sync, CRC, trailer) and the example of cdeletre/txtpms
def rd_tpms(b, w):
    out = []
    for r in _runs(_e(b, w, 'd'), 0, 260):
        h = [0] + _nrz(r, 52, lambda n: .05 * 52 * n, 'bit'); _need(h[:14] == [0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 1, 1, 1, 1], 'sync'); _need(len(h) == 14 + 144 + 3 and h[-3:] == [1, 1, 1], 'length or trailer'); d = []; last = h[13]
        for k in range(14, 158, 2): _need(h[k] != last, 'differential Manchester: no change at a bit border'); d.append(int(h[k] == h[k + 1])); last = h[k + 1]
        by = _bytes(d); _need(_crc(d[:64], 8, 7, 0x80) == by[8], 'CRC-8'); _need(_by(d[33:41]) ^ 255 == by[7], 'pressure and inverted pressure'); out.append(by)
    return out

# Bluetooth LE 1M: Core 5.4 volume 6, part A 3.1 (+-50 ppm), part B 1.2, 2.1, 2.3, 3.1.1, 3.2
def _ble(ch):
    def rd(b, w):
        out = []
        for r in _runs(_e(b, w, 'd'), 0, 20):
            d = [0] + _nrz(r, 1, lambda n: 1 / 8, 'symbol'); _rate(r, 1, 50, 'symbol rate'); _need(d[:8] == [0, 1] * 4, 'preamble'); _need(_bytes(d[8:40], 1) == [0xD6, 0xBE, 0x89, 0x8E], 'access address'); s = [1] + _bits([ch])[2:]; c = []
            for v in d[40:] + [0] * (-len(d) % 8): x = s[6]; c.append(v ^ x); s = [x] + s[:3] + [s[3] ^ x] + s[4:6]                          # x^7 + x^4 + 1; zeros at the end look like the pause
            h = _bytes(c[:16], 1); n = 16 + 8 * h[1]; _need(len(c) == n + 24, f'{len(c)} bits with length {h[1]}'); _need(_crc(c[:n], 24, 0x65B, 0x555555) == int(''.join(map(str, c[n:])), 2), 'CRC-24')
            _need(h[0] & 15 in (0, 2, 6) and 6 <= h[1] <= 37, 'not a legacy advertising packet'); out.append(_bytes(c[:n], 1))
        return out
    return rd

# Oregon Scientific 2.1: 'RF Protocol Description', June 2011. Bit clock 1024 Hz
def rd_oregon(b, w, faster=10):
    half = 1e6 / 2048 / faster; out = []; size = {(1, 13, 2, 0): 17}                                 # nibbles with checksum, for sensor 1D20
    for r in _runs(_e(b, w, 'd'), 0, 3 * half):
        h = [0] + _nrz(r, half, lambda n: .05 * n * half, 'half bit'); h += [0] * (len(h) % 2); d = []   # a low half bit at the end looks like the pause
        for k in range(0, len(h), 2): _need(h[k] != h[k + 1], 'Manchester code'); d.append(h[k])     # the bit is the level before the change
        _need(d[:32] == [0, 1] * 16, 'preamble'); _need(len(d) % 8 == 0, f'{len(d)} bits'); m = []
        for k in range(32, len(d), 2): _need(d[k] != d[k + 1], 'bit pair'); m.append(d[k + 1])
        n = [m[k] + 2 * m[k + 1] + 4 * m[k + 2] + 8 * m[k + 3] for k in range(0, len(m), 4)]; _need(n[0] == 10, 'sync nibble'); n = n[1:]; l = size.get(tuple(n[:4]), 0)
        _need(len(n) == l + 2, f'{len(n)} nibbles, sensor {n[:4]}'); _need(sum(n[:l - 2]) & 255 == n[l - 2] + 16 * n[l - 1], 'checksum'); out.append(n)
    return out

_ZW = [0xC5, 0xA2, 0x17, 0x3E]; _ADV = [0xA6, 0xA5, 0xA4, 0xA3, 0xA2, 0xC1]
_Q1, _Q2, _Q3 = (''.join(map(str, _bits(q, 17))) for q in ([129, 104, 128], [128, 197, 0], [129, 48, 0]))
READERS = {
    'gen2': (rd_gen2, [[_Q1, [44, 167]], [_Q2, [240, 53]], [_Q3, None]]),
    'gen2-fast': (rd_gen2, [[_Q2, [25, 228]], [_Q1, [94, 131]]]),
    'iso14443a-card': (rd_iso14443a, [['reader', [0x26]], ['card', [0x44, 0]], ['reader', [0x93, 0x20]], ['card', [0xDE, 0xAD, 0x5B, 0x17, 0x3F]], ['reader', [0x50, 0, 0x57, 0xCD]]]),
    'adsb': (rd_adsb, [list(bytes.fromhex(x)) for x in ('8d406b902015a678d4d220aa4bda', '5d4ca2d1973210', '923fe71b58c38216c1f50e5e00bb')]),
    'mode-s-address': (rd_modes_address, [[list(bytes.fromhex('a01838d7203c51c32ce09b')), [0x4C, 0xA2, 0xD1]], [list(bytes.fromhex('200017b9')), [0x3F, 0xE7, 0x1B]]]),
    'keeloq': (rd_keeloq, [[231, 81, 58, 156, 166, 210, 176, 69, 0, 0], [231, 81, 58, 156, 166, 210, 176, 69, 0, 1]]),
    'enocean': (rd_enocean, [[0xA5, 0x08, 0x5F, 0xE4, 0x0A, 0x01, 0x82, 0x5D, 0xAB, 0x80, 0x61], [0xD5, 0x09, 0x05, 0x13, 0xC7, 0x3E, 0x80, 0x5D]]),
    'enocean-sum': (rd_enocean, [[0xD5, 0x09, 0x05, 0x13, 0xC7, 0x3E, 0x00, 0xFB], [0xF6, 0x50, 0xFE, 0xF7, 0x2B, 0x9D, 0x30, 0x33]]),
    'zwave': (rd_zwave, [_ZW + [1, 0x41, 6, 13, 13, 0x25, 1, 0xFF, 44], _ZW + [13, 3, 6, 10, 1, 178], _ZW + [1, 1, 7, 12, 0xFF, 0x20, 2, 103], _ZW + [1, 0x41, 8, 12, 43, 0x25, 2, 249]]),
    'rcmm': (rd_rcmm, [[2, 1, 0, 1, 2, 3], [0, 0, 3, 2, 0, 0, 3, 1, 0, 2, 1, 3], [0, 2, 1, 2, 3, 0, 1, 1, 3, 3, 0, 0, 0, 3, 2, 2]]),
    'daikin-ir': (rd_daikin, [[17, 218, 39, 0, 197, 0, 0, 215], [17, 218, 39, 0, 66, 0, 0, 84], [17, 218, 39, 0, 0, 73, 60, 0, 80, 0, 0, 6, 96, 0, 0, 193, 128, 0, 142]]),
    'tpms': (rd_tpms, [[202, 254, 186, 190, 222, 32, 128, 67, 12], [53, 167, 196, 29, 77, 159, 41, 100, 218]]),
    'ble-adv': (_ble(38), [[0x42, 9] + _ADV + [1, 2, 3], [0x42, 9] + _ADV + [2, 10, 0xF4]]),
    'ble-adv-name': (_ble(37), [[0x40, 20] + _ADV + [2, 1, 6, 10, 9] + list(b'Bouncer!!')]),
    'oregon': (rd_oregon, [[1, 13, 2, 0, 4, 5, 11, 8, 5, 7, 2, 0, 3, 6, 0, 3, 4, 3, 14], [1, 13, 2, 0, 1, 15, 6, 12, 9, 8, 0, 8, 1, 4, 0, 0, 5, 10, 1]]),
}
