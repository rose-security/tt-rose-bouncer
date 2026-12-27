"""Boards for the protocol tests: complete chips (RTL), wired together, driven only through their pins.
SPDX-License-Identifier: Apache-2.0"""
import ctypes as C, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools'))
from basm import assemble  # noqa: E402

_l = C.CDLL(os.environ.get('BSIM', os.path.join(HERE, 'libbsim.dylib')))
U, P, I = C.c_uint64, C.c_void_p, C.c_int
for n, r, a in [('bs_new', P, [I]), ('bs_seed', None, [I]), ('bs_free', None, [P]), ('bs_chip', I, [P, U, U]), ('bs_reset', None, [P, I, I]), ('bs_conn', None, [P, I, I, I]),
                ('bs_pull', None, [P, U]), ('bs_ext', None, [P, U, U]), ('bs_spike', None, [P, U, U]), ('bs_xcvr', None, [P, I, I, I, U]), ('bs_rise', None, [P, I, U]), ('bs_nets', U, [P]), ('bs_time', U, [P]), ('bs_fights', U, [P]), ('bs_cycles', U, [P]),
                ('bs_run', I, [P, U, U]), ('bs_spi', None, [P, I, I, I, I, U, C.c_char_p, C.c_char_p, I]), ('bs_tlen', C.c_size_t, [P]),
                ('bs_auto', I, [P, I, I, I, I, U, I]), ('bs_auto_on', None, [P, I]), ('bs_auto_idle', I, [P, I]), ('bs_auto_send', None, [P, I, C.c_uint32]), ('bs_auto_left', I, [P, I]), ('bs_auto_drop', None, [P, I]), ('bs_auto_recv', I, [P, I, P, I]),
                ('bs_spin', None, [P, I, P, U, C.c_char_p, C.c_char_p, P, I]),
                ('bs_tget', None, [P, P]), ('bs_tclear', None, [P]), ('bs_cov', None, [P, I, P])]:
    f = getattr(_l, n); f.restype = r; f.argtypes = a

A, B, MON, MID = 0, 1, 2, 3
def seed(n): _l.bs_seed(n)                                      # power-up values of all registers and memories
SIG = {**{f'ui{i}': i for i in range(8)}, **{f'uo{i}': 8 + i for i in range(8)}, **{f'uio{i}': 16 + i for i in range(8)}}


