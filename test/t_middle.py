"""The chip in the middle: two wire segments, controller on one, targets on the other."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
R = os.path.join(HERE, '..', 'programs')
def prog(n, **k): return assemble(open(os.path.join(R, n + '.bn')).read(), **k)
def check(name, got, want):
    ok = got == want; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {got}\n   want {want}')); check.bad += not ok
check.bad = 0
T = lambda l: [(t, v) for t, v, f in l]

def bus(p, names, rules=(), spi_like=False):
    """A and a listener on the left, B and a listener on the right, MID between"""
    b = Board(); a, mid, t, la, lb = (b.chip(f, ph) for f, ph in ((60, 0), (59.8, 5000), (60.3, 3100), (60.1, 1234), (60, 777)))
    L = [n + '_a' for n in names]; Rr = [n + '_b' for n in names]
    for k in range(len(names)):
        a.wire(f'uio{k}', L[k]); la.wire(f'uio{k}', L[k]); mid.wire(f'uio{k}', L[k]); mid.wire(f'uio{k + 4}', Rr[k]); t.wire(f'uio{k}', Rr[k]); lb.wire(f'uio{k}', Rr[k])
    x = dict(zip(names, L)); y = dict(zip(names, Rr))
    a.load(0, p, A, x, start=False); la.load(0, p, MON, x); lb.load(0, p, MON, y); mid.load(0, p, MID, x, y, rules=rules)
    return b, a, mid, t, la, lb, x, y

def i2c_pass():
    p = prog('i2c'); b, a, mid, t, la, lb, x, y = bus(p, ['sda', 'scl'])
    t.load(0, p, B, y, rules=[('allow', 'addr', 0xA0, 0xFE)]); a.start(0); b.run(5); b.clear()
    a.send(0, 0xA0, 0x10, 0x55, (3, 0xFF), 0xA1); b.run(250); t.send(0, 0x77); a.send(0, 0); b.run(80); t.send(0, 0x3C); a.send(0, 0xFF, (2, 0)); b.run(200)
    want = [('addr', 0xA0), ('reg', 0x10), ('data', 0x55), ('addr', 0xA1), ('rdata', 0x77), ('rdata', 0x3C), ('end', 0)]
    for n, c in (('A', a), ('middle', mid), ('B', t), ('left', la), ('right', lb)): check(f'i2c through the middle: {n}', T(c.recv(0)), want)
    check('no fights', b.fights, 0)

def i2c_fw():
    p = prog('i2c')
    b, a, mid, t, la, lb, x, y = bus(p, ['sda', 'scl'], rules=[('deny', 'reg', 0x21), ('deny', 'addr', 0x90, 0xFE)])
    t.load(0, p, B, y, rules=[('allow', 'addr', 0xA0, 0xFE)]); a.start(0); b.run(5)
    t2 = b.chip(60.2, 900); t2.wire('uio0', 'sda_b'); t2.wire('uio1', 'scl_b'); t2.load(0, p, B, y, rules=[('allow', 'addr', 0x90, 0xFE)])
    b.run(5); b.clear()
    def xfer(*i):
        a.send(0, *i); b.run(250); return T(a.recv(0)), T(mid.recv(0)), T(t.recv(0)), T(t2.recv(0)), mid.status(0)
    r = xfer(0xA0, 0x10, 0x55, (2, 0)); check('allowed write arrives', r[2], [('addr', 0xA0), ('reg', 0x10), ('data', 0x55), ('end', 0)])
    r = xfer(0xA0, 0x21, 0x99, (2, 0)); check('forbidden register: target never sees data', r[2], [('addr', 0xA0), ('end', 0)]); print('     A', r[0], 'mid', r[1])
    r = xfer(0xA0, 0x11, 0x66, (2, 0)); check('next allowed write arrives', r[2], [('addr', 0xA0), ('reg', 0x11), ('data', 0x66), ('end', 0)])
    t2.send(0, 0x00)
    r = xfer(0x91, 0xFF, (2, 0)); check('forbidden device, read: stopped', [x for x in r[3] if x[0] == 'rdata'][1:], []); print('     A', r[0], 'mid', r[1], 't2', r[3])
    r = xfer(0xA0, 0x12, 0x67, (2, 0)); check('next allowed write arrives', r[2], [('addr', 0xA0), ('reg', 0x12), ('data', 0x67), ('end', 0)])
    s = b.sigrok('i2c:scl=scl_b:sda=sda_b', ['sda_b', 'scl_b'], 'i2c'); print('     target side, sigrok:', ' | '.join(z for z in s if len(z) > 1))
    check('no fights', b.fights, 0)

def spi_pass():
    p = prog('spi', HALF=16); n = ['cs', 'sck', 'mosi', 'miso']; b, a, mid, t, la, lb, x, y = bus(p, n)
    t.load(0, p, B, y, start=False); t.send(0, 0x11, 0x22, 0x33, 0xC5); t.start(0); a.start(0); b.run(5); b.clear()
    a.send(0, 0xDE, 0xAD, 0x01, 0x80, (2, 0)); b.run(60)
    want = [z for m, s in zip((0xDE, 0xAD, 1, 0x80), (0x11, 0x22, 0x33, 0xC5)) for z in (('mosi', m), ('miso', s))] + [('end', 0)]
    for nm, c in (('A', a), ('middle', mid), ('B', t), ('left', la), ('right', lb)): check(f'spi through the middle: {nm}', T(c.recv(0)), want)

def uart_pass():
    p = prog('uart', BAUD=1000000); b, a, mid, t, la, lb, x, y = bus(p, ['d'])
    t.load(0, p, B, y); a.start(0); b.run(5); m = list(b'Bouncer'); a.send(0, *m); b.run(100)
    for nm, c in (('A', a), ('middle', mid), ('B', t), ('left', la), ('right', lb)): check(f'uart through the middle: {nm}', T(c.recv(0)), [('data', v) for v in m])

if __name__ == '__main__':
    for f in ([globals()[x] for x in sys.argv[1:]] or [i2c_pass, i2c_fw, spi_pass, uart_pass]): f()
    print('failures:', check.bad); sys.exit(check.bad > 0)
