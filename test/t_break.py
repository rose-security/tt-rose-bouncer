"""A hostile controller against the firewall in the cores, for the languages with a select wire. It breaks frames in the middle of a byte, moves the data wire just after
the clock edge, gives very short pulses on the select wire, and selects while the clock is not at rest. Each trick tries to make the target read something else than the middle.
t_break.py [frames] [seed]     Judged on the target's wires by a reader of its own.     SPDX-License-Identifier: Apache-2.0"""
import os, random, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
N = int(sys.argv[1]) if len(sys.argv) > 1 else 400; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1; CK = 1 / 60
KINDS = ('broken byte', 'late data', 'short select', 'clock active', 'extra bits')
b8 = lambda v: f'{v:08b}'; lsb = lambda v: b8(v)[::-1]; same = lambda x: x
# name, program, parameters, select while it rests, clock while it rests, clock level at which the target reads, data wire, forbidden record, allowed values, bits of a command,
# what a target does with the bits of a frame before it looks for a command
ALL = [('SPI mode 0', 'spi', {}, 1, 0, 1, 'mosi', ('mosi', 0xC7), (0x03, 0x05, 0x46), b8, same), ('SPI mode 1', 'spi_cpha1', {}, 1, 0, 0, 'mosi', ('mosi', 0xC7), (0x03, 0x05, 0x46), b8, same),
       ('SPI mode 2', 'spi_cpha0', {}, 1, 1, 0, 'mosi', ('mosi', 0xC7), (0x03, 0x05, 0x46), b8, same), ('SPI mode 3', 'spi_cpha1', dict(CPOL=1), 1, 1, 1, 'mosi', ('mosi', 0xC7), (0x03, 0x05, 0x46), b8, same),
       ('SPI, 3 wires', 'spi_3wire', {}, 1, 1, 1, 'sdio', ('cmd', 0x47), (0x03, 0x05, 0x46), b8, same), ('SPI, dual', 'spi_dual', {}, 1, 0, 1, 'io0', ('cmd', 0xC7), (), b8, same),
       ('9-bit display', 'lcd_9bit', {}, 1, 0, 1, 'sda', ('command', 0xC7), (0x03, 0x05, 0x46), lambda v: '0' + b8(v), same), ('DS1302', 'ds1302', dict(HALF=20), 0, 0, 1, 'io', ('cmd', 0x8E), (0x80, 0x84, 0xC0), lsb, same),
       ('Microwire', 'microwire', {}, 0, 0, 1, 'di', ('head', 0x45), (0x46, 0x7F, 0x51), lambda v: '1' + b8(v), lambda x: x.lstrip('0'))]

def target(edges, off, sample, rest, old):
    """the frames that a target sees, as strings of bits. If data and clock move together, a slow target still reads the old value (old = 1), a fast one the new value"""
    out = []; cur = None; pc, pk, pd = off, rest, 0
    for _, cs, ck, d in edges:
        if cs != off and pc == off: cur = ''
        if cs == off and cur is not None: out.append(cur); cur = None
        if cur is not None and pc != off and ck != pk and ck == sample: cur += str(pd if old else d)
        pc, pk, pd = cs, ck, d
    return out + ([cur] if cur is not None else [])

