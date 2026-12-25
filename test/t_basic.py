"""UART, SPI, I2C between complete chips with unrelated clocks. Every wire trace is also read by sigrok."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
R = os.path.join(HERE, '..', 'programs')
def prog(n, **k): return assemble(open(os.path.join(R, n + '.bn')).read(), **k)
def check(name, got, want):
    ok = got == want; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {got}\n   want {want}')); check.bad += not ok
check.bad = 0

def uart():
    b = Board(); c = [b.chip(60, 0), b.chip(60.4, 3100), b.chip(59.7, 7900)]
    p = prog('uart', BAUD=1000000)
    for i, r in enumerate((A, B, MON)):
        c[i].wire('uio0', 'd'); c[i].load(0, p, r, {'d': 'd'})
    b.run(5); b.clear(); msg = list(b'Hello, chip \x00\xff')
    c[0].send(0, *msg); got = [[], [], []]
    for _ in range(9):
        b.run(20)
        for i in range(3): got[i] += c[i].recv(0)
    want = [('data', x, '') for x in msg]
    for i, n in enumerate(('A', 'B', 'listener')): check(f'uart {n}', got[i], want)
    s = b.sigrok('uart:rx=d:baudrate=1000000', ['d'], 'uart=rx-data'); check('uart sigrok', [int(x, 16) for x in s], msg)
    assert b.fights == 0

def spi():
    b = Board(); c = [b.chip(60, 0), b.chip(60.4, 3100), b.chip(59.7, 7900)]
    p = prog('spi', HALF=9); n = ['cs', 'sck', 'mosi', 'miso']
    for i, r in enumerate((A, B, MON)):
        for k, x in enumerate(n): c[i].wire(f'uio{k}', x)
        c[i].load(0, p, r, {x: x for x in n}, start=False)
    c[1].send(0, 0x11, 0x22, 0x33, 0xC5)
    for i in (1, 2, 0): c[i].start(0)
    b.run(5); b.clear()
    c[0].send(0, 0xDE, 0xAD, 0x01, 0x80, (2, 0)); b.run(40)
    want = [x for m, s in zip((0xDE, 0xAD, 1, 0x80), (0x11, 0x22, 0x33, 0xC5)) for x in (('mosi', m, ''), ('miso', s, ''))] + [('end', 0, '')]
    for i, nm in enumerate(('A', 'B', 'listener')): check(f'spi {nm}', c[i].recv(0), want)
    s = b.sigrok('spi:clk=sck:mosi=mosi:miso=miso:cs=cs', n, 'spi=mosi-data'); check('spi sigrok mosi', [int(x, 16) for x in s], [0xDE, 0xAD, 1, 0x80])
    s = b.sigrok('spi:clk=sck:mosi=mosi:miso=miso:cs=cs', n, 'spi=miso-data'); check('spi sigrok miso', [int(x, 16) for x in s], [0x11, 0x22, 0x33, 0xC5])
    assert b.fights == 0

def i2c():
    b = Board(); c = [b.chip(60, 0), b.chip(60.4, 3100), b.chip(59.7, 7900), b.chip(60.1, 1234)]
    p = prog('i2c'); n = ['sda', 'scl']
    rl = [(), [('allow', 'addr', 0xA0, 0xFE)], (), [('allow', 'addr', 0x90, 0xFE)]]
    for i, r in enumerate((A, B, MON, B)):
        for k, x in enumerate(n): c[i].wire(f'uio{k}', x)
        c[i].load(0, p, r, {x: x for x in n}, rules=rl[i])
    b.run(5); b.clear()
    c[0].send(0, 0xA0, 0x10, 0x55, (3, 0xFF), 0xA1)
    b.run(200); c[1].send(0, 0x77); c[0].send(0, 0x00); b.run(60); c[1].send(0, 0x3C); c[0].send(0, 0xFF, (2, 0)); b.run(200)
    want = [('addr', 0xA0, ''), ('reg', 0x10, ''), ('data', 0x55, ''), ('addr', 0xA1, ''), ('rdata', 0x77, ''), ('rdata', 0x3C, ''), ('end', 0, '')]
    for i, nm in enumerate(('A', 'B', 'listener')): check(f'i2c {nm}', c[i].recv(0), want)
    check('i2c other target', [(t, v) for t, v, f in c[3].recv(0)], [(t, v) for t, v, f in want])
    s = b.sigrok('i2c:scl=scl:sda=sda', n, 'i2c'); print('     sigrok:', ' | '.join(s))
    assert b.fights == 0
for f in ([globals()[x] for x in sys.argv[1:]] or [uart, spi, i2c]): f()
print('failures:', check.bad); sys.exit(check.bad > 0)
