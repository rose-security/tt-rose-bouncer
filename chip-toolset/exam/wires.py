"""What a reader sees: only the levels of the wires and the time. Small tools for the readers, and the way to sigrok (somebody else's decoders).
Times are microseconds.   SPDX-License-Identifier: Apache-2.0"""
import bisect, os, subprocess, tempfile


class Bad(Exception):
    """the wires do not follow the language"""


def need(c, m):
    if not c: raise Bad(m)
def near(x, nom, tol, what): need(abs(x - nom) <= tol, f'{what}: {x:.3f} us instead of {nom:.3f}')
def msb(bits): return int(''.join(map(str, bits)) or '0', 2)
def lsb(bits): return msb(bits[::-1])
def chunks(l, n): need(len(l) % n == 0, f'{len(l)} bits are no whole groups of {n}'); return [l[i:i + n] for i in range(0, len(l), n)]
def bytes_msb(bits): return [msb(x) for x in chunks(bits, 8)]
def bytes_lsb(bits): return [lsb(x) for x in chunks(bits, 8)]
def to_msb(v, n): return [v >> i & 1 for i in range(n - 1, -1, -1)]
def to_lsb(v, n): return [v >> i & 1 for i in range(n)]
def crc(bits, width, poly, start=0, end=0):
    """bit by bit, highest power first -> the remainder as a number"""
    c = start
    for b in bits:
        t = c >> width - 1 & 1 ^ b; c = c << 1 & (1 << width) - 1
        if t: c ^= poly
    return c ^ end


class Wires:
    def __init__(s, trace, names, t_end):
        s.names = list(names); s.end = t_end; s.tr = trace; s.start = trace[0][0]; s.ed = {}; s._t = {}
        for k, n in enumerate(names):
            e = []
            for t, v in trace:
                b = v >> k & 1
                if not e or e[-1][1] != b: e.append((t, b))
            s.ed[n] = e; s._t[n] = [t for t, _ in e]

    def cut(s, t0, t1):
        """only the time from t0 to t1"""
        i = max(bisect.bisect_right([t for t, _ in s.tr], t0) - 1, 0); return Wires([(t0, s.tr[i][1])] + [x for x in s.tr if t0 < x[0] < t1], s.names, min(t1, s.end))
    def edges(s, n): return s.ed[n]                                    # [(time, new level)], the first entry is the level at the start
    def at(s, n, t):
        e = s.ed[n]; return e[max(bisect.bisect_right(s._t[n], t) - 1, 0)][1]
    def turns(s, n, level=None, t0=-1, t1=1e18): return [t for t, v in s.ed[n][1:] if (level is None or v == level) and t0 < t < t1]
    def pulses(s, n, level):
        """[(start, length)] of all pulses with this level that begin and end"""
        e = s.ed[n]; return [(e[i][0], e[i + 1][0] - e[i][0]) for i in range(1, len(e) - 1) if e[i][1] == level]
    def levels(s, n):
        """[(level, start, length)], from the first edge on; the last one is still going on"""
        e = s.ed[n]; return [(v, t, (e[i + 1][0] if i + 1 < len(e) else 1e18) - t) for i, (t, v) in enumerate(e) if i]

    # ---- a serial line with start and stop bits
    def chars(s, n, bit, data=8, parity='none', stop=1, inv=0, tol=0.02, glitch=0.0):
        """-> [(start, end, value)]. Every edge must lie on the grid of the bits: tol is the error of the speed that is allowed (0.02 = 2 %)."""
        out = []; e = s.ed[n]; ts = s._t[n]; end = -1e9; size = 1 + data + (parity != 'none') + stop
        i = 1
        while i < len(e):
            t, v = e[i]
            if (v ^ inv) or t < end - bit * 0.3: i += 1; continue
            b = [s.at(n, t + (k + 0.5) * bit) ^ inv for k in range(size)]; need(b[0] == 0, f'the start bit at {t:.1f} us is too short')
            need(all(b[1 + data + (parity != 'none'):]), f'no stop bit after the character at {t:.1f} us')
            val = lsb(b[1:1 + data]); last = t + (size - stop) * bit
            if parity != 'none': need((sum(b[1:2 + data]) + (parity == 'odd')) % 2 == 0, f'wrong parity in the character at {t:.1f} us')
            j = i + 1
            while j < len(e) and e[j][0] < last + 0.5 * bit:
                x = (e[j][0] - t) / bit; k = round(x); need(abs(x - k) <= tol * k + 0.05 + glitch / bit, f'an edge {x:.2f} bits after the start of the character at {t:.1f} us: wrong speed'); j += 1
            out.append((t, t + size * bit, val)); end = t + size * bit; i = j
            if i < len(e): need(e[i][0] >= end - bit * (0.03 + tol * size) or e[i][1] ^ inv, f'the stop bit after {t:.1f} us is too short')
        return out

    def steady(s, n, period, tol=0.03, first=1, group=8, what='the clock'):
        """the clock n makes groups of pulses. Inside a group its period must be the wanted one."""
        r = s.turns(n, first); d = sorted(y - x for x, y in zip(r, r[1:])); need(d, f'{what} does not move')
        keep = d[:max(1, len(d) * (group - 1) // group)]; mid = keep[len(keep) // 2]
        near(mid, period, period * tol + 0.001, f'{what}: usual period'); near(keep[0], period, period * tol * 2 + 0.02, f'{what}: shortest period'); near(keep[len(keep) * 8 // 10], period, period * tol * 2 + 0.02, f'{what}: long period')

    # ---- sigrok
    def sigrok(s, decoder, ann=None, step_ns=None, wires=None):
        """what sigrok-cli reads. decoder: like 'uart:rx={d}:baudrate=9600' with names of wires in braces -> lines of text without the name of the decoder"""
        names = wires or s.names; d = s.end - s.start; u = step_ns or (1 if d < 2000 else 10 if d < 20000 else 100); f, path = tempfile.mkstemp('.vcd'); last = {}; idx = [s.names.index(n) for n in names]
        with os.fdopen(f, 'w') as o:
            o.write(f'$timescale {u} ns $end\n$scope module bus $end\n' + ''.join(f'$var wire 1 {chr(33 + i)} {n} $end\n' for i, n in enumerate(names)) + '$upscope $end\n$enddefinitions $end\n')
            for t, v in s.tr:
                c = [(i, v >> k & 1) for i, k in enumerate(idx) if last.get(i) != v >> k & 1]
                if c: o.write(f'#{round((t - s.start) * 1000 / u)}\n' + ''.join(f'{x}{chr(33 + i)}\n' for i, x in c)); last.update(c)
            o.write(f'#{round((s.end - s.start) * 1000 / u) + 1}\n')
        try: r = subprocess.run(['sigrok-cli', '-i', path, '-I', 'vcd', '-P', decoder.format(**{n: n for n in names})] + (['-A', ann] if ann else []), capture_output=True, text=True, timeout=120)
        finally: os.unlink(path)
        if r.returncode or 'rror' in r.stderr: raise Bad('sigrok: ' + r.stderr[:300])
        return [l.split(': ', 1)[1] if ': ' in l else l for l in r.stdout.splitlines()]