class Chip:
    def __init__(s, board, mhz, phase):
        s.b = board; s.period = 1e6 / mhz; s.id = _l.bs_chip(board.h, round(s.period / 2), phase); s.progs = {}; s.used = {}
        n = f'h{s.id}'
        s.host = [board.net(f'{n}_{x}') for x in ('cs', 'sck', 'mosi', 'miso')]
        for sig, net in zip(('ui0', 'ui1', 'ui2', 'uo0'), s.host): _l.bs_conn(board.h, s.id, SIG[sig], net)
        board.ext(f'{n}_cs', 1); board.ext(f'{n}_sck', 0); board.ext(f'{n}_mosi', 0)
        board.run(us=0.2); _l.bs_reset(board.h, s.id, 1); board.run(us=0.3)

    def wire(s, sig, net):
        _l.bs_conn(s.b.h, s.id, SIG[sig], s.b.net(net)); s.used[net] = sig
        _l.bs_ext(s.b.h, s.b.xd, s.b.xv)

    # ---- host port
    def spi(s, data):
        s.b._sync(); rx = C.create_string_buffer(len(data))
        _l.bs_spi(s.b.h, *s.host, round(s.period * 5), bytes(data), rx, len(data)); return rx.raw[:len(data)]

    def write(s, space, addr, *words):
        s.spi((0x8000 | space << 12 | addr).to_bytes(2, 'big') + b''.join((w & 0xFFFFFFFF).to_bytes(4, 'big') for w in words))

    def read(s, space, addr, n=1):
        r = s.spi((space << 12 | addr).to_bytes(2, 'big') + bytes(1 + 4 * n))[3:]
        v = [int.from_bytes(r[4 * i:4 * i + 4], 'big') for i in range(n)]; return v[0] if n == 1 else v

    def coverage(s):
        """(addresses that jumped, addresses that went on) in the program of core 0"""
        o = (C.c_uint32 * 16)(); _l.bs_cov(s.b.h, s.id, o); return tuple({32 * i + k for i in range(8) for k in range(32) if o[j + i] >> k & 1} for j in (0, 8))

    # ---- cores
    def load(s, core, prog, role, x, y=None, tags=0xFFFF, rules=(), start=True, chain=False):
        """x, y: {logical pin name: net name}. Rules: (allow|deny, tag, value[, mask]). chain: reports go to the next core's send queue."""
        s.stop(core)
        for i in range(0, len(prog.words), 64): s.write(0, core << 8 | i, *prog.words[i:i + 64])
        s.progs[core] = prog
        s.write(1, core << 8 | 0, prog.idle << 4 | chain << 2 | role, s._map(prog, x), s._map(prog, y or {}), tags)
        s.write(1, core << 8 | 7, 0); s.rules(core, rules)
        if start: s.start(core)

    def _map(s, prog, m):
        v = 0
        for name, net in m.items():
            sig = s.used[net]; k = SIG[sig]
            idx = k - 16 if k >= 16 else 8 + (k & 7)
            v |= (16 | idx) << 5 * prog.pin(name)
        return v

    def rules(s, core, rules):
        w = []
        for r in rules:
            kind, tag, val, mask = (*r, 0xFF)[:4]
            w.append(1 << 21 | (kind == 'deny') << 20 | s.progs[core].tags.get(tag, tag) << 16 | mask << 8 | val)
        s.write(1, core << 8 | 8, *(w + [0] * 4)[:4])

    running = 0
    def start(s, *cores):
        for c in cores: s.running |= 1 << c
        s.write(2, 0, s.running)

    def stop(s, *cores):
        for c in cores: s.running &= ~(1 << c)
        s.write(2, 0, s.running)

    def send(s, core, *items):
        """items: byte, or (sel, byte)"""
        for x in items:
            sel, d = x if isinstance(x, tuple) else (0, x)
            for _ in range(2000):
                if (s.status(core)['tx']) < 8: break
                s.b.run(us=1)
            s.write(1, core << 8 | 4, sel << 8 | d)

    def recv(s, core, n=99):
        out = []
        while len(out) < n:
            v = s.read(1, core << 8 | 5)
            out += [x for x in (v >> 16, v & 0xFFFF) if x >> 15]
            if not v >> 15 & 1: break
        names = {v: k for k, v in s.progs[core].tags.items()}
        return [(names.get(v >> 8 & 15, v >> 8 & 15), v & 255, 'x' * (v >> 13 & 1) + 'b' * (v >> 12 & 1)) for v in out]

    def status(s, core):
        v = s.read(1, core << 8 | 6)
        return dict(tx=v >> 24 & 15, rx=v >> 16 & 31, run=v >> 15 & 1, halted=v >> 14 & 1, ovf=v >> 13 & 1, alert=v >> 12 & 1, tmo=v >> 11 & 1, eop=v >> 10 & 1,
                    lerr=v >> 9 & 1, lost=v >> 8 & 1, blocked=v >> 7 & 1, role=v >> 5 & 3, late=v >> 4 & 1)

    # ---- gate
    def gate(s, mode, allow=(), checked=(), region=0xFFFF, fine=0):
        s.write(2, 3, 0)
        bits = 0
        for c in allow: bits |= 1 << c
        for i in range(7, -1, -1): s.write(2, 4, bits >> 32 * i & 0xFFFFFFFF)
        ch = list(checked) + [0] * 4
        s.write(2, 5, ch[0] | ch[1] << 8 | ch[2] << 16 | ch[3] << 24); s.write(2, 6, fine << 20 | ((1 << len(checked)) - 1) << 16 | region)
        s.write(2, 3, mode)

    def gatelog(s):
        out = []
        while True:
            v = s.read(2, 7)
            if not v >> 16 & 1: return out
            s.loglost = v >> 17 & 1
            out.append((('pass', 'BLOCK', 'BLOCK-ADDR', 'TIME')[v >> 8 & 3], v & 255))


