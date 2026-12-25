"""The flash filter: a controller with its own clock, the chip, and a flash memory that behaves like the data sheets say.
Every result is judged by what the flash did, not by what the chip reports.   SPDX-License-Identifier: Apache-2.0"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
bad = 0
def check(name, got, want):
    global bad
    ok = got == want; bad += not ok; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {str(got)[:300]}\n   want {str(want)[:300]}'))

class Flash:
    """SPI NOR flash, 16 MByte, modes 0 and 3. A command counts only if the clock stops at the right bit, as in real parts."""
    ID = [0xEF, 0x40, 0x18]
    def __init__(s): s.mem = {}; s.wel = False; s.log = []; s.cs = 1; s.ck = 0; s.bits = 0; s.sh = 0; s.by = []; s.out = 1
    def step(s, cs, ck, di):
        if s.cs and not cs: s.bits = 0; s.sh = 0; s.by = []; s.tx = None
        if not s.cs and cs: s.end()
        if not cs and not s.cs:
            if ck and not s.ck:
                s.sh = (s.sh << 1 | di) & 255; s.bits += 1
                if s.bits % 8 == 0: s.by.append(s.sh); s.prep()
            if not ck and s.ck and s.tx is not None: s.out = s.tx >> 7 & 1; s.tx = s.tx << 1 & 255
        s.cs, s.ck = cs, ck
    def adr(s): return s.by[1] << 16 | s.by[2] << 8 | s.by[3]
    def prep(s):
        c, n = s.by[0], len(s.by)
        if c == 0x9F: s.tx = s.ID[(n - 1) % 3]
        elif c == 0x05: s.tx = 2 * s.wel
        elif c == 0x03 and n >= 4: s.tx = s.mem.get(s.adr() + n - 4 & 0xFFFFFF, 0xFF)
    def end(s):
        if not s.by: return
        c, n, whole = s.by[0], len(s.by), s.bits % 8 == 0
        if not whole: return
        if c == 0x06 and n == 1: s.wel = True; s.log.append('wren')
        elif c == 0x04 and n == 1: s.wel = False
        elif s.wel and c == 0x02 and n >= 5:
            for i, v in enumerate(s.by[4:]): a = s.adr() & 0xFFFF00 | (s.adr() + i & 255); s.mem[a] = s.mem.get(a, 0xFF) & v
            s.wel = False; s.log.append(('program', s.adr()))
        elif s.wel and c in (0x20, 0xD8) and n == 4:
            k = 0xFFF if c == 0x20 else 0xFFFF; a = s.adr() & ~k; s.mem = {x: v for x, v in s.mem.items() if x & ~k != a}; s.wel = False; s.log.append(('erase', a))
        elif s.wel and c in (0xC7, 0x60) and n == 1: s.mem = {}; s.wel = False; s.log.append('erase all')

class Rig:
    def __init__(s, seed=1):
        s.b = Board(); s.c = s.b.chip(60, 777); s.r = random.Random(seed); s.f = Flash(); s.mode3 = 0
        for sig, n in (('ui3', 'c_cs'), ('ui4', 'c_ck'), ('ui5', 'c_di'), ('ui6', 'f_do'), ('uo4', 'f_cs'), ('uo5', 'f_ck'), ('uo6', 'f_di'), ('uo7', 'c_do')): s.c.wire(sig, n)
        for n, v in (('c_cs', 1), ('c_ck', 0), ('c_di', 0), ('f_do', 1)): s.b.ext(n, v)
    def sync(s):
        for _ in range(3): s.f.step(s.b['f_cs'], s.b['f_ck'], s.b['f_di']); s.b.ext('f_do', s.f.out)
    def set(s, n, v): s.b.ext(n, v); s.sync()
    def wait(s, ns): s.b.run(ns / 1000)
    def xfer(s, tx, n=0, mhz=20.0, bits=None, pause=51):
        """one frame: send tx, then read n bytes. bits: stop early. pause: ns with cs_n high afterwards"""
        h = 500 / mhz; out = []; s.set('c_ck', s.mode3); s.wait(h); s.set('c_cs', 0); s.wait(h + s.r.random() * 9); k = 0
        for v in list(tx) + [0] * n:
            got = 0
            for i in range(7, -1, -1):
                if bits is not None and k == bits: break
                k += 1
                if s.mode3: s.set('c_ck', 0)
                s.set('c_di', v >> i & 1); s.wait(h); got = got << 1 | s.b['c_do']; s.set('c_ck', 1); s.wait(h)
                if not s.mode3: s.set('c_ck', 0)
            out.append(got)
        s.wait(h); s.set('c_cs', 1); s.wait(pause); return out[len(tx):]

SAFE = [0x03, 0x0B, 0x05, 0x9F, 0x06, 0x04, 0x02, 0x20]
def closed():
    g = Rig(); g.b.run(1); check('the log is empty after power-up', (g.c.read(2, 7), g.c.read(2, 3)), (0, 0)); g.xfer([0x06]); g.xfer([0xC7]); check('after power-up nothing gets through', (g.f.log, g.f.bits, g.xfer([0x9F], 3)), ([], 0, [255] * 3))

def story():
    for m3 in (0, 1):
        g = Rig(); g.mode3 = m3; g.f.mem = {i: 0x40 + i for i in range(16)} | {0x300000 + i: i for i in range(8)}
        g.c.gate(1, allow=SAFE, checked=[0x02, 0x20], region=0xFFFE)          # addresses 0x0xxxxx (boot code) are read-only
        n = f'mode {3 * m3}: '
        check(n + 'identification passes', g.xfer([0x9F], 3), Flash.ID)
        check(n + 'reading passes', g.xfer([3, 0, 0, 0], 8), [0x40 + i for i in range(8)])
        g.xfer([0x06]); g.xfer([0xC7]); g.xfer([0x60]); g.xfer([0xD8, 0, 0, 0])
        check(n + 'erase-all is stopped', g.f.log, ['wren'])
        g.xfer([0x06]); g.xfer([0x20, 0, 0, 0]); g.xfer([0x02, 0, 0, 0, 0xAA])
        check(n + 'the boot area cannot be erased or changed', [x for x in g.f.log if x != 'wren'], [])
        g.xfer([0x06]); g.xfer([0x20, 0x30, 0, 0]); g.xfer([0x06]); g.xfer([0x02, 0x30, 0, 0, 0xAA, 0x55])
        check(n + 'the data area can', [x for x in g.f.log if x != 'wren'], [('erase', 0x300000), ('program', 0x300000)])
        check(n + 'and reads back', g.xfer([3, 0x30, 0, 0], 3), [0xAA, 0x55, 0xFF])
        g.c.gatelog(); g.xfer([0xC7]); g.xfer([0x20, 0, 0, 0]); g.xfer([0x05], 1); g.b.run(0.3)
        check(n + 'the log says so', g.c.gatelog(), [('BLOCK', 0xC7), ('pass', 0x20), ('BLOCK-ADDR', 0x20), ('pass', 0x05)])

def storm(seed, n=700):
    """random rules, random frames, random speeds up to 50 MHz: the flash must see exactly what the rules allow"""
    r = random.Random(seed); g = Rig(seed); err = []; blocked = 0
    for k in range(n):
        if k % 50 == 0:
            allow = r.sample(range(256), r.choice([1, 20, 128, 250])); chk = r.sample(allow, min(len(allow), r.randrange(5))); reg = r.getrandbits(16); fine = r.randrange(2); g.mode3 = r.randrange(2)
            g.set('c_ck', g.mode3); g.c.gate(1, allow=allow, checked=chk, region=reg, fine=fine); g.b.run(0.2); g.c.gatelog()
        c = r.choice([r.randrange(256), r.choice(allow), r.choice(chk or allow)]); tx = [c] + [r.randrange(256) for _ in range(r.randrange(7))]; cut = r.randrange(1, 8 * len(tx) + 1) if r.random() < .3 else 8 * len(tx)
        g.xfer(tx, mhz=r.uniform(1, 50), bits=cut)
        want = cut
        if cut >= 8 and c not in allow: want = 7
        elif cut >= 16 and c in chk and not reg >> (tx[1] >> (2 if fine else 4) & 15) & 1: want = 15
        blocked += want != cut; seen = int(''.join(f'{v:08b}' for v in tx)[:want], 2)
        have = 0
        for v in g.f.by: have = have << 8 | v
        have = have << g.f.bits % 8 | g.f.sh & (1 << g.f.bits % 8) - 1
        if (g.f.bits, have) != (want, seen): err.append((k, hex(c), cut, want, g.f.bits, hex(have)))
        g.b.run(r.choice([0, 0.2])); log = [('pass' if c in allow else 'BLOCK', c)] if cut >= 8 else []
        if want == 15 and cut > 15: log.append(('BLOCK-ADDR', c))
        got = g.c.gatelog()
        if got != log: err.append((k, 'log', got, log))
    check(f'random frames, seed {seed}: {n} frames, {blocked} stopped, up to 50 MHz', err[:3], []); return blocked

def switching():
    g = Rig(); g.c.gate(1, allow=SAFE); h = 100
    g.set('c_cs', 0); g.wait(h)                                                 # a frame is running
    for i in range(4): g.set('c_di', 0); g.wait(h); g.set('c_ck', 1); g.wait(h); g.set('c_ck', 0)
    g.c.write(2, 3, 0); g.b.run(1)
    for i in range(4): g.set('c_di', [0, 1, 0, 1][i]); g.wait(h); g.set('c_ck', 1); g.wait(h); g.set('c_ck', 0)
    check('closing waits for the end of the frame', (g.f.bits, g.f.by), (8, [0x05])); g.set('c_cs', 1); g.wait(h)
    check('then it is closed', (g.xfer([0x9F], 3), g.f.bits), ([255] * 3, 8))
    g.set('c_cs', 0); g.wait(h); g.c.gate(1, allow=SAFE)                           # opening in the middle of a frame
    for i in range(8): g.set('c_di', 0x9F >> 7 - i & 1); g.wait(h); g.set('c_ck', 1); g.wait(h); g.set('c_ck', 0)
    check('opening waits for the end of the frame', g.f.bits, 8); g.set('c_cs', 1); g.wait(h); check('then it is open', g.xfer([0x9F], 3), Flash.ID)
    g.b.run(0.3); g.c.gatelog(); g.xfer([0x9F], 3, pause=0); r1 = g.xfer([0x9F], 3); r2 = g.xfer([0x9F], 3); g.b.run(0.3)
    check('a pause of 25 ns is too short: the next frame is stopped, the one after it passes', (r1, r2, g.c.gatelog()), ([255] * 3, Flash.ID, [('pass', 0x9F), ('TIME', 0x9F), ('pass', 0x9F)]))
    g.set('c_cs', 0); g.wait(h); [(g.set('c_di', 0x05 >> 7 - i & 1), g.wait(h), g.set('c_ck', 1), g.wait(h), g.set('c_ck', 0)) for i in range(4)]; n = g.f.bits
    g.c.write(2, 3, 2); g.b.run(1); check('mode 2 waits for the end of the frame', (n, g.b['f_cs']), (4, 0)); g.set('c_cs', 1); g.wait(h)
    g.c.write(2, 3, 2); g.b.run(1); check('mode 2: the flash pins belong to the cores, the filter is off', g.xfer([0x9F], 3) != Flash.ID, True)

if __name__ == '__main__':
    closed(); story(); switching(); tot = sum(storm(s) for s in range(1, 1 + int(sys.argv[1]) if len(sys.argv) > 1 else 5))
    print(f'failures: {bad}'); sys.exit(bad > 0)
