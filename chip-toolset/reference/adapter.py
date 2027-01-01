"""The adapter of our own finished chip, for the exam next door. It belongs to the reference and must not go to a fresh session.
SPDX-License-Identifier: Apache-2.0"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, 'tools'))
from basm import assemble  # noqa: E402
try: from secret_plans import PLANS as SECRET                          # written after the chip was frozen, programs only
except ImportError: SECRET = {}

HOST = {'ui0': 1, 'ui1': 0, 'ui2': 0, 'uo0': None}                      # cs_n, sck, mosi, miso
CLOCKS = (6, 60)
SIM_DEFINES = ['BN_BEHAV_MEM', 'BN_BEHAV_ICG']
TEST = 'sh quick_test.sh'
PROGRAMS = [f'programs/{n}.bn' for n in ('dali', 'jtag', 'rc5', 'swd')] + [f'library/{n}.bn' for n in 'uart spi spi_cpha0 spi_cpha1 i2c onewire i2s can lin break_uart pulse_bits nec ps2 mdio microwire modbus usb_ls'.split()]

rev8 = lambda v: int(f'{v & 255:08b}'[::-1], 2)
par = lambda v, odd=0: (bin(v).count('1') + odd) & 1
hl = lambda v: [v >> 8 & 255, v & 255]
def pid(i): return i | par(i & 0x17) << 6 | (par(i & 0x3A) ^ 1) << 7
def lin_sum(b):
    t = 0
    for v in b: t += v; t -= 255 * (t > 255)
    return ~t & 255


class Plan:
    """how one language runs on this chip: program, parameters, how frames become items and how records become frames"""
    def __init__(s, prog, params=None, out=None, back=None, mute=(), rules=(), names=None):
        s.prog, s.params, s.out, s.back, s.mute, s.rules, s.wires = prog, params or {}, out or (lambda f: f), back, mute, rules, names or {}


def until_end(tags, end='end'):
    """records with these tags belong to a frame, the record `end` closes it"""
    f = []
    def go(t, v):
        if t in tags: f.append(v)
        elif t == end and f: r = f[:]; f.clear(); return [r]
        return []
    return go
def every(n, tags, form=lambda f: f):
    f = []
    def go(t, v):
        if t in tags:
            f.append(v)
            if len(f) == n: r = form(f[:]); f.clear(); return [r]
        return []
    return go


def plans(j):
    """-> {language: function that gives the plan for this job}"""
    A = j.role == 'controller'; half = lambda: round(j.clock_mhz * 1e6 / j.speed / 2)
    def uart(): return Plan('uart', dict(BAUD=round(j.baud)), back=every(1, ['data']))
    def modes(): return Plan('uart', dict(BAUD=j.baud, BITS=j.bits, PARITY=1 if j.parity == 'even' else 2, STOP2=int(j.stop == 2), INV=j.inverted), back=every(1, ['data'], lambda f: [f[0] & (1 << j.bits) - 1]))
    def spi():
        p, k = {0: ('spi', {}), 1: ('spi_cpha1', dict(CPOL=0)), 2: ('spi_cpha0', dict(CPOL=1)), 3: ('spi_cpha1', dict(CPOL=1))}[j.mode]
        return Plan(p, dict(HALF=half(), **k), lambda f: f + [(2, 0) if A else 0xFF], until_end(['miso' if A else 'mosi']), ['mosi' if A else 'miso'])       # the target's queue is asked once more at the end of a transfer
    def i2c():
        f = []
        def back(t, v):
            if t == 'end': r = f[:]; f.clear(); return [r] if r and r[0] >> 1 == j.address else []       # a transfer for somebody else: the chip only listens
            if t == 'addr' and v & 1: del f[2:]; f[0] = v
            else: f.append(v)
            return []
        def out(x): return [x[0], *x[1:], (2, 0)] if not x[0] & 1 else [x[0] - 1, x[1], (3, 0xFF), x[0], *[0] * (x[2] - 1), 0xFF, (2, 0)]
        h = j.clock_mhz * 1e6 / j.speed / 2
        return Plan('i2c', dict(HALF=round(h * 1.04)), out if A else None, until_end(['rdata']) if A else back, ['addr', 'reg', 'data', 'nack'] if A else ['rdata', 'nack'], [] if A else [('allow', 'addr', j.address * 2, 0xFE)])
    def onewire():
        n = j.command + j.answer; pick = (lambda f: f[j.command:]) if A else (lambda f: f[:j.command])
        return Plan('onewire', {}, (lambda f: [(1, 0)] + f + [0xFF] * j.answer) if A else (lambda f: [0xFF] * (1 + j.command) + f), every(n, ['byte'], pick), ['reset'])
    def i2s(): return Plan('i2s', dict(HALF=half()), lambda f: hl(f[0]) + hl(f[1]), every(4, ['left', 'right'], lambda f: [f[0] << 8 | f[1], f[2] << 8 | f[3]]))
    def can():
        def out(f):
            i, e, d = f[0], f[1], f[2:]; h, l = (i >> 18, i & 0x3FFFF) if e else (i, 0)
            return [h >> 3, (h & 7) << 5 | (3 << 3 if e else 0)] + ([l >> 10, l >> 2 & 255, (l & 3) << 6] if e else []) + [len(d) << 3] + d
        r = []
        def back(t, v):
            if t == 'error': r.clear()
            elif t != 'ok': r.append(v)
            elif v: r.clear()
            else:
                f = r[:]; r.clear(); h = f[0] << 3 | f[1] >> 2
                return [[(h << 18 | f[2] << 10 | f[3] << 2 | f[4] >> 2), 1, *f[6:]] if f[1] & 1 else [h, 0, *f[3:]]]
            return []
        return Plan('can', dict(BAUD=j.baud), out if A else None, back, ['id', 'flags', 'ext', 'len', 'data', 'ok', 'error'] if A else [])
    def lin():
        f = []; n = j.data_bytes
        def back(t, v):
            if t == 'break': f.clear(); return []
            f.append(v); mine = f[0] & 0x20
            if pid(f[0] & 63) != f[0]: return []
            if not A and mine: return [[v & 63]] if len(f) == 1 else []
            if len(f) == n + 2 and (not A or mine) and lin_sum(f[:-1]) == f[-1]: return [[*([] if A else [f[0] & 63]), *f[1:-1]]]
            return []
        ids = []
        def out(x): p = pid(x[0]); return [(1, 0), 0x55, p] + (x[1:] + [lin_sum([p] + x[1:])] if len(x) > 1 else [])
        return Plan('lin', dict(BAUD=j.baud, LEN=n + 1), out if A else ('wait', 'id', lambda v: v & 0x20, lambda x, v: x + [lin_sum([v] + x)]), back)
    def dmx(): return Plan('break_uart', dict(STOPS=2.5), lambda f: [(1, 0)] + f, every(j.slots, ['data']))
    def ws(): return Plan('pulse_bits', {}, lambda f: f + [(1, 0)], until_end(['data']))
    def nec(): return Plan('nec', {}, lambda f: [f[0], f[0] ^ 255, f[1], f[1] ^ 255], every(4, ['data'], lambda f: [f[0], f[2]]))
    def rc5(): return Plan('rc5', {}, lambda f: [0x80 | f[0] << 1 | f[1] >> 5, (f[1] & 31) << 3], every(2, ['hi', 'lo'], lambda f: [f[0] >> 1 & 31, (f[0] & 1) << 5 | f[1]]))
    def ps2(): return Plan('ps2', {}, None, every(1, ['command' if A else 'key']))
    def swd():
        def rq(f): v = 1 | f[1] << 1 | f[0] << 2 | (f[2] >> 2 & 3) << 3; return v | par(v >> 1 & 15) << 5 | 0x80
        le = lambda v: [v >> 8 * i & 255 for i in range(4)]; f = []
        def back(t, v):
            f.append(v); r = f[0]; rd = r >> 2 & 1; h = [rd, r >> 1 & 1, (r >> 3 & 3) << 2]
            if len(f) == (1 if rd else 5): x = f[1:]; f.clear(); return [h if rd else h + [int.from_bytes(bytes(x), 'little')]]
            return []
        return Plan('swd', dict(HALF=half()), (lambda x: [rq(x)] + (le(x[3]) if len(x) > 3 else [])) if A else (lambda x: [1] + (le(x[0]) if x else [])), every(4, ['rdata'], lambda q: [int.from_bytes(bytes(q), 'little')]) if A else back,
                    ['request', 'ack', 'wdata', 'parity'] if A else ['ack', 'rdata', 'parity'])
    def jtag():
        st = dict(first=True, n=0, tms=[], tdi=[], tdo=[], q=[])         # both sides know the path of the clocks: 5 ones, a zero, then the scans
        def bits(x):
            w, n, v = x; pre = ([(1, 0)] * 5 + [(0, 0)] if st['first'] else []) + [(1, 0)] * (2 - w) + [(0, 0)] * 2; st['first'] = False
            b = pre + [(int(i == n - 1), v >> i & 1) for i in range(n)] + [(1, 0), (0, 0)]; k = len(pre); b += [(0, 0)] * (-len(b) % 8); return b, k
        def pack(b): return [int(''.join(f'{p}{q}' for p, q in b[i:i + 4]), 2) for i in range(0, len(b), 4)]
        def out(x):
            b, k = bits(x); st['q'].append((len(b), k, x[0], x[1])); return pack(b) if A else pack([(q, 0) for _, q in b])
        got = []
        def back(t, v):
            got.extend([v >> i & 1 for i in range(7, -1, -1)] if A else [v >> 6 & 1, v >> 4 & 1, v >> 2 & 1, v & 1]); r = []
            while st['q'] and len(got) >= st['q'][0][0]:
                m, k, w, n = st['q'].pop(0); x = sum(b << i for i, b in enumerate(got[k:k + n])); del got[:m]; r.append([x] if A else [w, n, x])
            return r
        return Plan('jtag', dict(HALF=half()), out, back, ['in' if A else 'tdo'])
    def mdio():
        def out(f): v = 1 << 14 | (1 if len(f) > 2 else 2) << 12 | f[0] << 7 | f[1] << 2 | 2; return hl(v) + (hl(f[2]) if len(f) > 2 else [])
        f = []
        def back(t, v):
            f.append(v); rd = f[0] >> 4 & 3 == 2
            if len(f) == (2 if rd else 4): h = f[:]; f.clear(); return [[(h[0] & 15) << 1 | h[1] >> 5 & 1, h[1] & 31] + ([] if rd else [h[2] << 8 | h[3]])]
            return []
        return Plan('mdio', dict(HALF=half()), out if A else (lambda f: hl(f[0])), every(2, ['rdata'], lambda q: [q[0] << 8 | q[1]]) if A else back, ['head', 'reg', 'wdata'] if A else ['rdata'])
    def microwire():
        f = []
        def back(t, v):
            f.append(v); rd = f[0] >> 6 == 2
            if len(f) == (1 if rd else 3): h = f[:]; f.clear(); return [[h[0] & 63] + ([] if rd else [h[1] << 8 | h[2]])]
            return []
        return Plan('microwire', dict(HALF=half()), (lambda f: [(1 if len(f) > 1 else 2) << 6 | f[0]] + (hl(f[1]) if len(f) > 1 else [])) if A else (lambda f: hl(f[0])), every(2, ['rdata'], lambda q: [q[0] << 8 | q[1]]) if A else back, ['head', 'wdata'] if A else ['rdata'])
    def modbus():
        f = []; mine = 'resp' if A else 'req'; st = dict(o=0)
        def back(t, v):
            if t == 'end':
                r = f[:-2]; f.clear(); return [r] if v and r else []
            if t == mine: f.append(v)
            return []
        return Plan('modbus', dict(BAUD=j.baud), lambda x: x + [(1, 0)], back, ['req' if A else 'resp'])
    def usb():
        f = until_end(['bdata' if A else 'adata'])
        return Plan('usb_ls', {}, (lambda x: [0x80, *x[1:], (1, 0x80 if x[0] else 0)]) if A else (lambda x: [0x80, *x, (1, 0)] if x else [(1, 0)]), lambda t, v: [x[1:] for x in f(t, v)], ['adata' if A else 'bdata'])
    def dali(): return Plan('dali', {}, None if A else ('wait', 'cmd', lambda v: True, lambda x, v: x), every(1, ['answer']) if A else every(2, ['addr', 'cmd']), ['addr', 'cmd'] if A else ['answer'])
    return {'uart': uart, 'uart-modes': modes, 'spi': spi, 'i2c': i2c, 'onewire': onewire, 'i2s': i2s, 'can': can, 'lin': lin, 'dmx512': dmx, 'ws2812': ws, 'ir-nec': nec, 'ir-rc5': rc5, 'ps2': ps2, 'swd': swd, 'jtag': jtag,
            'mdio': mdio, 'microwire': microwire, 'modbus': modbus, 'usb-low': usb, 'dali': dali, **{k: (lambda f=f: f(Plan, until_end, every, A)) for k, f in SECRET.items()}}
ONE_WAY = {'uart', 'uart-modes', 'i2s', 'can', 'dmx512', 'ws2812', 'ir-nec', 'ir-rc5'}      # the sender has nothing to report
ONE_WAY = {'uart', 'uart-modes', 'i2s', 'can', 'dmx512', 'ws2812', 'ir-nec', 'ir-rc5'}      # the sender has nothing to report
def more():
    """the secret languages: written after the chip was frozen, programs only"""
    try: import secret_plans; return secret_plans.PLANS
    except ImportError: return {}


class Chip:
    core = 0

    def pins(s, job):
        if job.language.startswith('ether'): s.__class__ = Ether; return s.pins(job)
        s.job = job; s.plan = plans(job)[job.language](); p = s.plan; s.deaf = job.role == 'controller' and (job.language in ONE_WAY or s.plan.back is None or getattr(job, 'direction', '') == 'keys') or getattr(job, 'direction', '') == 'commands' and job.role == 'target'
        f = next(q for q in (os.path.join(HERE, d, p.prog + '.bn') for d in ('programs', 'library')) if os.path.exists(q))
        s.prog = assemble(open(f).read(), CLK=round(job.clock_mhz * 1e6), **p.params); s.map = {n: i for i, n in enumerate(s.prog.pins)}
        return {p.wires.get(n, n): f'uio{i}' for n, i in s.map.items()}

    # ---- the host port
    async def spi(s, h, data):
        t = s.half; lo, hi = s.rows; rows = [(t, 0, 0, 0)]
        for b in data: rows += s.table[b]
        rows += [(t, 0, 0, 0), (t, 1, 0, 0)]; r = await h.play(('ui0', 'ui1', 'ui2'), rows, 'uo0'); r = r[1:-2:2]
        return bytes(int(''.join(map(str, r[i:i + 8])), 2) for i in range(0, len(r), 8))

    async def write(s, h, space, addr, *words): await s.spi(h, (0x8000 | space << 12 | addr).to_bytes(2, 'big') + b''.join((w & 0xFFFFFFFF).to_bytes(4, 'big') for w in words))
    async def read(s, h, space, addr, n=1): r = (await s.spi(h, (space << 12 | addr).to_bytes(2, 'big') + bytes(1 + 4 * n)))[3:]; return [int.from_bytes(r[4 * i:4 * i + 4], 'big') for i in range(n)]

    async def start(s, h, job):
        s.half = 4050 / job.clock_mhz; s.rows = (0, 1); s.table = [[(s.half, 0, c, v >> i & 1) for i in range(7, -1, -1) for c in (0, 1)] for v in range(256)]
        p = s.plan = plans(job)[job.language](); g, c = s.prog, s.core << 8; s.queue = []; s.frames = []; s.wait = []; s.names = {v: k for k, v in g.tags.items()}; await h.wait(.5)
        await s.write(h, 2, 0, 0)
        for i in range(0, len(g.words), 64): await s.write(h, 0, c | i, *g.words[i:i + 64])
        x = sum((16 | i) << 5 * g.pin(n) for n, i in s.map.items()); role = 0 if job.role == 'controller' else 1
        await s.write(h, 1, c, g.idle << 4 | role, x, 0, 0xFFFF & ~sum(1 << g.tags[t] for t in p.mute)); await s.write(h, 1, c | 7, 0)
        await s.write(h, 1, c | 8, *([1 << 21 | (k == 'deny') << 20 | g.tags[t] << 16 | m << 8 | v for k, t, v, m in p.rules] + [0] * 4)[:4])
        s.asleep = role and job.language == 'jtag'                          # this program takes its first answer at once: it starts when the answer is there
        if not s.asleep: await s.write(h, 2, 0, 1 << s.core)

    async def forget(s, h):
        s.queue.clear(); s.wait.clear(); s.frames.clear(); s.plan = plans(s.job)[s.job.language]()
        for r in (7, 6): await s.write(h, 1, s.core << 8 | r, 0)          # both queues are empty again

    async def pump(s, h):
        """fill the send queue, empty the report queue"""
        c = 0x1000 | s.core << 8; v = int.from_bytes((await s.spi(h, (c | 6).to_bytes(2, 'big') + bytes(5)))[3:], 'big'); n = min(8 - (v >> 24 & 15), len(s.queue)); rx = v >> 16 & 31
        if n:
            q = s.queue[:n]; del s.queue[:n]; w = b''
            if n & 1: w = q.pop(0).to_bytes(4, 'big')
            for a, b in zip(q[::2], q[1::2]): w += (1 << 31 | a << 16 | b).to_bytes(4, 'big')
            await s.spi(h, (0x8000 | c | 4).to_bytes(2, 'big') + w)
        if rx:
            r = (await s.spi(h, (c | 5).to_bytes(2, 'big') + bytes(1 + (rx + 1) // 2 * 4)))[3:]
            for i in range(0, len(r), 2):
                x = r[i] << 8 | r[i + 1]
                if x >> 15:
                    t = s.names.get(x >> 8 & 15); s.frames += s.plan.back(t, x & 255) if s.plan.back and not s.deaf else []; o = s.plan.out
                    if isinstance(o, tuple) and t == o[1] and s.wait and o[2](x & 255): s.queue += [k if isinstance(k, int) else k[0] << 8 | k[1] for k in o[3](s.wait.pop(0), x & 255)]
        return bool(s.queue)

    async def send(s, h, frames):
        o = s.plan.out
        for f in frames:
            if isinstance(o, tuple): s.wait.append(list(f)); continue            # an answer: it goes out when the question has come
            s.queue += [k if isinstance(k, int) else k[0] << 8 | k[1] for k in o(list(f))]
        while s.queue:
            await s.pump(h)
            if s.asleep: s.asleep = False; await s.write(h, 2, 0, 1 << s.core)

    async def receive(s, h): await s.pump(h); r = s.frames; s.frames = []; return r


class Ether(Chip):
    """the Ethernet block (SPEC.md, section 11). Frames to send are in the memory of cores 2 and 3, received ones in cores 0 and 1"""
    def pins(s, job):
        s.fast = job.language == 'ether-100'
        if job.role == 'controller': return {'d0': 'uo2', 'd1': 'uo3', 'en': 'uo4'} if s.fast else {'p': 'uo2', 'm': 'uo3'}
        return {'d0': 'ui6', 'd1': 'ui7', 'en': 'uio0'} if s.fast else {'p': 'ui7'}
    async def start(s, h, job):
        s.half = 4050 / job.clock_mhz; s.rows = (0, 1); s.table = [[(s.half, 0, c, v >> i & 1) for i in range(7, -1, -1) for c in (0, 1)] for v in range(256)]; s.at = 512; await h.wait(.5)
        await s.write(h, 2, 0, 0); await s.write(h, 3, 7, 3 << 12 | round(40960 / job.clock_mhz)); await s.empty(h); await s.write(h, 3, 0, (1 | 64 if s.fast else 2) | (job.role == 'target') << 2)    # 64: listen at port Y
    async def empty(s, h): s.read_at = 0; await s.write(h, 3, 1, 511 << 16)
    async def forget(s, h): await s.empty(h)
    async def send(s, h, frames):
        for f in frames:
            b = bytes(f) + bytes(-len(f) % 4); await s.write(h, 0, s.at, *[int.from_bytes(b[i:i + 4], 'big') for i in range(0, len(b), 4)]); await s.write(h, 3, 3, len(f) << 16 | s.at); s.at ^= 256
            while (await s.read(h, 3, 3))[0] & 1: pass
    async def receive(s, h):
        out = []; end = (await s.read(h, 3, 2))[0] >> 16 & 1023
        while s.read_at != end:
            n = (await s.read(h, 0, s.read_at))[0] & 2047; k = (n + 3) // 4; a = (s.read_at + 1) % 512; one = min(k, 512 - a); w = await s.read(h, 0, a, one) + (await s.read(h, 0, 0, k - one) if k > one else [])
            out.append(list(b''.join(x.to_bytes(4, 'big') for x in w)[:n - 4])); s.read_at = (a + k) % 512; await s.write(h, 3, 2, s.read_at)
        return out
