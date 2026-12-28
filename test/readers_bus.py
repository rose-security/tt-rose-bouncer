"""Readers for wired buses, written from the published formats only. Every reader sees only the edges on the wires."""
class Bad(Exception): pass
def _need(c, m):
    if not c: raise Bad(m)
def _near(x, nom, tol, what): _need(abs(x - nom) <= tol, f'{what}: {x:.3f} us instead of {nom}')
def _by(bits, lsb=0): _need(len(bits) == 8, f'{len(bits)} bits in a byte'); return int(''.join(map(str, bits[::-1] if lsb else bits)), 2)
def _bytes(bits, lsb=0): _need(len(bits) % 8 == 0, f'{len(bits)} bits are no whole bytes'); return [_by(bits[i:i + 8], lsb) for i in range(0, len(bits), 8)]
def _e(b, w, n): return [(t / 1000, v) for t, v in b.edges(w[n])]                                    # (microseconds, new level); the first entry is the level at the start
def _at(e, t):
    v = e[0][1]
    for x, y in e:
        if x > t: break
        v = y
    return v

# ---- UNI/O. Microchip DS22076D (bus) and DS22067J (11XX memories)
def rd_unio(b, w):
    """Manchester, 1 = rising edge in the middle, MSB first. Standby pulse 600 us, low 5 us, 0x55, then MAK/SAK after every byte."""
    e = _e(b, w, 'd'); x = e[1:]; i = 0; out = []; last = None; fresh = True; late = []              # fresh: a standby pulse is needed before the next command
    if e[0][1] and len(x) > 2 and x[1][0] - x[0][0] > .05 and x[2][0] - x[1][0] >= 600: i = 2          # the rising edge a memory needs after power-on, before the first standby pulse: DS22067J 3.1 and 6.0, DS22076D 3.0
    while i < len(x):
        if x[i][1]: i += 1; continue
        t0 = x[i][0]; idle = t0 - (x[i - 1][0] if i else e[0][0]); standby = idle >= 600
        _need(standby or (idle >= 10 and not fresh), f'only {idle:.2f} us high before the start header at {t0:.1f}')
        _need(x[i + 1][0] - t0 >= 5, 'THDR shorter than 5 us')
        hd = x[i + 2:i + 10]; T = (hd[7][0] - hd[0][0]) / 7                                           # the 8 middle edges of 0x55
        _need([v for _, v in hd] == [0, 1] * 4, 'header is not 0x55'); _need(10 * .995 <= T <= 100, f'bit period {T:.3f} us')
        for k, (t, _) in enumerate(hd): _near(t, hd[0][0] + k * T, .06 * T, 'header edge')
        ref = hd[7][0]; end = ref + T / 2; i += 10
        def bit(m, tol, must=1):                                                                     # the one edge in the middle of the bit; edges elsewhere only at the bit borders
            nonlocal i
            got = None
            while i < len(x) and x[i][0] < m + .75 * T:
                d = x[i][0] - m
                if abs(d) < .25 * T: _need(got is None, f'two edges in one bit at {m:.1f}'); _need(abs(d) <= tol * T, f'edge {d:+.2f} us off the middle at {m:.1f}'); got = x[i]
                elif d >= .25 * T: break
                else: _need(abs(d + T / 2) <= .06 * T, f'border edge {d + T / 2:+.2f} us off at {m:.1f}')
                i += 1
            _need(got or not must, f'no edge in the bit at {m:.1f}'); return got
        fr = []; rd = None
        m = bit(ref + T, .06); _need(m[1] == 1, 'no MAK after the header'); ref = m[0]
        _need(bit(ref + T, .06, 0) is None, 'somebody answers the header')
        while True:
            slave = rd is not None and len(fr) >= rd
            bits = [bit(ref + (2 + k) * T, .25 if slave else .06)[1] for k in range(8)]; fr.append(_by(bits))
            m = bit(ref + 10 * T, .06); mak = m[1]; ref = m[0]
            s = bit(ref + T, .25, 0); sak = bool(s and s[1])
            if len(fr) == 2: rd = {3: 4, 5: 2, 6: 2}.get(fr[1], None)                                  # READ, RDSR, CRRD: from here the memory talks
            if not sak: fr.append('no SAK')
            if not mak or not sak: break
        if not standby and fr[0] != last: late.append(f'device {fr[0]:#x} selected after {last:#x} with only {idle:.1f} us high, a new device needs a standby pulse of 600 us')
        last = fr[0]; fresh = mak or not sak; out.append(fr)
        while i < len(x) and x[i][0] < ref + 1.56 * T: i += 1
    _need(not late, '; '.join(late)); return out

