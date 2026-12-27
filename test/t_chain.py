"""Chained cores: what one core hears, the next core says. The host loads the programs and then does nothing.   SPDX-License-Identifier: Apache-2.0"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
R = os.path.join(HERE, '..', 'programs')
def prog(n, **k): return assemble(open(os.path.join(R, n + '.bn')).read(), **k)
def check(name, got, want):
    ok = got == want; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {got}\n   want {want}')); check.bad += not ok
check.bad = 0
V = lambda l: [v for t, v, f in l if t == 'data']

def bridge():
    """One chip between two serial lines with different speeds, both directions at the same time. Two more chips are the two ends."""
    slow, fast = prog('uart', BAUD=115200), prog('uart', BAUD=1000000, PARITY=1); b = Board(); m, l, r = b.chip(60, 0), b.chip(59.8, 3000), b.chip(60.3, 7000)
    for i, n in enumerate(('s_rx', 's_tx', 'f_rx', 'f_tx')): m.wire(f'uio{i}', n)
    for i, n in enumerate(('s_tx', 's_rx')): l.wire(f'uio{i}', n)
    for i, n in enumerate(('f_tx', 'f_rx')): r.wire(f'uio{i}', n)
    m.load(0, slow, B, {'d': 's_rx'}, chain=True); m.load(1, fast, A, {'d': 'f_tx'}, tags=0); m.load(2, fast, B, {'d': 'f_rx'}, chain=True); m.load(3, slow, A, {'d': 's_tx'}, tags=0)       # tags=0: a sender would report what it said
    for c, p, tx, rx in ((l, slow, 's_rx', 's_tx'), (r, fast, 'f_rx', 'f_tx')): c.load(0, p, A, {'d': tx}); c.load(1, p, B, {'d': rx})
    b.run(100); b.clear(); up, down = list(b'slow in, fast out\x00\xff'), list(b'and back'); got = [[], []]
    l.send(0, *up[:8]); r.send(0, *down)
    for i in range(30):
        b.run(90); got[0] += V(r.recv(1)); got[1] += V(l.recv(1))
        if i >= 2 and up[8 + i - 2:]: l.send(0, up[8 + i - 2])
    check('serial bridge, 115200 to 1000000 with parity', got[0], up); check('serial bridge, back', got[1], down)
    check('  the wire, read by sigrok', [int(x, 16) for x in b.sigrok('uart:rx=f_tx:baudrate=1000000:parity=even', ['f_tx'], 'uart=rx-data')], up)
    check('  nothing for the host', [m.recv(i) for i in range(4)], [[]] * 4)
    # too fast for the slow side: eight wait, the rest is lost, and the chip says so
    r.send(0, *range(8)); b.run(30); r.send(0, *range(8, 24)); b.run(3000); g = V(l.recv(1)); s = m.status(2)
    check('  too much at once: order kept, loss reported', (g[:8], g == sorted(g), len(g) < 24, s['ovf']), (list(range(8)), True, True, 1))

def sniffer():
    """core 0 listens to an I2C bus, core 1 repeats every byte as text on a serial line; an address that breaks a rule stays with the host"""
    i2c, uart = prog('i2c'), prog('uart', BAUD=2000000); b = Board(); m, a, t, pc = b.chip(60, 0), b.chip(60.2, 3000), b.chip(59.7, 9000), b.chip(60, 500)
    for c in (m, a, t): c.wire('uio0', 'sda'); c.wire('uio1', 'scl')
    m.wire('uio2', 'tx'); pc.wire('uio0', 'tx'); x = {'sda': 'sda', 'scl': 'scl'}
    m.load(0, i2c, MON, x, chain=True, tags=sum(1 << i2c.tags[n] for n in ('addr', 'reg', 'data', 'rdata')), rules=[('deny', 'reg', 0x66)]); m.load(1, uart, A, {'d': 'tx'})
    a.load(0, i2c, A, x); t.load(0, i2c, B, x, rules=[('allow', 'addr', 0xA0, 0xFE)]); pc.load(0, uart, B, {'d': 'tx'}); b.run(20)
    a.send(0, 0xA0, 0x10, 0x55, 0x56, (2, 0)); b.run(200); a.send(0, 0xA0, 0x66, (2, 0)); b.run(200)
    check('I2C listener that reports over UART', V(pc.recv(0)), [0xA0, 0x10, 0x55, 0x56, 0xA0])
    check('  the forbidden register is not passed on, the core is marked', m.status(0)['alert'] | m.status(0)['blocked'], 1)

def leds():
    """UART in, LED strip out. A pause of 50 us shows the colours, so the bytes must follow each other faster than that."""
    u, w = prog('uart', BAUD=500000), prog('pulse_bits'); b = Board(); m, a = b.chip(60, 0), b.chip(60.2, 3000); b.pulldown('led')
    m.wire('uio0', 'rx'); m.wire('uio1', 'led'); a.wire('uio0', 'rx'); m.load(0, u, B, {'d': 'rx'}, chain=True); m.load(1, w, A, {'d': 'led'}); a.load(0, u, A, {'d': 'rx'})
    b.run(400); b.clear(); a.send(0, 0x12, 0x80, 0xFF); b.run(300); check('UART to LED strip', b.sigrok('rgb_led_ws281x:din=led', ['led'], 'rgb_led_ws281x=rgb'), ['#8012ff'])

def four():
    """One chip speaks UART, SPI, I2C and 1-Wire at the same time, one language per core. A second chip answers in all four. Eight wires."""
    b = Board(); a, t = b.chip(60, 0), b.chip(59.7, 3000); n = ('d', 'cs', 'sck', 'mosi', 'miso', 'sda', 'scl', 'dq'); w = {x: x for x in n}
    for i, x in enumerate(n): a.wire(f'uio{i}', x); t.wire(f'uio{i}', x)
    b.rise(300, 'sda', 'scl'); b.rise(1000, 'dq'); m = list(b'at once!'); out, back = [0xDE, 0xAD, 0x01, 0x80], [0x11, 0x22, 0x33, 0xC5]
    P = [(prog('uart'), 'd'), (prog('spi', HALF=240), 'cs sck mosi miso'), (prog('i2c'), 'sda scl'), (prog('onewire'), 'dq')]
    for i, (p, x) in enumerate(P):
        x = {k: w[k] for k in x.split()}; a.load(i, p, A, x, start=False); t.load(i, p, B, x, start=False, rules=[('allow', 'addr', 0xA0, 0xFE)] if i == 2 else ())
    t.send(1, *back); t.send(2, 0x77, 0x2C); t.start(0, 1, 2, 3); b.run(20); b.clear()
    for i, x in enumerate((m, out + [(2, 0)], [0xA0, 0x10, 0x55, (3, 0xFF), 0xA1, 0x00, 0xFF, (2, 0)], [(1, 0), 0xCC, 0xBE])): a.send(i, *x)
    a.start(0, 1, 2, 3); b.run(3500); e = {x: [z[0] / 1000 for z in b.edges(x)][1:] for x in ('d', 'sck', 'scl', 'dq')}; both = min(x[-1] for x in e.values()) - max(x[0] for x in e.values())
    G = lambda c, i: [(x, v) for x, v, f in c.recv(i)]; spi = [z for x, y in zip(out, back) for z in (('mosi', x), ('miso', y))] + [('end', 0)]
    i2c = [('addr', 0xA0), ('reg', 0x10), ('data', 0x55), ('addr', 0xA1), ('rdata', 0x77), ('rdata', 0x2C), ('end', 0)]; one = [('reset', 1), ('byte', 0xCC), ('byte', 0xBE)]
    for i, (x, want) in enumerate((('UART', [('data', v) for v in m]), ('SPI', spi), ('I2C', i2c), ('1-Wire', one))):
        check(f'four languages at once, {x}: sender', G(a, i), want); check(f'four languages at once, {x}: other chip', G(t, i), want)
    print(f'     all four wires busy together for {both:.0f} us'); check('  really at the same time, nobody drives against the other', (both > 100, b.fights), (True, 0))

if __name__ == '__main__':
    for f in ([globals()[x] for x in sys.argv[1:]] or [bridge, sniffer, leds, four]): f()
    print(f'failures: {check.bad}'); sys.exit(check.bad > 0)
