# Independent readers for the setups that sigrok cannot read. Runs inside languages.py, after all setups are defined.
# A reader sees only the edges on the wires, uses only the bit times of the standard, and knows nothing about our programs.
import functools as _ft
class Bad(Exception): pass
def _need(c, m):
    if not c: raise Bad(m)
def _near(x, nom, tol, what): _need(abs(x - nom) <= tol, f'{what}: {x:.2f} us instead of {nom}')
def _by(bits, lsb=0): _need(len(bits) == 8, f'{len(bits)} bits in a byte'); return int(''.join(map(str, bits[::-1] if lsb else bits)), 2)
def _bytes(bits, lsb=0): _need(len(bits) % 8 == 0, f'{len(bits)} bits are no whole bytes'); return [_by(bits[i:i + 8], lsb) for i in range(0, len(bits), 8)]
def _e(b, w, n): return [(t / 1000, v) for t, v in b.edges(w[n])]                                    # (microseconds, new level); the first entry is the level at the start
def _p(b, w, n, lev): e = _e(b, w, n); return [(e[i][0], e[i + 1][0] - e[i][0]) for i in range(1, len(e) - 1) if e[i][1] == lev]   # (start, length) of all pulses with this level
def _at(e, t):
    v = e[0][1]
    for x, y in e:
        if x > t: break
        v = y
    return v
def _crc_x25(by):                                                                                     # HDLC, AX.25, LocalTalk: bits as sent, lowest first
    c = 0xFFFF
    for v in by:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0x8408 if c & 1 else 0)
    return c ^ 0xFFFF
def _hdlc(bits, fcs):
    s = ''.join(map(str, bits)); f = [i for i in range(len(s) - 7) if s[i:i + 8] == '01111110']; out = []
    for a, z in zip(f, f[1:]):
        c = s[a + 8:z]
        if len(c) < 16: continue
        _need('111111' not in c, 'six ones inside a frame'); d = c.replace('111110', '11111'); x = _bytes([int(q) for q in d], 1)
        if fcs: _need(_crc_x25(x[:-2]) == x[-2] | x[-1] << 8, 'wrong check sequence on the wire'); x = x[:-2]
        out.append(x)
    return out

def rd_dshot(b, w):
    p = _p(b, w, 'd', 1); bits = []
    for i, (t, l) in enumerate(p):
        bits.append(int(l > 0.9)); _near(l, (0.625, 1.25)[bits[-1]], 0.06, 'pulse')
        if i: _near(t - p[i - 1][0], 1.67, 0.04, 'bit time')
    return _bytes(bits)
def rd_arinc(b, w):
    p = sorted([(t, l, 1) for t, l in _p(b, w, 'p', 1)] + [(t, l, 0) for t, l in _p(b, w, 'n', 1)]); words = [[]]
    for i, (t, l, v) in enumerate(p):
        _near(l, 5, 0.25, 'pulse')
        if i:
            d = t - p[i - 1][0]
            if d > 20: _need(d >= 50, f'only {d - 10:.1f} us between words'); words.append([])
            else: _near(d, 10, 0.2, 'bit time')
        words[-1].append(v)
    return [_bytes(x, 1) for x in words]
def rd_sirc(b, w):
    lo, hi = _p(b, w, 'd', 0), _p(b, w, 'd', 1); _near(lo[0][1], 2400, 60, 'start pulse'); bits = []
    for t, l in hi[:12]: _near(l, 600, 30, 'space')
    for t, l in lo[1:13]: bits.append(int(l > 900)); _near(l, (600, 1200)[bits[-1]], 30, 'mark')
    return [int(''.join(map(str, x[::-1])), 2) for x in (bits[:7], bits[7:12])]
def rd_hdq(b, w):
    p = _p(b, w, 'd', 0); out = []; bits = []
    for i, (t, l) in enumerate(p):
        if l >= 190: _need(not bits, 'a break inside a byte'); out.append('break'); continue
        _need(l <= 50 or 80 <= l <= 145, f'low for {l:.0f} us is no bit'); bits.append(int(l <= 50))
        if len(bits) < 8: _need(i + 1 < len(p) and 190 <= p[i + 1][0] - t <= 260, 'bit time')
        else: out.append(_by(bits, 1)); bits = []
    return out
def rd_joybus(b, w):
    bits = []
    p = _p(b, w, 'd', 0); _need(len(p) == 42, f'{len(p)} bits'); _need(p[41][1] < 2.3, 'stop bit of the controller')
    for t, l in p[:41]: bits.append(int(l < 2)); _near(l, (3, 1)[bits[-1]], 0.25, 'low time')
    _need(bits[8] == 1, 'stop bit of the console'); bits.append(1); return _bytes(bits[:8]) + _bytes(bits[9:41])
def rd_sent(b, w):
    f = [t for t, v in _e(b, w, 'd')[1:] if v == 0]; d = [y - x for x, y in zip(f, f[1:])]; tick = d[0] / 56; out = []; _need(2.4 <= tick <= 3.6, f'tick {tick:.2f} us')
    for t, l in _p(b, w, 'd', 0): _need(l >= 4 * tick, 'low time')
    for x in d: n = x / tick; _need(abs(n - round(n)) < 0.2, 'not a whole number of ticks'); out.append('sync' if round(n) == 56 else round(n) - 12)
    return out
