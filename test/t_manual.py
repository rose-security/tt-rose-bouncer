"""docs/PROGRAMMING.md: every example assembles, and the worked example runs as it is printed there: five chips, all four roles, the same drawing.
python3 test/t_manual.py [-p]     -p: print the drawing     SPDX-License-Identifier: Apache-2.0"""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
text = open(os.path.join(HERE, '..', 'docs', 'PROGRAMMING.md')).read(); bad = 0
def check(name, got, want):
    global bad; ok = got == want; bad += not ok; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {got}\n   want {want}'))
def draw(b, nets, us, width):
    """one character per `us` microseconds"""
    rows = {n: '' for n in nets}
    for _ in range(width):
        b.run(us)
        for n in nets: rows[n] += '‾' if b[n] else '_'
    return '\n'.join(f'{n:4s}{r}' for n, r in rows.items())

ex = re.findall(r'```asm\n(.*?)```', text, re.S)
for i, t in enumerate(ex):
    try: p = assemble(t); r = 'ok'
    except Exception as e: r = str(e)
    check(f'example {i + 1} assembles ({len(p.words)} words)', r, 'ok')
p = next(assemble(t) for t in ex if '.name Sensor' in t)

# the Manchester example: three chips
q = next(assemble(t) for t in ex if 'Manchester' in t); b = Board(); c = [b.chip(m, ph) for m, ph in ((60, 0), (60.2, 3100), (59.8, 7900))]; b.pulldown('d')
for x, r in zip(c, (A, B, MON)): x.wire('uio0', 'd')
for x, r in list(zip(c, (A, B, MON)))[::-1]: x.load(0, q, r, {'d': 'd'})
c[0].send(0, 0x00, 0xA7, 0xFF); b.run(500); check('Manchester example', [[v for t, v, f in x.recv(0)] for x in c], [[0, 0xA7, 0xFF]] * 3)

# the parity example: even, odd, and two sides that do not agree
t = next(t for t in ex if '.param ODD' in t); data = [0x00, 0x01, 0xA7, 0xFF, 0x55]
for a_, b_ in ((0, 0), (1, 1), (0, 1)):
    b = Board(); c = [b.chip(m, ph) for m, ph in ((60, 0), (60.2, 3100), (59.8, 7900))]
    for x, r, o in list(zip(c, (A, B, MON), (a_, b_, b_)))[::-1]: x.wire('uio0', 'd'); x.load(0, assemble(t, ODD=o), r, {'d': 'd'})
    c[0].send(0, *data); b.run(700); good = [('data', v) for v in data]; got = [[(t_, v) for t_, v, f in x.recv(0)] for x in c]
    check(f'parity example, ODD={a_} to ODD={b_}', (got[0], [[k for k, v in g] for g in got[1:]]), (good, [['data'] * 5 if a_ == b_ else ['data', 'wrong'] * 5] * 2))
    if a_ == b_: check('   the bytes', got[1:], [good] * 2)

# the test entry, with the program from this page
import run, tempfile, shutil
code = re.findall(r'```python\n(.*?)```', text, re.S); d = tempfile.mkdtemp(); open(d + '/sensor.bn', 'w').write(next(t for t in ex if '.name Sensor' in t)); run.PDIR = d; all_ = []
exec(next(t for t in code if t.startswith('L(')), dict(L=lambda name, prog, us, want, a=(), b=(), **k: all_.append(dict(name=name, prog=prog, us=us, want=want, a=a, b=b, **k))))
for m in (False, True): check(f'the test entry, {"with a middle" if m else "one bus"}', run.play(all_[0], m)['err'], [])
shutil.rmtree(d)

# the bridge, with the host library
sys.path.insert(0, os.path.join(HERE, '..', 'host')); import bouncer
def program(n, **k): p = assemble(open(os.path.join(HERE, '..', 'programs', n + '.bn')).read(), **k); return dict(words=p.words, pins=p.pins, idle=p.idle, tags=p.tags)
b = Board(); m, l = b.chip(60, 0), b.chip(60.2, 3000)
for i, n in enumerate(('slow', 'fast')): m.wire(f'uio{i}', n); l.wire(f'uio{i}', n)
exec(next(t for t in code if 'chain=True' in t), dict(chip=bouncer.Bouncer(m.spi), program=program)); pc = bouncer.Bouncer(l.spi)
pc.load(0, program('uart', BAUD=115200), 'A', {'d': 0}); pc.load(1, program('uart', BAUD=1000000), 'B', {'d': 1}); pc.start(0, 1); b.run(100); pc.receive(1); pc.send(0, b'bridge'); b.run(700)
check('the bridge', bytes(v for t, v, f in pc.receive(1)), b'bridge')

for middle in (False, True):
    b = Board(); c = [b.chip(m, ph) for m, ph in ((60, 0), (60.2, 3100), (59.8, 7900), (60.1, 1234), (60, 5000))][:5 if middle else 3]; left, right = ({n: n + s for n in p.pins} for s in ('', '2' if middle else ''))
    b.pulldown('clk', *(['clk2'] if middle else [])); b.rise(300, left['dat'], right['dat'])
    for i, (x, y, role) in enumerate(((left, None, A), (right, None, B), (right, None, MON), (left, None, MON), (left, right, MID))):
        if i >= len(c): break
        for k, n in enumerate(p.pins):
            c[i].wire(f'uio{k}', x[n])
            if y: c[i].wire(f'uio{k + 4}', y[n])
    for i in range(len(c) - 1, -1, -1): c[i].load(0, p, (A, B, MON, MON, MID)[i], left if i in (0, 3, 4) else right, right if i == 4 else None, rules=[('deny', 'ask', 0x99)] if i == 4 else ())
    b.run(20); c[1].send(0, 0x17, 0x2A); b.clear(); c[0].stop(0); c[0].send(0, 0x05); c[0].start(0); d = draw(b, ('clk', 'dat'), 2.5, 76); b.run(100)
    if not middle:
        if '-p' in sys.argv: print(d)
        check('the drawing in the manual', d in text, True)
    c[0].send(0, 0x5B); b.run(300); want = [('ask', 0x05, ''), ('answer', 0x17, ''), ('ask', 0x5B, ''), ('answer', 0x2A, '')]
    for i, n in enumerate(('A', 'B', 'listener', 'listener on the left', 'middle')[:len(c)]): check(f'{"middle" if middle else "one bus"}: {n}', c[i].recv(0), want)
    if middle:                                                 # the rule cuts the wire after the question: A reads only ones, the target gives up and is ready for the next one
        c[1].send(0, 0x77); c[0].send(0, 0x99); b.run(400); check('a forbidden question gets no answer', c[0].recv(0), [('ask', 0x99, ''), ('answer', 0xFF, '')])
        check('  the middle reports it, marked', c[4].recv(0)[0], ('ask', 0x99, 'x')); c[1].recv(0)
        c[1].send(0, 0x31); c[0].send(0, 0x06); b.run(300); check('  the next question works again', (c[0].recv(0), c[1].recv(0)), ([('ask', 6, ''), ('answer', 0x31, '')],) * 2)
    check('  no two chips against each other', b.fights, 0)
print(f'manual: {bad} problems'); sys.exit(bad > 0)
