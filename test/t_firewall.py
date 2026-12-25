"""The I2C firewall, judged on the target's wires by a strict reader of its own (sigrok's I2C decoder does not see a STOP in the middle of a byte).
SPDX-License-Identifier: Apache-2.0"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
import t_middle as M
from board import *
bad = 0
def check(name, got, want):
    global bad
    ok = got == want; bad += not ok; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {str(got)[:500]}\n   want {str(want)[:500]}'))

def read(b, sda, scl):
    """-> list of transfers; a transfer is a list of 'S', 'P' and strings of bits between them. Also the shortest times seen."""
    out = []; cur = None; d = c = 1; tl = th = ts = None; low = high = hold = setup = 1e9
    for t, v in b.trace():
        nd, nc = v >> b.net(sda) & 1, v >> b.net(scl) & 1; t /= 1000
        if nc and c and nd != d:
            if not nd:
                if cur is None: cur = []
                elif th is not None: setup = min(setup, t - th)
                cur.append('S'); ts = t
            elif cur is not None: setup = min(setup, t - th) if th else setup; cur.append('P'); out.append(cur); cur = None
        if nc and not c:
            if tl: low = min(low, t - tl)
            th = t
            if cur is not None:
                if cur[-1] in 'SP': cur.append('')
                cur[-1] += str(nd)
        if c and not nc:
            if th: high = min(high, t - th)
            if ts and cur and cur[-1] == 'S': hold = min(hold, t - ts)
            tl = t
        d, c = nd, nc
    if cur: out.append(cur)
    # the clock pulse that belongs to a STOP or a repeated START is not a data bit
    for x in out:
        for i in range(len(x) - 1):
            if x[i] not in ('S', 'P') and x[i + 1] in ('S', 'P'): x[i] = x[i]
    return out, dict(low=low, high=high, hold=hold, setup=setup)

def norm(tr):
    """bytes with acknowledge; what is left over at the end of a piece stays as bits"""
    r = []
    for x in tr:
        if x in ('S', 'P'): r.append(x); continue
        while len(x) >= 9: r.append((int(x[:8], 2), int(x[8]))); x = x[9:]
        r.append(x)
    return r

def run(seed, n=60):
    r = random.Random(seed); p = M.prog('i2c'); err = []; stopped = 0
    dreg = [(r.randrange(256), r.choice([0xFF, 0xFF, 0xF8, 0x0F])) for _ in range(2)]; daddr = 0x90
    b, a, mid, t, la, lb, x, y = M.bus(p, ['sda', 'scl'], rules=[('deny', 'reg', *dreg[0]), ('deny', 'reg', *dreg[1]), ('deny', 'addr', daddr, 0xFE)])
    b.rise(250, 'sda_a', 'scl_a', 'sda_b', 'scl_b'); t.load(0, p, B, y, rules=[('allow', 'addr', 0xA0, 0xFE)]); t.start(0); a.start(0); b.run(20)
    for k in range(n):
        b.clear(); adr = r.choice([0xA0, 0xA0, 0xA0, daddr]); reg = r.choice([r.randrange(256), *((v & m) | (r.randrange(256) & ~m & 255) for v, m in dreg)]); data = [r.randrange(256) for _ in range(r.randrange(1, 5))]
        no = adr == daddr or any(reg & m == v & m for v, m in dreg); byte = adr if adr == daddr else reg; stopped += no
        a.send(0, adr, reg, *data, (2, 0)); b.run(60 + 28 * (len(data) + 2)); mid.recv(0); a.recv(0); t.recv(0)
        L, _ = read(b, 'sda_a', 'scl_a'); R, tm = read(b, 'sda_b', 'scl_b'); L, R = [norm(z) for z in L], [norm(z) for z in R]
        if not no: want = [['S', (adr, 0), (reg, 0), *((d, 0) for d in data), '0', 'P']]
        else:
            seven = f'{byte:08b}'[:7]; want = [['S', *([] if adr == daddr else [(adr, 0)]), seven + '0', 'P']] if byte & 1 else [['S', *([] if adr == daddr else [(adr, 0)]), seven + '1', 'S', '0', 'P']]
        if R != want: err.append((k, hex(adr), hex(reg), R, want))
        if tm['low'] < 1300 or tm['high'] < 600 or tm['hold'] < 600 or tm['setup'] < 600: err.append((k, 'too fast for 400 kHz parts', tm))
    check(f'seed {seed}: {n} transfers, {stopped} forbidden; the target never sees a forbidden byte, allowed ones arrive bit for bit', err[:3], [])
    check('  no wire fights', b.fights, 0)

def reads(seed, n=60):
    """bytes from the target: after a forbidden one the controller gets nothing more, and the target's transfer ends with "no acknowledge" and a STOP"""
    r = random.Random(seed); p = M.prog('i2c'); err = []; stopped = 0; bans = [(r.randrange(256), r.choice([0xFF, 0xF8, 0x3C])) for _ in range(2)]
    b, a, mid, t, la, lb, x, y = M.bus(p, ['sda', 'scl'], rules=[('deny', 'rdata', *z) for z in bans])
    b.rise(250, 'sda_a', 'scl_a', 'sda_b', 'scl_b'); t.load(0, p, B, y, rules=[('allow', 'addr', 0xA0, 0xFE)]); t.start(0); a.start(0); b.run(20)
    for k in range(n):
        b.clear(); data = [r.choice([r.randrange(256), *((v & m) | (r.randrange(256) & ~m & 255) for v, m in bans)]) for _ in range(r.randrange(1, 5))]
        no = next((i for i, d in enumerate(data) if any(d & m == v & m for v, m in bans)), None); stopped += no is not None
        t.send(0, *data); a.send(0, 0xA1, *[0] * (len(data) - 1), 0xFF, (2, 0)); b.run(60 + 28 * (len(data) + 2)); mid.recv(0); a.recv(0); t.recv(0); t.write(1, 7, 0)      # what the target has not sent any more
        L, _ = read(b, 'sda_a', 'scl_a'); R, tm = read(b, 'sda_b', 'scl_b'); L, R = [norm(z) for z in L], [norm(z) for z in R]
        full = ['S', (0xA1, 0), *((d, int(i == len(data) - 1)) for i, d in enumerate(data)), '0', 'P']
        if no is None: w = l = full
        else: w = ['S', (0xA1, 0), *((d, 0) for d in data[:no]), (data[no], 1), '0', 'P']; l = [*full[:3 + no], *((255, int(i == len(data) - 1)) for i in range(no + 1, len(data))), '0', 'P']
        if R != [w]: err.append((k, [hex(d) for d in data], no, 'target', R, [w]))
        if L != [l]: err.append((k, [hex(d) for d in data], no, 'controller', L, [l]))
        if tm['low'] < 1300 or tm['high'] < 600 or tm['hold'] < 600 or tm['setup'] < 600: err.append((k, 'too fast for 400 kHz parts', tm))
    check(f'seed {seed}: {n} reads, {stopped} with a forbidden byte; nothing after it arrives, and the target is free again', err[:3], [])
    check('  no wire fights', b.fights, 0)

if __name__ == '__main__':
    for s in range(1, 1 + int(sys.argv[1]) if len(sys.argv) > 1 else 7): run(s); reads(s)
    print(f'failures: {bad}'); sys.exit(bad > 0)