# ---- S-Link / Control A1
def rd_slink(b, w):
    """Idle high. Low 2400 us = start, 1200 = one, 600 = zero, 600 us high between them, MSB first. 3 ms high before a new message."""
    e = _e(b, w, 'd'); x = e[1:]; out = []; bits = None; _need(e[0][1] == 1 and x[-1][1] == 1, 'idle is not high')
    for i in range(0, len(x) - 1, 2):
        t, L = x[i][0], x[i + 1][0] - x[i][0]; H = t - (x[i - 1][0] if i else e[0][0])
        if L > 1800:
            _near(L, 2400, 120, 'start'); _need(H >= 3000, f'only {H:.0f} us rest before a message')
            if bits is not None: out.append(_bytes(bits)); _need(len(out[-1]) > 1, 'fewer than 2 bytes')
            bits = []
        else:
            _near(H, 600, 30, 'gap'); one = L > 900; _near(L, 1200 if one else 600, 60 if one else 30, 'bit'); bits.append(int(one))
    return out + [_bytes(bits)]

# ---- LANC
def rd_lanc(b, w):
    """9600 baud, idle high, start bit low, a data 1 is low, LSB first. 8 bytes per picture field, more than 5 ms rest before the first."""
    e = _e(b, w, 'd'); x = e[1:]; T = 104; out = []; i = 0; end = e[0][0]; prev = first = None
    while i < len(x):
        t = x[i][0]; _need(x[i][1] == 0, 'no start bit'); bits = []
        if t - end > 5000:
            _need(not out or len(out[-1]) == 8, 'frame has not 8 bytes'); out.append([])
            if first: _need(16683 * .95 <= t - first <= 20000 * 1.05, f'field of {t - first:.0f} us')
            first = t
        else: _need(1200 * .995 <= t - prev <= 1400 * 1.005, f'{t - prev:.0f} us between two start bits')
        while i < len(x) and x[i][0] < t + 9.5 * T: k = round((x[i][0] - t) / T); _near(x[i][0] - t, k * T, .05 * T + .005 * k * T, 'bit edge'); i += 1
        out[-1].append(_by([1 - _at(e, t + (k + 1.5) * T) for k in range(8)], 1)); _need(_at(e, t + 9.5 * T) == 1, 'stop bit'); end = t + 9 * T; prev = t
    _need(len(out[-1]) == 8, 'frame has not 8 bytes'); return out

# ---- SPMI
def _spmi(b, w, f, ack):
    """SSC = data high one clock, low one clock, clock low. Data changes on the rising edge, is read on the falling edge. Odd parity.
    Bus park: low while the clock is high, whenever the driver changes and at the end. Version 2 adds acknowledge + bus park after writes."""
    c = _e(b, w, 'sclk'); s = _e(b, w, 'sdata'); T = 1 / f; out = []; ev = sorted([(t, 0, v) for t, v in c[1:]] + [(t, 1, v) for t, v in s[1:]])
    ssc = [s[i][0] for i in range(1, len(s)) if s[i][1] and not _at(c, s[i][0])]; _need(c[0][1] == 0 and s[0][1] == 0, 'bus is not low at rest')
    for n, t in enumerate(ssc):
        stop = ssc[n + 1] if n + 1 < len(ssc) else 1e18; d = [q for q in s if q[0] > t][0]; ck = [q for q in c if t < q[0] < stop]; _need(ck, 'start condition without clocks')
        _near(d[0] - t, T, .05 * T, 'SSC high'); _near(ck[0][0] - d[0], T, .05 * T, 'SSC low')
        up = [q for q, v in ck if v]; dn = [q for q, v in ck if not v]; _need(len(up) == len(dn), 'clock does not end low')
        for u, q in zip(up, dn): _need(q - u >= .45 * T * .995, f'clock high only {q - u:.3f} us')      # 45 % of the period: MIPI RFFE 1.10 table 2 (sister standard; no public SPMI value found)
        for q, u in zip(dn, up[1:]): _need(q + .45 * T * .995 <= u, f'clock low only {u - q:.3f} us')      # the same table
        for q, v in s:                                                                              # data may move only after a rising edge, before the falling edge
            if d[0] < q < stop: _need(_at(c, q) == 1, f'data moves while the clock is low at {q:.2f}')
        bits = [_at(s, q - .001) for q in dn]; p = 0
        def frame(n):
            nonlocal p
            v = bits[p:p + n]; _need(len(v) == n, 'frame cut off'); _need(sum(v) % 2 == 1, f'parity is not odd: {v}'); p += n; return v[:-1]
        def park():
            nonlocal p
            _need(p < len(bits) and bits[p] == 0, f'no bus park at bit {p}'); p += 1
        v = frame(13); fr = [_by([0] * 4 + v[:4]), _by(v[4:])]; cmd = fr[1]
        ad, wr, rd = (0, 0, 0) if cmd >= 0x80 or 0x10 <= cmd <= 0x13 else (0, 0, 1) if cmd >= 0x60 else (0, 1, 0) if cmd >= 0x40 else \
            (2, 0, cmd % 8 + 1) if cmd >= 0x38 else (2, cmd % 8 + 1, 0) if cmd >= 0x30 else (1, 0, cmd % 16 + 1) if cmd >= 0x20 else (1, cmd % 16 + 1, 0) if cmd < 0x10 else (None,) * 3
        _need(ad is not None, f'command {cmd:#x} is not known to this reader')
        fr += [_by(frame(9)) for _ in range(ad + wr)]; park()
        if rd: fr += [_by(frame(9)) for _ in range(rd)]; park()
        elif ack: _need(p < len(bits), 'no acknowledge'); fr.append('ACK' if bits[p] else 'NACK'); p += 1; park()
        _need(p == len(bits), f'{len(bits) - p} clocks too many'); out.append(fr)
    return out