def rd_hx711(b, w):
    d = _e(b, w, 'dt'); p = [(t, l) for t, l in _p(b, w, 'sck', 1)]; bits = []; e = _e(b, w, 'sck')
    if e[-1][1] == 0 and len(p) < 50 and e[-2][1] == 1: pass
    _need(len(p) == 50, f'{len(p)} clocks'); _need(all(0.2 <= l < 50 for t, l in p), 'clock high for too long: the HX711 would switch off')
    for k in (0, 25):
        _need(_at(d, p[k][0] - 0.05) == 0, 'read before the sample was ready'); bits += [_at(d, t + l - 0.05) for t, l in p[k:k + 24]]
        _need(_at(d, p[k + 24][0] + p[k + 24][1] - 0.05) == 1, 'data must be high at the 25th clock')
    return _bytes(bits)
def rd_ssi(b, w):
    d = _e(b, w, 'd'); f = [t for t, v in _e(b, w, 'clk')[1:] if v == 0]; g = [[f[0]]]
    for x, y in zip(f, f[1:]): g.append([y]) if y - x > 15 else g[-1].append(y)
    return [int(''.join(str(_at(d, t - 0.05)) for t in x[1:]), 2) for x in g]
def _pulse_uart(bit, lo, hi, parity, spacing, b, w):
    p = _p(b, w, 'd', 0); out = []; i = 0; last = None
    for t, l in p: _need(lo <= l <= hi, f'pulse of {l:.2f} us')
    f = [t for t, l in p]
    while i < len(f):
        s = f[i]; k = [round((t - s) / bit) for t in f[i:] if t - s < bit * (9.5 + parity)]
        for t in f[i:i + len(k)]: _need(abs((t - s) / bit - round((t - s) / bit)) < 0.1, 'pulse at the wrong place')
        v = [int(n not in k) for n in range(1, 9 + parity)]; _need(not parity or sum(v) % 2 == 0, 'parity'); _need(last is None or s - last > bit * spacing, 'characters too close')
        out.append(_by(v[:8], 1)); last = s; i += len(k)
    return out
def rd_hdlc(b, w): d = _e(b, w, 'd'); return _hdlc([_at(d, t - 0.02) for t, v in _e(b, w, 'clk')[1:] if v == 1], 0)
def rd_j1850(b, w):
    e = _e(b, w, 'd'); s = [(e[i][1], e[i + 1][0] - e[i][0]) for i in range(1, len(e) - 1)]; _need(s[0][0] == 1, 'start'); _near(s[0][1], 200, 18, 'start of frame'); bits = []
    for v, l in s[1:]: long = l > 96; _near(l, (64, 128)[long], 15, 'symbol'); bits.append(int(long) ^ v)
    x = _bytes(bits); c = 0xFF
    for v in x[:-1]:
        c ^= v
        for _ in range(8): c = (c << 1 ^ (0x1D if c & 128 else 0)) & 255
    return x + ['crc ok' if c ^ 0xFF == x[-1] else 'crc wrong']
def rd_tm1637(b, w):
    c, d = _e(b, w, 'clk'), _e(b, w, 'dio'); ev = sorted([(t, 'c', v) for t, v in c[1:]] + [(t, 'd', v) for t, v in d[1:]]); out = []; bits = None
    for t, n, v in ev:
        if n == 'd' and _at(c, t) == 1: out.append('stop' if v else 'start'); bits = None if v else []
        elif n == 'c' and v == 1 and bits is not None:
            bits.append(_at(d, t))
            if len(bits) == 9: _need(bits[8] == 0, 'no acknowledge'); out.append(_by(bits[:8], 1)); bits = []
    return out
def rd_dcc(b, w):
    e = _e(b, w, 'd'); l = [e[i + 1][0] - e[i][0] for i in range(1, len(e) - 1)]; bits = []; out = []
    for x, y in zip(l[::2], l[1::2]): one = x < 80; bits.append(int(one)); _need((52 <= x <= 64 and 52 <= y <= 64) if one else (x >= 90 and y >= 90), f'half bits of {x:.0f} and {y:.0f} us')
    i = 0
    while i < len(bits):
        n = 0
        while i < len(bits) and bits[i]: n += 1; i += 1
        if i == len(bits): _need(n >= 14 and b.ns / 1000 - e[-1][0] < 200, 'the track is silent after the last packet'); break
        _need(n >= 14, f'only {n} ones in front of a packet'); p = []
        while i < len(bits) and bits[i] == 0: p.append(_by(bits[i + 1:i + 9])); i += 9
        _need(i < len(bits), 'no end bit'); _need(_ft.reduce(lambda x, y: x ^ y, p) == 0, 'wrong check byte'); out.append(p)
    return out
