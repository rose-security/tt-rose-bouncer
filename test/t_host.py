"""The host port: random bursts, broken-off transfers, every register, compared with a simple list of what must be in the chip.   SPDX-License-Identifier: Apache-2.0"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
import board
import t_gate
bad = 0
def check(name, got, want):
    global bad
    ok = got == want; bad += not ok; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {str(got)[:300]}\n   want {str(want)[:300]}'))
L = lambda v: v if isinstance(v, list) else [v]

def memory(seed):
    r = random.Random(seed); b = Board(); c = b.chip(60, seed); mem = {}; err = []
    regs = {0: 0xF7, 1: 0xFFFFF, 2: 0xFFFFF, 3: 0xFFFF, 8: 0x3FFFFF, 9: 0x3FFFFF, 10: 0x3FFFFF, 11: 0x3FFFFF}      # register: the bits that exist
    for k in range(4):                                                              # power-up values and full programs
        w = [r.getrandbits(32) for _ in range(256)]; c.write(0, k << 8, *w); mem.update({(0, k << 8 | i): v for i, v in enumerate(w)})
        mem.update({(1, k << 8 | i): 0 for i in regs})
    for i in (3, 5, 6): mem[2, i] = 0
    for step in range(400):
        k = r.randrange(4); kind = r.randrange(6)
        if kind < 2:
            a = r.randrange(256); n = min(r.randrange(1, 20), 256 - a); w = [r.getrandbits(32) for _ in range(n)]
            if kind: c.write(0, k << 8 | a, *w); mem.update({(0, k << 8 | a + i): v for i, v in enumerate(w)})
            else: g = L(c.read(0, k << 8 | a, n)); e = [mem[0, k << 8 | a + i] for i in range(n)]; err += [(step, 'program', k, a, g, e)] * (g != e)
        elif kind == 2:
            lo, hi = r.choice([(0, 3), (8, 11)]); a = r.randrange(lo, hi + 1); w = [r.getrandbits(32) for _ in range(r.randrange(1, hi - a + 2))]
            c.write(1, k << 8 | a, *w); mem.update({(1, k << 8 | a + i): v & regs[a + i] for i, v in enumerate(w)})
        elif kind == 3:
            lo, hi = r.choice([(0, 3), (8, 11)]); a = r.randrange(lo, hi + 1); n = r.randrange(1, hi - a + 2); g = L(c.read(1, k << 8 | a, n)); e = [mem[1, k << 8 | a + i] for i in range(n)]
            err += [(step, 'register', k, a, [hex(x) for x in g], [hex(x) for x in e])] * (g != e)
        elif kind == 4:                                                              # broken off: only complete words may arrive
            a = r.randrange(200); w = [r.getrandbits(32) for _ in range(3)]; full = r.randrange(3); data = (0x8000 | k << 8 | a).to_bytes(2, 'big') + b''.join(x.to_bytes(4, 'big') for x in w)
            c.spi(data[:2 + 4 * full + r.randrange(4)]); mem.update({(0, k << 8 | a + i): w[i] for i in range(full)})
        else:
            w = [r.getrandbits(32), r.getrandbits(20)]; c.write(2, 5, *w); mem[2, 5], mem[2, 6] = w; g = c.read(2, 5, 2); err += [(step, 'gate registers', g, w)] * (g != w)
    check(f'program memory and registers, seed {seed}', err[:2], []); check('  chip id', c.read(2, 2), 0x424E4331)

def queues():
    b = Board(); c = b.chip(60, 5); c.wire('uio0', 'd')
    c.write(1, 4, *range(1, 9)); check('eight single bytes fit', c.status(0)['tx'], 8); c.write(1, 4, 9); check('the ninth is ignored', c.status(0)['tx'], 8)
    c.write(1, 7, 0); check('flush', c.status(0)['tx'], 0); c.write(1, 4, 1 << 31 | 0x12 << 16 | 0x34, 0x56, 1 << 31 | 0x78 << 16 | 0x9A); check('two bytes per word', c.status(0)['tx'], 5)

def slow_answer():
    """sck at the limit (clock / 8) and an answer that reaches the host late: long wires, a slow pin, a level shifter"""
    b = Board(); c = b.chip(60, 9); rnd = random.Random(4); v = [rnd.getrandbits(32) for _ in range(6)]; c.write(0, 0, *v); st = c.period / 4000; hist = []      # steps of a quarter clock, in ns
    pin = {x: 1 << b.net(f'h0_{x}') for x in ('cs', 'sck', 'mosi')}; val = [pin['cs']]
    def ext(x, y): val[0] = val[0] & ~pin[x] | (pin[x] if y else 0); board._l.bs_ext(b.h, sum(pin.values()), val[0])
    def run(n):
        for _ in range(n): b.run(us=st / 1000); hist.append(b['h0_miso'])
    for late in (0, 20, 40):
        n = int(late / st + .999); r = 0; ext('cs', 0); run(16)
        for x in (0).to_bytes(2, 'big') + bytes(25):
            for i in range(7, -1, -1): ext('mosi', x >> i & 1); run(16); r = r << 1 | hist[-1 - n]; ext('sck', 1); run(16); ext('sck', 0)
        run(16); ext('cs', 1); run(16); check(f'clock / 8, the answer {late} ns late', [r >> 32 * i & 0xFFFFFFFF for i in range(5, -1, -1)], v)

def gate():
    g = t_gate.Rig(3); c = g.c; allow = sum(1 << x for x in t_gate.SAFE); c.write(2, 3, 0); c.write(2, 4, *[allow >> 32 * i & 0xFFFFFFFF for i in range(7, -1, -1)]); c.write(2, 3, 1)
    check('allow map written in one burst', (g.xfer([0x9F], 3), g.xfer([0x06]), g.xfer([0xC7]), g.f.log), (t_gate.Flash.ID, [], [], ['wren']))
    check('log read in one burst', c.read(2, 7, 5), [0x1009F, 0x10006, 0x101C7, 0, 0])
    for x in (0x9F, 0xC7, 0x05, 0x06, 0x04, 0x0B): g.xfer([x], 1)
    b1 = c.read(2, 7, 5); check('a full log keeps the oldest four and says that some are missing', b1, [0x3009F, 0x101C7, 0x10005, 0x10006, 0])
    g.xfer([0x03], 1); check('then it works again', c.read(2, 7, 2), [0x10003, 0])

if __name__ == '__main__':
    for s in range(1, 1 + int(sys.argv[1]) if len(sys.argv) > 1 else 5): memory(s)
    queues(); slow_answer(); gate(); print(f'failures: {bad}'); sys.exit(bad > 0)