def rd_spmi2(b, w): return _spmi(b, w, 2.0, 1)
def rd_spmi1(b, w): return _spmi(b, w, .5, 0)

# ---- I3C. MIPI I3C Basic 1.0
def rd_i3c(b, w):
    """START/STOP as I2C. Address + R/W + acknowledge (open drain). Write: ninth bit = odd parity. Read: ninth bit 1 = more, 0 = end; the master ends early with a START there."""
    c = _e(b, w, 'scl'); s = _e(b, w, 'sda'); up = [t for t, v in c[1:] if v]; dn = [t for t, v in c[1:] if not v]; _need(c[0][1] and s[0][1], 'bus is not high at rest')
    con = [(t, 'P' if v else 'S') for t, v in s[1:] if _at(c, t)]; out = []; free = True; fall = {}  # fall: rising edge of SCL -> (falling edge before, falling edge after)
    for u in up: fall[u] = (max(q for q in dn if q < u), min([q for q in dn if q > u], default=None))
    for u in up: lo, hi = u - fall[u][0], fall[u][1] and fall[u][1] - u; _need(.032 <= lo <= 100.5 and (hi is None or .032 <= hi), f'clock low {lo:.3f}, high {hi}')
    for q, _ in s[1:]: u = [z for z in up if z >= q]; _need(_at(c, q) or u[0] - q >= .003, 'less than 3 ns setup')
    for i, (t, k) in enumerate(con):
        if k == 'S': _need(min(q for q in dn if q > t) - t >= .0384, 'tCAS')
        if t > up[0]: _need(t - max(q for q in up if q < t) >= .0192, 'tCBP / tCBSr')
        if k == 'P': _need(i + 1 == len(con) or con[i + 1][0] - t >= .0384, 'bus free time'); free = True; continue
        _need(i + 1 < len(con), 'no STOP at the end'); stop, end = con[i + 1]; cl = [u for u in up if t < u < stop]; bits = [_at(s, u) for u in cl]
        if len(bits) == 1 and end == 'P': out[-1].append('STOP'); continue                           # START and STOP straight after a read that the master cut off
        f = [bits[j:j + 9] for j in range(0, len(bits), 9)]
        cut = len(bits) % 9 == 0                                                                     # the START came inside the high ninth clock; else one more clock carries the START or STOP
        if not cut: _need(len(f.pop()) == 1, 'cut off byte')
        for j, u in enumerate(cl[:9]): _need(j < 8 and not free or u - fall[u][0] >= .2, 'open drain low shorter than 200 ns')
        for u in cl[9:9 * len(f)]: _need(u - fall[u][0] >= .95 * .25 and (fall[u][1] is None or fall[u][1] - u >= .95 * .25), 'faster than 2 MHz')
        a = _by(f[0][:8]); fr = ['S' if free else 'Sr', a, 'NACK' if f[0][8] else 'ACK']; free = False; fr += [_by(g[:8]) for g in f[1:]]
        if f[0][8]: _need(len(f) == 1, 'data after a NACK')
        elif a & 1:
            _need(len(f) > 1 and all(g[8] for g in f[1:-1]) and f[-1][8] == cut and (not cut or end == 'S'), f'T bits {[g[8] for g in f[1:]]}'); fr.append('cut by master' if cut else 'ended by target')
        else: _need(not cut and all(sum(g) % 2 for g in f[1:]), 'parity of write data')
        if end == 'P': fr.append('STOP')
        out.append(fr)
    return out