def rd_iso7816(b, w):
    e = _e(b, w, 'd'); T = 93.0; out = []; t = 0
    while True:
        s = next((x for x, v in e[1:] if v == 0 and x > t), None)
        if s is None: return out
        v = [_at(e, s + (k + 0.5) * T) for k in range(10)]; _need(v[0] == 0, 'start bit'); err = next((x for x, y in e if y == 0 and s + 10 * T < x < s + 11 * T), None)
        r = [_by(v[1:9], 1), 'parity ok' if sum(v[1:10]) % 2 == 0 else 'parity wrong']
        if err: _near((err - s) / T, 10.5, 0.2, 'error signal (bit times)'); z = next(x for x, y in e if y == 1 and x > err); _need(1 <= (z - err) / T + 0.03 and (z - err) / T <= 2, 'length of the error signal'); r.append('error signal'); t = z
        else: t = s + 10 * T
        out.append(tuple(r))
def rd_mil1553(b, w):
    p, n = _e(b, w, 'p'), _e(b, w, 'n'); r = sorted([t for t, v in p[1:] if v] + [t for t, v in n[1:] if v]); out = []; t = r[0]
    def lv(x): a = _at(p, x), _at(n, x); _need(a in ((1, 0), (0, 1)), 'both wires alike inside a word'); return a[0]
    while True:
        s = [lv(t + x) for x in (0.4, 1.1, 1.9, 2.6)]; _need(s in ([1, 1, 0, 0], [0, 0, 1, 1]), 'no sync'); v = []
        for k in range(17): v.append(lv(t + 3.25 + k)); _need(lv(t + 3.75 + k) != v[-1], 'no change in the middle of a bit')
        _need(sum(v) % 2 == 1, 'parity'); out.append(('command or status' if s[0] else 'data', int(''.join(map(str, v[:16])), 2))); e = t + 20
        if (_at(p, e + 0.4), _at(n, e + 0.4)) != (0, 0): t = min(r, key=lambda x: abs(x - e - 1.5)) - 1.5; _near(t, e, 0.15, 'next word'); continue   # in step with the edge inside the sync
        nx = [x for x in r if x > e]
        if not nx: return out
        t = nx[0]; _need(2 <= t - e, 'answer too early')                                             # 4 us from the middle of the parity bit to the middle of the sync
        if t - e > 14: out.append('pause')
        else: _need(t - e <= 10, 'answer too late')