class Board:
    def __init__(s):
        s.h = _l.bs_new(64); s.names = []; s.xd = s.xv = 0; s.low = 0; s.devs = []
        s.chips = []

    def net(s, name):
        if name not in s.names: s.names.append(name); assert len(s.names) <= 64
        return s.names.index(name)

    def chip(s, mhz=60.0, phase=0):
        c = Chip(s, mhz, phase); s.chips.append(c); return c

    def pulldown(s, *nets):
        for n in nets: s.low |= 1 << s.net(n)
        _l.bs_pull(s.h, ~s.low & (1 << 64) - 1); _l.bs_ext(s.h, s.xd, s.xv)

    def rise(s, ns, *nets):
        """a released wire needs this long to get high (pull-up resistor and wire capacitance)"""
        for n in nets: _l.bs_rise(s.h, s.net(n), round(ns * 1000))

    def ext(s, net, v):
        """drive a net from outside: 0, 1 or None (let go)"""
        m = 1 << s.net(net)
        s.xd = s.xd & ~m if v is None else s.xd | m
        s.xv = s.xv | m if v else s.xv & ~m
        s._sync()

    def xcvr(s, tx, bus, rx, ns):
        """a transceiver: tx = 0 pulls the bus down, rx shows the bus. ns: delay each way"""
        _l.bs_xcvr(s.h, s.net(tx), s.net(bus), s.net(rx), round(ns * 1000))

    def spike(s, net, us):
        """noise: the wire has the wrong level for a while, whoever drives it"""
        m = 1 << s.net(net); _l.bs_spike(s.h, m, 0 if s[net] else m); s.run(us); _l.bs_spike(s.h, 0, 0)

    def _sync(s):
        h = 0
        for c in s.chips: h |= 1 << c.host[0]
        _l.bs_ext(s.h, s.xd | h, s.xv | h)

    def __getitem__(s, net): return _l.bs_nets(s.h) >> s.net(net) & 1
    @property
    def ns(s): return _l.bs_time(s.h) / 1000
    @property
    def fights(s): return _l.bs_fights(s.h)
    @property
    def cycles(s): return _l.bs_cycles(s.h)
    def spis(s, jobs):
        """SPI transfers of several chips at the same time (each chip has its own host): [(chip, bytes)] -> [bytes]"""
        if not jobs: return []
        s._sync(); st = max(len(d) for _, d in jobs); k = len(jobs); rx = C.create_string_buffer(k * st)
        _l.bs_spin(s.h, k, (I * (4 * k))(*[x for c, _ in jobs for x in c.host]), round(max(c.period for c, _ in jobs) * 5), b''.join(bytes(d).ljust(st, b'\0') for _, d in jobs),
                   rx, (I * k)(*[len(d) for _, d in jobs]), st)
        return [rx.raw[i * st:i * st + len(d)] for i, (_, d) in enumerate(jobs)]

    # hosts that work on their own while the board runs (polling, 7.5 Mbit/s at 60 MHz)
    def auto(s, chips, core=0):
        for c in chips: c.auto = _l.bs_auto(s.h, *c.host, round(c.period * 4.02), core); c.acore = core
        s._sync(); _l.bs_auto_on(s.h, 1)

    def drop(s, chip): _l.bs_auto_drop(s.h, chip.auto)          # the host forgets what it has not sent yet
    def auto_on(s): s._sync(); _l.bs_auto_on(s.h, 1)

    def auto_stop(s):
        _l.bs_auto_on(s.h, 2)
        for c in s.chips:
            if hasattr(c, 'auto'):
                for _ in range(100000):
                    if _l.bs_auto_idle(s.h, c.auto): break
                    s.run(0.05)
        _l.bs_auto_on(s.h, 0); s._sync(); s.run(0.3)

    def push(s, chip, items):
        for x in items: _l.bs_auto_send(s.h, chip.auto, x if isinstance(x, int) else x[0] << 8 | x[1])

    def pull(s, chip):
        buf = (C.c_uint32 * 512)(); n = _l.bs_auto_recv(s.h, chip.auto, buf, 512); names = {v: k for k, v in chip.progs[chip.acore].tags.items()}
        return [(names.get(v >> 8 & 15, v >> 8 & 15), v & 255, 'x' * (v >> 13 & 1) + 'b' * (v >> 12 & 1)) for v in buf[:n]]

    def service(s, chips, queues, core=0):
        """one round of all hosts at once: fill TX queues (queues[i]: list of items, consumed), collect records. -> [records]"""
        rd = lambda a, n=1: (1 << 12 | core << 8 | a).to_bytes(2, 'big') + bytes(1 + 4 * n)
        r = s.spis([(c, rd(6)) for c in chips]); st = [int.from_bytes(x[3:7], 'big') for x in r]; job = []
        for c, q, v in zip(chips, queues, st):
            n = min(len(q or ()), 8 - (v >> 24 & 15)); w = b''
            it = [x if isinstance(x, int) else x[0] << 8 | x[1] for x in (q or [])[:n]]
            if n & 1: w = it.pop(0).to_bytes(4, 'big')
            for x, y in zip(it[::2], it[1::2]): w += (1 << 31 | x << 16 | y).to_bytes(4, 'big')
            if n: del q[:n]; job.append((c, (0x9000 | core << 8 | 4).to_bytes(2, 'big') + w))
        s.spis(job); need = [(i, v >> 16 & 31) for i, v in enumerate(st) if v >> 16 & 31]; out = [[] for _ in chips]
        for (i, n), x in zip(need, s.spis([(chips[i], rd(5, (n + 1) // 2)) for i, n in need])):
            names = {v: k for k, v in chips[i].progs[core].tags.items()}
            for j in range((n + 1) // 2 * 2):
                v = int.from_bytes(x[3 + 2 * j:5 + 2 * j], 'big')
                if v >> 15: out[i].append((names.get(v >> 8 & 15, v >> 8 & 15), v & 255, 'x' * (v >> 13 & 1) + 'b' * (v >> 12 & 1)))
        return out

    def run(s, us): _l.bs_run(s.h, _l.bs_time(s.h) + round(us * 1e6), 0)

    def until(s, cond, us, *nets):
        """run until cond() is true (tested at each change of the nets); False on timeout"""
        end = _l.bs_time(s.h) + round(us * 1e6); w = sum(1 << s.net(n) for n in nets) or (1 << 64) - 1
        while not cond():
            if not _l.bs_run(s.h, end, w): return bool(cond())
        return True

    # ---- traces and the independent decoder
    def clear(s): _l.bs_tclear(s.h)
    def trace(s):
        n = _l.bs_tlen(s.h); buf = (U * (2 * n))(); _l.bs_tget(s.h, buf); return [(buf[2 * i], buf[2 * i + 1]) for i in range(n)]

    def edges(s, net):
        """[(time in ns, value)] of one net"""
        k = s.net(net); out = []
        for t, v in s.trace():
            b = v >> k & 1
            if not out or out[-1][1] != b: out.append((t / 1000, b))
        return out

    def vcd(s, path, nets):
        """Steps of 1 ns, or of 10 ns for more than 2 ms: sigrok looks at every step. A clock of the chip is 12.5 ns or longer, so nothing the chip does gets lost."""
        tr = s.trace(); u = 10 if tr and _l.bs_time(s.h) - tr[0][0] > 2e9 else 1
        with open(path, 'w') as f:
            f.write(f'$timescale {u} ns $end\n$scope module bus $end\n')
            for i, n in enumerate(nets): f.write(f'$var wire 1 {chr(33 + i)} {n} $end\n')
            f.write('$upscope $end\n$enddefinitions $end\n'); last = {}; t0 = None
            for t, v in tr:
                ch = [(i, v >> s.net(n) & 1) for i, n in enumerate(nets)]
                ch = [(i, x) for i, x in ch if last.get(i) != x]
                if not ch: continue
                t0 = t if t0 is None else t0
                f.write(f'#{round((t - t0) / 1000 / u)}\n' + ''.join(f'{x}{chr(33 + i)}\n' for i, x in ch)); last.update(ch)
            f.write(f'#{round((_l.bs_time(s.h) - t0) / 1000 / u) + 1}\n')

    def sigrok(s, decoder, nets, ann=None, keep=None):
        """what sigrok (someone else's decoder) reads on the wires"""
        path = keep or tempfile.mktemp('.vcd'); s.vcd(path, nets)
        cmd = ['sigrok-cli', '-i', path, '-I', 'vcd', '-P', decoder] + (['-A', ann] if ann else [])
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if r.returncode or 'rror' in r.stderr: raise RuntimeError(r.stderr[:500])
        if not keep: os.unlink(path)
        return [l.split(': ', 1)[1] if ': ' in l else l for l in r.stdout.splitlines()]

    def __del__(s):
        try: _l.bs_free(s.h)
        except Exception: pass