# ---- DisplayPort AUX. DisplayPort 1.2, 2.7 and 3.4.1.2
def rd_aux(b, w):
    """Manchester II, 1 Mbit/s, half bit 0.4 to 0.6 us, 0 = low then high, 1 = high then low. 26..32 zeros, high 2 us, low 2 us, data MSB first, high 2 us, low 2 us.
    Reply after at most 300 us, else the next request after 400 us. The rest level cannot be judged: the real pair has no level at rest."""
    e = _e(b, w, 'd'); x = e[1:]; out = []; g = [[x[0]]]; end = None; req = None; late = []
    for a in x[1:]: g[-1].append(a) if a[0] - g[-1][-1][0] < 5 else g.append([a])
    for q in g:
        T = (q[40][0] - q[0][0]) / 40; _need(.4 <= T <= .6, f'half bit {T:.3f} us'); h = []
        for (t, v), (u, _) in zip(q, q[1:]): n = round((u - t) / T); _near(u - t, n * T, .05 * n * T, 'half bits'); h += [v] * n
        z = 0
        while h[2 * z:2 * z + 2] == [0, 1]: z += 1
        _need(26 <= z <= 32, f'{z} zeros before the data'); _need(h[2 * z:2 * z + 8] == [1] * 4 + [0] * 4, 'end of sync'); _need(h[-8:] == [1] * 4 + [0] * 4, 'stop')
        m = h[2 * z + 8:-8]; _need(len(m) % 2 == 0 and all(m[k] != m[k + 1] for k in range(0, len(m), 2)), 'no Manchester code'); by = _bytes(m[::2])
        if req is None or q[0][0] - end >= 400:                                                      # a request
            if req is not None: out.append('no reply')
            cmd = by[0] >> 4; rd = cmd & 1; _need(cmd in (8, 9) or not cmd & 8 and cmd & 3 != 3, f'request command {cmd}'); _need(len(by) == 4 + (0 if rd else by[3] + 1) and by[3] < 16, f'length {by}'); req = by
        else:
            _need(.01 <= q[0][0] - end <= 300, 'reply too late'); _need(by[0] & 15 == 0, 'reply is not padded with 0000'); r = by[0] >> 4; rd = req[0] >> 4 & 1; nat = req[0] >> 7; n = len(by) - 1
            if r == 0: _need(1 <= n <= req[3] + 1 if rd else n <= 1, f'{n} bytes in an ACK')
            elif r == 1 and not rd: late += [] if n == 1 else [f'reply {by}: AUX NACK to a write must be followed by the number of written bytes']
            else: _need(r in (2, 4, 8) and n == 0, f'reply {by}')
            req = None
        out.append(by); end = q[-1][0]
    _need(not late, '; '.join(late)); return out

# ---- ARINC 717, Harvard biphase
def rd_arinc(b, w):
    """An edge at every bit start, one more in the middle of a 1. 768 bit/s (here 100 times faster), 64 words of 12 bits per second, LSB first,
    the first word of the four subframes is 1107, 2670, 5107, 6670 octal. 0.1 % rate."""
    x = [t for t, _ in _e(b, w, 'd')[1:]]; T = 1e6 / 76800; at = [x[0]]; bits = []; i = 0
    while i + 1 < len(x):
        if x[i + 1] - x[i] > .75 * T: bits.append(0); i += 1
        elif i + 2 < len(x): _near(x[i + 1] - x[i], T / 2, .05 * T, 'half bit'); bits.append(1); i += 2
        else: break
        at.append(x[i]); _near(at[-1] - at[-2], T, .05 * T, 'bit')
    n = len(bits) // 768; _need(n, 'no whole subframe'); wd = [sum(v << k for k, v in enumerate(bits[j:j + 12])) for j in range(0, 768 * n, 12)]
    for k in range(n): _near(at[768 * (k + 1)] - at[768 * k], 10000, 10, 'subframe'); _need(wd[64 * k] == (0o1107, 0o2670, 0o5107, 0o6670)[k % 4], f'sync word {wd[64 * k]:o}')
    rest = bits[768 * n:]; nx = (0o1107, 0o2670, 0o5107, 0o6670)[n % 4]; _need(all(v == nx >> k & 1 for k, v in enumerate(rest[:12])), 'what follows is not the next sync word')
    return [wd[64 * k + 1:64 * k + 64] for k in range(n)]