def rd_dual(b, w):
    cs, ck, d0, d1 = (_e(b, w, x) for x in ('cs', 'sck', 'io0', 'io1')); out = []; cont = 0
    f = [t for t, v in cs[1:] if v == 0]
    for i, s in enumerate(f):
        z = next((t for t, v in cs if v == 1 and t > s), 1e9); r = [t for t, v in ck[1:] if v == 1 and s < t < z]; x = []
        if not cont: x.append(_by([_at(d0, t - 0.02) for t in r[:8]])); r = r[8:]
        q = [y for t in r for y in (_at(d1, t - 0.02), _at(d0, t - 0.02))]; q = q[:len(q) // 8 * 8]; x += _bytes(q); m = x[(0 if cont else 1) + 3:][:1]; cont = bool(m) and m[0] >> 4 & 3 == 2; out.append(x)
    return out
def rd_ax25(b, w):
    f = [t for t, v in _e(b, w, 'd')[1:]]; T = 1e6 / 9600; bits = [0]
    for x, y in zip(f, f[1:]): n = (y - x) / T; _need(abs(n - round(n)) < 0.1, 'edge beside the bit grid'); bits += [1] * (round(n) - 1) + [0]
    return _hdlc(bits, 1)
def _biphase(f, T, tol):
    """level changes at every bit start, once more in the middle of a 0 -> runs of bits between silences"""
    runs = [[]]; i = 0; d = [y - x for x, y in zip(f, f[1:])]
    while i < len(d):
        if abs(d[i] - T) < tol: runs[-1].append(1); i += 1
        elif i + 1 < len(d) and abs(d[i] - T / 2) < tol and abs(d[i + 1] - T / 2) < tol: runs[-1].append(0); i += 2
        else:                                                          # silence: the last bit had no edge after it
            if abs(d[i] - T / 2) < tol: runs[-1].append(0); i += 1
            else: runs[-1].append(1)
            runs.append([]); i += 1
    return [r for r in runs if len(r) > 15]
def rd_localtalk(b, w):
    T = 1e6 / 230400; p = _p(b, w, 'd', 0); f = [x for r in _biphase([t for t, v in _e(b, w, 'd')[1:]], 1e6 / 230400, 0.4) for x in _hdlc(r, 1)]
    s = [t for t, l in p if abs(l / T - 1.5) < 0.1 and _at(_e(b, w, 'd'), t + 3.3 * T) == 1]; _need(len(s) == len(f), f'{len(s)} synchronisation pulses for {len(f)} frames'); return f
def rd_lon(b, w):
    out = []
    for r in _biphase([t for t, v in _e(b, w, 'd')[1:]], 12.8, 1.0):
        k = r.index(0); _need(k >= 20, f'only {k} ones in front'); r = r[k + 1:]; x = _bytes(r[:len(r) // 8 * 8]); c = 0xFFFF
        for v in x[:-2]:
            c ^= v << 8
            for _ in range(8): c = (c << 1 ^ (0x1021 if c & 0x8000 else 0)) & 0xFFFF
        _need(c ^ 0xFFFF == x[-2] << 8 | x[-1], 'wrong check sequence on the wire'); out.append(x[:-2])
    return out

def _reader(f, want, b, w):
    try: got = f(b, w)
    except Bad as e: return f'independent reader: {e}'
    except (IndexError, ValueError) as e: return f'independent reader lost the signal: {e}'
    return None if got == want else f'independent reader: got {got}, want {want}'
def _add(name, f, want): l = next(x for x in ALL if x['name'] == name); assert not l.get('check'), name; l['check'] = _ft.partial(_reader, f, want)
_add('dshot600', rd_dshot, [ds >> 8, ds & 255])
_add('arinc429', rd_arinc, [ar, ar])
_add('ir-sirc', rd_sirc, [0x15, 0x01])
_add('hdq', rd_hdq, ['break', 0x08, 0x35, 'break', 0x82, 0xC5])
_add('joybus', rd_joybus, [0x01, 0x80, 0x10, 0x7F, 0xE0])
_add('sent', rd_sent, ['sync'] + sn + ['sync', 7])
_add('hx711', rd_hx711, [0x12, 0x34, 0x56, 0x80, 0x00, 0x01])
_add('ssi', rd_ssi, [0xB3 << 5 | 0b10110, 0x01 << 5 | 0b00001])
_add('irda', _ft.partial(_pulse_uart, 1e6 / 9600, 19.53 * 0.95, 22.13, 0, 9.9), ir)                     # IrDA SIR: 3/16 of a bit, 22.13 us at most
_add('knx', _ft.partial(_pulse_uart, 1e6 / 9600, 34, 36, 1, 12.9), [0xBC, 0x11, 0x01, 0x08])
_add('hdlc', rd_hdlc, [hd, [0xFC, 0xF8]])
_add('j1850', rd_j1850, vp + ['crc ok'])
_add('tm1637', rd_tm1637, ['start', 0x40, 'stop', 'start', 0xC0, 0x3F, 0x06, 'stop'])
_add('dcc', rd_dcc, [[0x03, 0x3F, 0x3C], [0xFF, 0x00, 0xFF]])
_add('iso7816-error', rd_iso7816, [(0x3B, 'parity wrong', 'error signal')] * 2)
_add('mil1553', rd_mil1553, [('command or status', cm), ('command or status', st), ('data', 0x1234), ('data', 0xFFFF), ('command or status', cr), ('data', 0xA5C3), ('command or status', st)])
_add('spiflash-dual-continuous', rd_dual, [[0xBB, 0x01, 0x23, 0x45, 0xAF, 0x12], [0x7E, 0x00, 0x81, 0x50, 0x34], [0xBB]])
_add('ax25', rd_ax25, [[134, 162, 64, 64, 64, 64, 96, 156, 96, 134, 130, 152, 152, 111, 3, 240, 72, 105, 255, 255, 126], [1, 127, 252]])
_add('localtalk', rd_localtalk, [[66, 23, 132], [23, 66, 133], [66, 23, 1, 0, 9, 4, 254, 4, 126, 255, 0, 31]])
_add('lonworks', rd_lon, [[1, 49, 1, 133, 2, 76, 128, 18, 0, 255], [129, 56, 1]])

# ---- infrared, 433 MHz radio and other pulse languages
def _ir(hm, hs, mark, zero, one, lsb, b, w, head2=1):
    """bursts are low; the pause after a burst is the bit -> one list of bits per frame"""
    e = _e(b, w, 'd'); s = [(e[i][1], (e[i + 1][0] if i + 1 < len(e) else 1e9) - e[i][0]) for i in range(1, len(e))]; fr = []; i = 0
    while i + 1 < len(s):
        _need(s[i][0] == 0, 'level'); bits = []
        if hm and s[i][1] > mark * 1.5: _near(s[i][1], hm, hm * 0.03, 'leading burst'); _near(s[i + 1][1], hs, hs * 0.03, 'pause after it'); i += 2
        elif hm and hs > one * 1.5 and abs(s[i + 1][1] - hs) < hs * 0.03: i += 2                      # LEGO: a normal burst, then a long pause
        else: _need(not hm or head2 == 0 and fr, 'no leading burst')
        while True:
            _near(s[i][1], mark, mark * 0.05, 'burst'); p = s[i + 1][1] if i + 1 < len(s) else 1e9; i += 2
            if p > one * 1.5: break                                                                     # that was the last burst
            bits.append(int(p > (zero + one) / 2)); _near(p, (zero, one)[bits[-1]], zero * 0.05, 'pause')
        fr.append(bits)
    return fr
def rd_ir(a, b, w, head2=1): return [_bytes(x, a[5]) for x in _ir(*a, b, w, head2)]
def rd_sharp(b, w):
    out = []; f = _ir(0, 0, 260, 780, 1820, 1, b, w); _need(all(len(x) == 15 for x in f) and len(f) % 2 == 0, 'length')
    for x, y in zip(f[::2], f[1::2]): _need(x[:5] == y[:5] and all(p != q for p, q in zip(x[5:], y[5:])), 'second frame is not the inverse'); out += [_by(x[:5] + [0] * 3, 1), _by(x[5:13], 1), x[13] | x[14] << 1]
    return out
def _hl(b, w, n='d'): e = _e(b, w, n); return [(e[i + 1][0] - e[i][0], (e[i + 2][0] if i + 2 < len(e) else 1e9) - e[i + 1][0]) for i in range(1, len(e) - 1) if e[i][1] == 1]     # (high, low) pairs
def rd_ev1527(b, w):
    p = _hl(b, w); out = []; i = 0
    while i < len(p):
        u = p[i][0]; _near(p[i][1] / u, 31, 0.5, 'sync pause (units)'); bits = []
        for h, l in p[i + 1:i + 25]: bits.append(int(h > 2 * u)); _near(h / u, (1, 3)[bits[-1]], 0.1, 'high (units)'); _need(abs(l / u - (3, 1)[bits[-1]]) < 0.1 or l > 20 * u, 'low')
        out.append(_bytes(bits)); i += 25
    return out
def rd_nexa(b, w):
    p = _hl(b, w); _need(all(abs(h - 250) < 10 for h, l in p), 'pulse'); _near(p[0][1], 2500, 25, 'sync pause'); g = [int(l > 700) for h, l in p[1:65]]
    for h, l in p[1:65]: _need(abs(l - 250) < 15 or abs(l - 1250) < 25, 'pause')
    _need(len(p) >= 66 and p[65][1] >= 9900, 'end pause'); _need(all(x != y for x, y in zip(g[::2], g[1::2])), 'two equal pauses'); return _bytes(g[::2])
def rd_somfy(b, w):
    e = _e(b, w, 'd'); t = [x for x, v in e]; d = [y - x for x, y in zip(t[1:], t[2:])]
    for x in d[:4]: _near(x, 2416, 25, 'hardware sync')
    _near(d[4], 4550, 45, 'software sync'); s = t[6] + 604; bits = []
    for k in range(56): x, y = _at(e, s + 1208 * k + 302), _at(e, s + 1208 * k + 906); _need(x != y, 'no edge in the middle of a bit'); bits.append(y)
    f = _bytes(bits); q = [f[0]] + [x ^ y for x, y in zip(f, f[1:])]; _need(_ft.reduce(lambda x, y: x ^ y ^ y >> 4 ^ 0, [v & 15 for v in q] + [v >> 4 for v in q]) & 15 == 0, 'check of the plain frame'); return f
def rd_ppm(b, w):
    p = _p(b, w, 'd', 0); f = [t for t, l in p]; out = [[]]
    for t, l in p: _near(l, 300, 5, 'pulse')
    for x, y in zip(f, f[1:]):
        if y - x > 2100: out.append([])
        else: out[-1].append(round((y - x - 996) / 4))
    return out
def rd_hcsr04(b, w):
    for t, l in _p(b, w, 'trig', 1): _need(l >= 9.9, 'trigger too short')
    return [round(l / 58) if l < 44 * 58 * 1.02 and abs(l - 2000) > 5 else 'no echo' for t, l in _p(b, w, 'echo', 1)]
def rd_zacwire(b, w):
    f = _p(b, w, 'd', 0); out = []; _need(len(f) % 10 == 0, f'{len(f)} bits')
    for i in range(0, len(f), 10):
        s = f[i][1]; T = 2 * s; bits = []
        for t, l in f[i + 1:i + 10]: bits.append(int(l < s)); _near(l / T, (0.75, 0.25)[bits[-1]], 0.02, 'low part of the window')
        _need(sum(bits) % 2 == 0, 'parity'); out.append(_by(bits[:8]))
    return out
def rd_irigb(ms, b, w):
    p = _p(b, w, 'd', 1); v = []; out = []
    for i, (t, l) in enumerate(p):
        k = min((2, 5, 8), key=lambda q: abs(q * ms - l)); _near(l / ms, k, 0.1, 'pulse (ms)'); v.append('01M'[(2, 5, 8).index(k)])
        if i: _near((t - p[i - 1][0]) / ms, 10, 0.1, 'pulse distance (ms)')
    s = ''.join(v)
    def num(f, *w8): return sum(q * int(f[i]) for i, q in w8)
    i = s.find('MM')
    while 0 <= i and i + 101 <= len(s):
        f = s[i + 1:i + 101]; _need(all(f[k] == 'M' for k in (0, 9, 19, 29, 39, 49, 59, 69, 79, 89, 99)), 'position marks')
        out.append((num(f, (1, 1), (2, 2), (3, 4), (4, 8), (6, 10), (7, 20), (8, 40)), num(f, (10, 1), (11, 2), (12, 4), (13, 8), (15, 10), (16, 20), (17, 40)), num(f, (20, 1), (21, 2), (22, 4), (23, 8), (25, 10), (26, 20)),
                    num(f, (30, 1), (31, 2), (32, 4), (33, 8), (35, 10), (36, 20), (37, 40), (38, 80), (40, 100), (41, 200)), num(f, *[(80 + k, 1 << k) for k in range(9)], *[(90 + k, 512 << k) for k in range(8)]))); i = s.find('MM', i + 99)
    return out
def rd_pocsag(baud, b, w):
    e = _e(b, w, 'd'); T = 1e6 / baud; t0 = e[1][0]; n = int((e[-1][0] - t0) / T) + 1; bits = []; t = t0; k = 1
    ed = [x for x, v in e[1:]]
    for a, z in zip(e[1:], e[2:]): m = (z[0] - a[0]) / T; _need(abs(m - round(m)) < 0.1, 'edge beside the bit grid'); bits += [a[1]] * round(m)
    s = ''.join(map(str, bits)); i = s.find(f'{0x7CD215D8:032b}'); _need(i >= 16 and set(s[:i:2]) == {'1'} and set(s[1:i:2]) == {'0'}, 'preamble'); out = []; s += '0' * 40
    while s[i:i + 32] == f'{0x7CD215D8:032b}':
        for j in range(16):
            x = int(s[i + 32 + 32 * j:i + 64 + 32 * j], 2); r = x >> 1; _need(bin(x).count('1') % 2 == 0, 'parity')
            for q in range(30, 9, -1): r ^= (0b11101101001 << q - 10) if r >> q & 1 else 0
            _need(r == 0, 'BCH check'); out.append(x)
        i += 17 * 32
    return out
def rd_magstripe(T, b, w):
    out = []
    for r in _biphase([t for t, v in _e(b, w, 'd')[1:]], T, T * 0.1):
        r = [1 - x for x in r]; i = r.index(1); _need(i >= 10, 'zeros in front'); d = []                  # here the bit with an edge in the middle is a 1
        while 15 not in d[:-1]:
            c = r[i:i + 5]; _need(len(c) == 5 and sum(c) % 2 == 1, 'odd parity'); d.append(int(''.join(map(str, c[3::-1])), 2)); i += 5
        _need(_ft.reduce(lambda x, y: x ^ y, d) == 0, 'check digit'); _need(1 not in r[i:], 'zeros at the end'); out.append(d)
    return out
def rd_iso15693(b, w):
    S = 128 / 13.56; p = _p(b, w, 'd', 0); out = []; i = 0
    for t, l in p: _near(l, S, 0.3, 'pause')
    while i < len(p):
        t = p[i][0]; _near((p[i + 1][0] - t) / S, 5, 0.1, 'start of the frame (slots)'); pairs = []; n = 0; sy = p[i + 1][0] + 3 * S                    # the start of the next symbol, counted from the last pause
        while True:
            x = (p[i + 2 + n][0] - sy) / S; _need(abs(x - round(x)) < 0.1, 'pause beside its slot'); x = round(x); sy = p[i + 2 + n][0] + (8 - x) * S; n += 1
            if x == 2: break
            _need(x in (1, 3, 5, 7), f'pause in slot {x}'); pairs.append((x - 1) // 2)
        by = [sum(pairs[j + q] << 2 * q for q in range(4)) for j in range(0, len(pairs), 4)]; out.append((by[:-2], _crc_x25(by[:-2]) == by[-2] | by[-1] << 8)); i += 2 + n
    return out
def rd_adb(b, w):
    e = _e(b, w, 'd'); s = [(e[i][1], (e[i + 1][0] if i + 1 < len(e) else 1e9) - e[i][0]) for i in range(1, len(e))]; out = []; i = 0
    def bit(): nonlocal i; l, h = s[i][1], s[i + 1][1]; _need(abs(l - 35) < 4 or abs(l - 65) < 7, f'low for {l:.0f} us'); i += 2; return int(l < 50), h
    while i + 1 < len(s):
        _near(s[i][1], 800, 24, 'attention'); _near(s[i + 1][1], 70, 5, 'sync'); i += 2; c = _by([bit()[0] for _ in range(8)]); v, h = bit(); _need(v == 0, 'stop bit'); d = None
        if h < 1000:
            _need(140 <= h <= 260, f'{h:.0f} us before the data'); _need(bit()[0] == 1, 'start bit'); x = []
            while True:
                v, h = bit(); x.append(v)
                if h > 300: break
            _need(x.pop() == 0, 'stop bit of the data'); d = _bytes(x)
        out.append((c, d))
    return out
def rd_bdshot(b, w):
    e = _e(b, w, 'd'); p = _p(b, w, 'd', 0); out = []; i = 0
    while i < len(p):
        bits = []
        for k in range(16): t, l = p[i + k]; bits.append(int(l > 0.9)); _near(l, (0.625, 1.25)[bits[-1]], 0.06, 'low'); _need(k == 0 or abs(t - p[i + k - 1][0] - 1.667) < 0.05, 'bit time')
        v = int(''.join(map(str, bits)), 2); c = v >> 4; _need(v & 15 == ~(c ^ c >> 4 ^ c >> 8) & 15, 'check'); i += 16; out.append(c)
        if i < len(p) and p[i][0] - p[i - 1][0] < 60:
            _need(25 <= p[i][0] - p[i - 1][0] - 1.667 <= 35, 'the answer must come after 30 us'); s = p[i][0]; T = 4 / 3; x = int(''.join(str(_at(e, s + (k + 0.5) * T)) for k in range(21)), 2); out.append((x ^ x >> 1) & 0xFFFFF)
            while i < len(p) and p[i][0] < s + 21 * T: i += 1
    return out
_add('ir-samsung', _ft.partial(rd_ir, (4500, 4500, 560, 560, 1690, 1)), [[7, 7, 2, 0xFD]])
_add('ir-jvc', _ft.partial(rd_ir, (8400, 4200, 526, 526, 1574, 1), head2=0), [[0x59, 0x35]] * 2)
_add('ir-kaseikyo', _ft.partial(rd_ir, (3456, 1728, 432, 432, 1296, 1)), [[2, 32, 128, 0, 61, 189], [2, 32, 128, 0, 61, 185]])
_add('ir-rca', _ft.partial(rd_ir, (4000, 4000, 500, 1000, 2000, 0)), [[0xF9, 0xA0, 0x65]])
_add('ir-lego', _ft.partial(rd_ir, (158, 1026, 158, 263, 553, 0)), [[148, 185], [21, 125]])
_add('ir-sharp', rd_sharp, [3, 0x11, 1])
_add('ev1527', rd_ev1527, [[165, 60, 20]] * 2)
_add('nexa', rd_nexa, [177, 106, 120, 214])
_add('somfy', rd_somfy, [167, 136, 154, 174, 159, 225, 187])
_add('ppm', rd_ppm, [[11, 126, 241, 61, 201, 34, 91, 172], [12, 125, 240, 62, 202, 35, 92, 171]])
_add('hcsr04', rd_hcsr04, [10, 44, 'no echo'])
_add('zacwire', rd_zacwire, [3, 91, 2, 156])
_po = [v for t, v in next(x for x in ALL if x['name'] == 'pocsag')['want'] if t == 'data']
_add('pocsag', _ft.partial(rd_pocsag, 38400), [int.from_bytes(_po[i:i + 4], 'big') for i in range(0, len(_po), 4)])
_add('magstripe', _ft.partial(rd_magstripe, 100), [[11, 4, 9, 1, 7, 13, 2, 8, 1, 2, 15, 11]] * 2)
_iv = [v for t, v in next(x for x in ALL if x['name'] == 'iso15693')['want'] if t == 'data']
_add('iso15693', rd_iso15693, [(_iv[:len(_iv) // 2 - 2], True), (_iv[len(_iv) // 2:-2], False)])
_add('adb', rd_adb, [(0x2C, [0x91, 0x7A]), (0x3C, None), (0x2B, [2, 3, 0xFD]), (0x3C, [0x4A, 0xB5, 0x00])])
_add('dshot-bidir', rd_bdshot, [0x82C, 0xBD6B7, 0x05F, 0x7BDEF, 0xFFE])
_add('irig-b', _ft.partial(rd_irigb, 10), [(s, 58, 23, 359, 23 * 3600 + 58 * 60 + s) for s in (47, 48)])
def rd_spdif(fs, b, w):
    """IEC 60958: runs of 1, 2 or 3 half bits. A run of 3 starts a preamble; then 28 biphase bits: 24 data (lowest first), V, U, C, even parity"""
    t = [x for x, v in _e(b, w, 'd')[1:]]; T = 1e6 / fs / 128; r = [(y - x) / T for x, y in zip(t, t[1:])]; out = []; i = 0; pre = {(3, 1, 1, 3): 'block', (3, 3, 1, 1): 'left', (3, 2, 1, 2): 'right'}
    for x in r[:-1]: _need(abs(x - round(x)) < 0.25, 'edge beside the grid')
    r = [round(x) for x in r]
    while i + 4 <= len(r):
        _need(tuple(r[i:i + 4]) in pre, f'preamble {r[i:i + 4]}'); n = pre[tuple(r[i:i + 4])]; i += 4; v = []
        while len(v) < 28 and i < len(r):
            if r[i] == 2: v.append(0); i += 1
            else: _need(r[i] == 1 and (i + 1 == len(r) or r[i + 1] == 1), 'no clean biphase bit'); v.append(1); i += 2
        if len(v) == 27: v.append(sum(v) % 2)                                                          # the very last bit has no edge after it
        _need(len(v) == 28 and sum(v) % 2 == 0, f'{len(v)} bits, or parity'); out.append((n, _bytes(v[:24], 1), v[24] << 3 | v[25] << 2 | v[26] << 1 | v[27]))
    return out
_sw = next(x for x in ALL if x['name'] == 'spdif-48k')['want']
_add('spdif-48k', _ft.partial(rd_spdif, 48000), [(_sw[i + 3][0], [v for t, v in _sw[i:i + 3]], _sw[i + 3][1]) for i in range(0, len(_sw), 4)])
def rd_ps2(b, w):
    """11 clocks, lowest bit first, odd parity. The computer's bits count at the rising edge of the clock, the keyboard's at the falling edge"""
    d = _e(b, w, 'dat'); p = _p(b, w, 'clk', 0); out = []; i = 0
    while i < len(p):
        host = p[i][1] > 80
        if host: _need(p[i][1] >= 100, 'the clock must be held low for 100 us'); _need(_at(d, p[i][0] + p[i][1] + 2) == 0, 'no request to send'); i += 1
        c = p[i:i + 11]; i += 11; _need(len(c) == 11, f'{len(c)} clocks')
        for t, l in c: _need(28 <= l <= 52, f'clock low for {l:.0f} us')
        x = [_at(d, t + l - 1 if host else t) for t, l in c]
        if host: _need(x[9] == 1 and x[10] == 0, 'stop bit or acknowledge'); x = x[:9]
        else: _need(x[0] == 0 and x[10] == 1, 'start or stop bit'); x = x[1:10]
        _need(sum(x) % 2 == 1, 'odd parity'); out.append(('to keyboard' if host else 'key', _by(x[:8], 1)))
    return out
_add('ps2-command', rd_ps2, [('to keyboard', 0xED), ('to keyboard', 0xF4), ('key', 0xFA)])
_add('ps2', rd_ps2, [('key', 0x1C), ('key', 0xF0), ('key', 0x1C)])
def rd_iso7816(b, w):
    """bits of 372 clocks of 4 MHz, start, 8 data, even parity, then at least two bits high. 0.075: ten bits with a clock error of 0.5 % and two slow rises of 1 us (0.0715)"""
    e = _e(b, w, 'd'); T = 93.0; out = []; t = e[1][0]
    while True:
        x = [_at(e, t + (k + 0.5) * T) for k in range(12)]; _need(x[0] == 0 and x[10:] == [1, 1], 'start bit or guard time'); _need(sum(x[1:10]) % 2 == 0, 'parity'); out.append(_by(x[1:9], 1))
        for s, v in e:
            if t - 1 < s < t + 11.9 * T: _need(abs((s - t) / T - round((s - t) / T)) < 0.075, f'an edge {(s - t) / T:.2f} bits after the start')
        n = [s for s, v in e if v == 0 and s > t + 11.5 * T]
        if not n: return out
        t = n[0]
_add('iso7816', rd_iso7816, [0x3B, 0x65, 0x00, 0xFF])
def rd_usbfs(b, w):
    """12 Mbit/s: every edge sets the bit clock right, as in a real receiver. Sync, NRZI, stuffing, both wires low for 2 bits at the end, CRC16"""
    T = 1000 / 12000; ev = sorted([(t, 'p', v) for t, v in _e(b, w, 'dp')[1:]] + [(t, 'm', v) for t, v in _e(b, w, 'dm')[1:]]); lv = {'p': 1, 'm': 0}; seg = []; out = []
    for i, (t, k, v) in enumerate(ev):
        lv[k] = v; l = (ev[i + 1][0] if i + 1 < len(ev) else 1e9) - t
        if l > 0.03: seg.append(('S' if not lv['p'] and not lv['m'] else '1' if lv['p'] and lv['m'] else 'J' if lv['p'] else 'K', l / T))        # shorter: the two wires do not switch at exactly the same time
        elif seg: seg[-1] = (seg[-1][0], seg[-1][1] + l / T)
    s = ''
    for i, (c, l) in enumerate(seg):
        n = round(l) if l < 20 else 20; idle = c == 'J' and (i == 0 or seg[i - 1][0] == 'S')
        if c != '1': _need(idle or n >= 1 and abs(l - n) < 0.45, f'{l:.2f} bits long'); s += c * n
    for p in s.split('SS'):
        p = p.lstrip('J')
        if not p: continue
        _need(p[:8] == 'KJKJKJKK' and set(p) <= {'J', 'K'}, 'sync'); x = [int(a == c) for a, c in zip(p[7:], p[8:])]; y = []; n = 1
        for q in x:
            if n == 6: _need(q == 0, 'no stuff bit after six ones'); n = 0; continue
            y.append(q); n = n + 1 if q else 0
        d = _bytes(y, 1); _need((d[0] ^ d[0] >> 4) & 15 == 15, 'packet identifier')
        if d[0] & 3 == 3:
            c = 0xFFFF
            for v in d[1:]:
                c ^= v
                for _ in range(8): c = c >> 1 ^ (0xA001 if c & 1 else 0)
            _need(c == 0xB001, 'CRC16'); d = d[:-2]
        out.append(d)
    return out
_add('usb-fs-stuff', rd_usbfs, [[0xE1, 0x85, 0x60], [0xC3, 1, 0x7B], [0xD2], [0x69, 0x85, 0x60], [0x4B, 3, 0xFA], [0xD2]])