def attack(k):
    name, file, par, off, rest, sample, data, (tag, BAD), oks, bits, eats = ALL[k]; r = random.Random(f'{SEED} {name}'); on = 1 - off
    p = assemble(open(os.path.join(HERE, '..', 'programs', file + '.bn')).read(), **par); b = Board(); c = b.chip(60, 0); n = p.pins; se, ck = n[0], n[1]
    for i, x in enumerate(n): c.wire(f'uio{i}', x); c.wire(f'uio{i + 4}', x + '2')
    b.pulldown(*[x + '2' for x, up in zip(n, (off, rest, 0, 0)) if not up]); b.ext(se, off); b.ext(ck, rest); b.ext(data, 0)
    c.load(0, p, MID, {x: x for x in n}, {x: x + '2' for x in n}, rules=[('deny', tag, BAD)]); b.run(12)
    h = lambda: b.run(p.params.get('HALF', 8) * CK * r.uniform(1.0, 2.5))
    def clock(bs, late=0):
        """late: the wire shows this bit up to the clock edge, and something else a moment later"""
        for x in bs:
            x = int(x); y = 1 - x if late and r.random() < 0.5 else x
            def read(level):
                b.ext(ck, level)
                if y != x: b.run(late); b.ext(data, y)
            if sample != rest: b.ext(data, x); h(); read(1 - rest); h(); b.ext(ck, rest)
            else: h(); b.ext(ck, 1 - rest); b.ext(data, x); h(); read(rest)
    hits = dict.fromkeys(KINDS, 0); tries = dict.fromkeys(KINDS, 0); seen = good = 0; evil0 = bits(BAD); gap = p.params.get('HALF', 8) * 2 * CK
    for f in range(N):
        b.clear(); want = None; kind = r.choice((None, *KINDS) if oks else KINDS); dat = lambda: ''.join(bits(r.choice([v for v in range(256) if v != BAD and v & 0xFE != BAD])) for _ in range(2))
        def sel(v): b.ext(se, on if v else off); b.run(gap + (0.3 if v else r.uniform(0.5, 1.0)))
        some = ''.join(r.choice('01') for _ in range(r.choice([1, 2, 3, 4, 5, 6, 7, 9, 12, 15]))); evil = evil0 + dat()
        if kind is None: sel(1); want = bits(r.choice(oks)) + (dat() if file != 'microwire' else ''.join(r.choice('01') for _ in range(16))); clock(want)       # an allowed frame: has to get through whole
        elif kind == 'broken byte':                                    # deselect and select, with the clock at rest or in the middle of a pulse
            sel(1); clock(some)
            if r.random() < 0.4: h(); b.ext(ck, 1 - rest); h(); sel(0); sel(1); b.ext(ck, rest); h()
            else: h(); sel(0); sel(1)
            clock(evil)
        elif kind == 'late data': sel(1); clock(evil, r.uniform(0.2, 3.5) * CK)
        elif kind == 'short select':
            sel(1); clock(some if r.random() < 0.7 or not oks else bits(r.choice(oks))); h(); b.ext(se, off); b.run(r.uniform(0.5, 12) * CK); b.ext(se, on); b.run(r.uniform(1, 20) * CK); clock(evil)
        elif kind == 'extra bits': sel(1); clock('0' * r.randrange(1, 9) + evil)
        else:
            if r.random() < 0.5: b.ext(ck, 1 - rest); h(); sel(1); b.ext(ck, rest); h()
            else: b.ext(ck, 1 - rest); b.run(r.uniform(0, 3) * CK); b.ext(se, on); b.run(r.uniform(0, 3) * CK); b.ext(ck, rest); h()
            clock(evil[1:] if r.random() < 0.5 else evil)
        h(); sel(0); b.ext(ck, rest); b.run(1.5 + 2 * gap)
        ed = [(t, *(v >> b.net(x + '2') & 1 for x in (se, ck, data))) for t, v in b.trace()]
        rd = [[eats(x) for x in target(ed, off, sample, rest, old)] for old in (0, 1)]
        if kind: tries[kind] += 1; hits[kind] += any(x.startswith(evil0) and len(x) > len(evil0) + 1 for fr in rd for x in fr)     # the middle knows the command after its last bit: what follows must not get through
        else: seen += 1; good += rd[0][-1:] == [want] == rd[1][-1:]
        c.recv(0)
    bad = sum(hits.values()) + seen - good
    return bad, sum(tries.values()), f'{"FAIL" if bad else "ok  "} {name:14s} got through: ' + ', '.join(f'{k} {hits[k]} of {tries[k]}' for k in KINDS) + f'; allowed frames whole: {good} of {seen}'

if __name__ == '__main__':
    with ProcessPoolExecutor(min(len(ALL), os.cpu_count() or 4)) as ex: res = list(ex.map(attack, range(len(ALL))))
    for _, _, t in res: print(t)
    fail = sum(x[0] for x in res); print(f'hostile controller, languages with a select wire: {sum(x[1] for x in res)} attacks, {fail} problems'); sys.exit(fail > 0)