# ---- Closed captions. FCC 47 CFR 73.699 figure 17 (2007 edition)
def rd_caption(b, w):
    """Line 21 of each field: 7 cycles of 32 x line rate, 2 bits low, start bit 1, two bytes of 7 bits + odd parity, LSB first. Times from the falling edge of the sync."""
    y = _e(b, w, 'sync'); v = _e(b, w, 'v'); H = 1e6 / 15734.264; T = H / 32; out = []; dn = [t for t, l in y[1:] if not l]; g = [[v[1]]]; wid = {}
    for (t, l), (u, _) in zip(y[1:], y[2:]):
        if not l: wid[t] = u - t
    for a in v[2:]: g[-1].append(a) if a[0] - g[-1][-1][0] < 100 else g.append([a])
    for q in g:
        s = max(t for t in dn if t < q[0][0]); k = dn.index(s); n = 0
        while wid[dn[k]] > 4 and wid[dn[k]] < 6: n += 1; k -= 1                                      # normal line syncs since the last equalizing pulse: line 10 is the first one
        _need(n == 12, f'data on line {n + 9}'); eq = dn[k - 17:k + 1]; _need([round(wid[t] / 2.3) for t in eq] == [1] * 6 + [12] * 6 + [1] * 6, 'vertical sync')
        fld = 1 if abs(dn[k + 1] - dn[k] - H / 2) < 1 else 2                                          # field 1: the vertical sync starts together with a line, field 2: in the middle of a line
        t0 = q[0][0]; _near(t0 - s, 10.074 + T / 4, .5, 'start of the run-in'); _need(q[0][1] == 1 and len(q) >= 15, 'no run-in')
        for j in range(14): _near(q[j][0] - t0, j * T / 2, .05 * T, 'run-in edge')
        st = q[14][0]; _near(st - q[13][0], 3.972, .05 * 3.972, 'low before the start bit'); _near(st - s, 27.452, .5, 'start bit')
        for t, _ in q[14:]: r = round((t - st) / T); _near(t - st, r * T, .05 * T + .005 * r * T, 'data edge')
        d = [_at(v, st + (r + .5) * T) for r in range(17)]; _need(d[0] == 1, 'start bit'); _need(q[-1][0] - st <= 17 * T * 1.005, 'too long')
        for z in (d[1:9], d[9:]): _need(sum(z) % 2 == 1, f'parity of {z}')
        out.append([fld] + [_by(z, 1) & 127 for z in (d[1:9], d[9:])])
    return out

# ---- HP-IL. HP Journal January 1983, pages 5 to 12
def rd_hpil(b, w):
    """Three levels. 1 = 1 us plus, 1 us minus, 2 us rest; 0 = minus first. The first of 11 bits has the pulses twice (6 us). C2 C1 C0 D7..D0. One list per direction."""
    def side(p, n):
        P = _e(b, w, p); N = _e(b, w, n); ts = sorted({t for t, _ in P[1:]} | {t for t, _ in N[1:]}); lv = [_at(P, t) - _at(N, t) for t in ts]; out = []; i = 0; bits = []; pe = None
        _need(not any(_at(P, t) and _at(N, t) for t in ts), 'both wires high')
        while i < len(ts):
            j = i
            while lv[j]: j += 1
            q = lv[i:j]; _need(q in ([1, -1], [-1, 1], [1, -1] * 2, [-1, 1] * 2), f'pulses {q}')
            for a in range(i, j): _near(ts[a + 1] - ts[a], 1, .05, 'pulse')
            if len(q) == 4: _need(len(bits) in (0, 11), f'{len(bits)} bits in a frame'); out += [bits] if bits else []; bits = []
            else: _need(bits, 'no sync bit first'); _near(ts[i] - pe, 2, .1, 'rest between bits')
            bits = bits + [int(q[0] > 0)]; pe = ts[j]; i = j + 1
        out.append(bits); _need(len(bits) == 11, 'last frame cut off'); return [[4 * f[0] + 2 * f[1] + f[2], _by(f[3:])] for f in out]
    return side('ap', 'an'), side('bp', 'bn')

# ---- Hall sensors, 120 degrees apart. TI MCT8316Z table 8-3, Allegro A4923
RING = ['100', '110', '010', '011', '001', '101']
def rd_bldc(b, w):
    """Six codes, neighbours differ in one wire, 000 and 111 are impossible. A step is 60 electrical degrees: 833.3 us at 3000 turns per minute with 4 pole pairs.
    Returns (code, + or - for one step on the ring, first, jump, impossible). Which way is forward is not published, it depends on the wiring."""
    e = [_e(b, w, n) for n in 'abc']; ts = sorted(t for x in e for t, _ in x[1:]); ts = [t for i, t in enumerate(ts) if not i or t - ts[i - 1] > 1]; out = []; old = None
    for t, u in zip(ts, ts[1:]): _near(u - t, 60e6 / 3000 / 24, .05 * 833.3, 'step')
    for t in ts:
        c = ''.join(str(_at(x, t + 1)) for x in e)
        if c not in RING: out.append((c, 'impossible')); old = None; continue
        d = None if old is None else (RING.index(c) - RING.index(old)) % 6
        out.append((c, {None: 'first', 1: '+', 5: '-'}.get(d, 'jump'))); old = c
    return out

_words = [(857 + 1373 * k) % 4096 for k in range(252)]                                                 # what the host sent: 12-bit words, low byte first
READERS = {
    'unio': (rd_unio, [[160, 150], [161, 'no SAK'], [160, 108, 1, 46, 197, 29], [160, 3, 4, 177, 92, 7, 233], [160, 6, 58, 208], [160, 150], [160, 5, 2], [160, 110, 4]]),
    'slink': (rd_slink, [[192, 106], [200, 106, 83], [200, 20], [192, 47]]),
    'lanc': (rd_lanc, [[24, 51, 0, 0, 130, 64, 217, 35], [40, 53, 70, 154, 4, 65, 7, 97], [0, 0, 0, 0, 20, 64, 94, 43]]),
    'spmi': (rd_spmi2, [[11, 83, 44, 'ACK'], [11, 109, 228], [11, 181, 'ACK'], [11, 2, 167, 1, 211, 94, 'ACK'], [11, 33, 58, 151, 8], [4, 90, 97, 'NACK'],
                        [11, 16, 'ACK'], [11, 0, 70, 242, 'ACK'], [11, 39, 113, 11, 48, 85, 122, 159, 196, 233, 14]]),
    'spmi-v1': (rd_spmi1, [[11, 83, 44], [11, 109, 228], [11, 181], [11, 2, 167, 1, 211, 94], [11, 33, 58, 151, 8],
                           [11, 47, 196, 17, 76, 135, 194, 253, 56, 115, 174, 233, 36, 95, 154, 213, 16, 75, 134],
                           [11, 15, 21, 5, 88, 171, 254, 81, 164, 247, 74, 157, 240, 67, 150, 233, 60, 143, 226]]),
    'i3c': (rd_i3c, [['S', 252, 'ACK'], ['Sr', 164, 'ACK', 42, 196, 97], ['Sr', 165, 'ACK', 229, 7, 58, 'ended by target', 'STOP'], ['S', 86, 'NACK', 'STOP'],
                     ['S', 165, 'ACK', 157, 16, 'cut by master'], ['Sr', 164, 'ACK', 19, 'STOP'], ['S', 165, 'ACK', 182, 'cut by master', 'STOP'], ['S', 252, 'ACK', 6, 'STOP']]),
    'dp-aux': (rd_aux, [[144, 2, 2, 5], [0, 119, 1, 129, 0, 36, 97], [128, 1, 3, 1, 58, 5], [16, 1], [80, 0, 80, 15], 'no reply', [64, 0, 80, 0, 183], [32]]),
    'arinc717': (rd_arinc, [_words[k:k + 63] for k in range(0, 252, 63)]),
    'caption': (rd_caption, [[1, 20, 44], [2, 15, 83], [1, 82, 111], [2, 0, 127], [1, 115, 101]]),
    'hpil': (rd_hpil, ([[4, 65], [5, 0], [5, 96], [0, 46], [0, 53], [2, 10], [6, 0], [0, 195]], [[4, 65], [5, 0], [0, 46], [0, 53], [2, 10], [5, 64], [7, 0], [0, 195]])),
    'bldc': (rd_bldc, list(zip('100 110 010 011 001 101 100 110 100 101 001 011 010 110 111 101 100 000 010 011 101 111 110 000 011 000 001 101'.split(),
                               'first + + + + + + + - - - - - - impossible first + impossible first + jump impossible first impossible first impossible first +'.split()))),
}
