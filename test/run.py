"""Runs every language in test/languages.py on two boards made of complete chips with unrelated clocks:
  1. one bus: party A, party B, a listener
  2. two bus halves: A + listener | our chip in the middle | B + listener
All chips must report exactly the same records. Where sigrok has a decoder, it must read the wires the same way.
usage: run.py [name ...] [-v] [-c]     -c: list the program lines that no test has run     SPDX-License-Identifier: Apache-2.0"""
import os, sys, time, json, random, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
from concurrent.futures import ProcessPoolExecutor
PDIR = os.path.join(HERE, '..', 'programs')

def prog(n, **k):
    if 'MHZ' in os.environ: k['CLK'] = int(os.environ['MHZ']) * 1_000_000
    return assemble(open(os.path.join(PDIR, n + '.bn')).read(), **k)

def both(L, i, role, got):
    """what chip i has reported and what it should have reported, in the same form"""
    if i in L.get('quiet', ()): return [], []                  # this role reports nothing in this language
    g = [(t, v) for t, v, f in got if t not in L.get('ignore', ())]
    for t, (div, off) in L.get('norm', {}).items(): g = [(a, round(v / div) + off if a == t else v) for a, v in g]   # measured times: allow for jitter
    al = L.get('alias', {}) if role == MON else {}             # a listener cannot tell the sides apart
    return g, [(al.get(x[0], x[0]), x[1]) for x in L['want'] if x[0] not in L.get('mute', {}).get(role, ())]          # this chip does not report its own bytes

def after_noise(L, b, c, roles, p, talk, noise):
    """a damaged transfer, a pause, the same transfer without damage. -> which chips are right: at once, after one more transfer, after the host has started the cores again"""
    right_ = lambda got: [g == w for g, w in (both(L, i, roles[i][0], x) for i, x in enumerate(got))]
    talk(True, noise); out = []
    for step in ('at once', 'second try', 'cores started again'):
        b.run(max(L['us'], 200))
        for ch in c:
            if step[0] == 'c': ch.stop(0)
            b.drop(ch); ch.write(1, 7, 0); ch.write(1, 6, 0)   # the host throws away what the damaged transfer has left behind
        if step[0] == 'c': b.run(5)
        ok = right_(talk(step[0] == 'c')[0]); out.append(ok)
        if all(ok): break
    return dict(err=[], tries=out, cov={}, cycles=b.cycles, words=0, sigrok=False)

def after_block(L, b, c, roles, p, talk, deny):
    """the middle forbids one record. -> what came through on both sides, and is everybody right again when the rule is gone?"""
    c[4].rules(0, [('deny', deny[0], deny[1], 0xFF)]); got, _ = talk(True); fights = b.fights
    r = dict(right=both(L, 2, MON, got[2]), left=both(L, 3, MON, got[3]), B=both(L, 1, B, got[1]), marks=[(t_, v, f) for t_, v, f in got[4]], fights=fights)
    b.run(max(L['us'], 200)); c[4].rules(0, []); again = []
    for k in range(3):                                         # the third time the host starts the cores again
        for ch in c:
            if k == 2: ch.stop(0)
            b.drop(ch); ch.write(1, 7, 0); ch.write(1, 6, 0)
        if k == 2: b.run(5)
        got, _ = talk(k == 2); again.append([g == w for g, w in (both(L, i, roles[i][0], x) for i, x in enumerate(got))]); b.run(max(L['us'], 200))
        if all(again[-1]): break
    return dict(err=[], cov={}, cycles=b.cycles, words=0, sigrok=False, again=len(again) if all(again[-1]) else 9, **r)

def clock(name):
    """The lowest chip clock in MHz at which this setup still works without noise, for noise.py and block.py: slow languages do not need 60 million steps per second.
    The simulated host is slower too, so a setup that cannot be repeated at a low clock may only have a host that is late: then 60 MHz decides."""
    import languages; L = next(x for x in languages.ALL if x['name'] == name); mid = not L.get('nomiddle'); low = None
    if '.need CLK' in open(os.path.join(PDIR, L['prog'] + '.bn')).read(): return 60
    for m in (6, 12, 24):
        if L['us'] * m < 20000: continue                       # short enough already
        try:
            if at(m, L, mid)['err']: continue
            if all(at(m, L, mid, [])['tries'][0]): return m
            low = low or m
        except Exception: pass
    return 60 if low is None or all(at(60, L, mid, [])['tries'][0]) else low

def at(mhz, *a, **k):
    if mhz != 60: os.environ['MHZ'] = str(mhz)             # 60 is what the tests use anyway, and a program with .need CLK brings its own clock
    try: return play(*a, **k)
    finally: os.environ.pop('MHZ', None)

def play(L, middle, noise=None, deny=None, xcvr=None):
    """-> dict(ok, errors, sigrok, records). noise: a list of (time in us, wire number, length in us); then it says how the chips get over it (see test/noise.py).
    xcvr: every chip sits behind a transceiver with separate wires for sending (uo) and receiving (ui) and this delay in ns (see test/t_xcvr.py)"""
    p = prog(L['prog'], **L.get('params', {})); names = p.pins; b = Board(); err = []
    f = int(os.environ.get('MHZ', 60)) / 60                    # MHZ=80: the same tests with all chips at 80 MHz
    mhz = [m * f for m in L.get('mhz', (60, 60.3, 59.7, 60.1, 60))]; ph = (0, 3100, 7900, 1234, 5000)
    if 'SEED' in os.environ:                                  # SEED=7: other power-up values, clock phases and clock errors (0.5 % each way)
        r = random.Random(f"{os.environ['SEED']} {L['name']} {middle}"); seed(r.randrange(1 << 30)); ph = [r.randrange(16000) for _ in ph]
        if 'mhz' not in L: mhz = [60 * f * r.uniform(0.995, 1.005) for _ in mhz]
        b = Board()
    c = [b.chip(m, f) for m, f in zip(mhz, ph)][:5 if middle else 3]
    pads = L.get('pads', {})
    left = {n: n + ('_a' if middle else '') for n in names}; right = {n: n + ('_b' if middle else '') for n in names}
    down = set(L.get('down', ()))
    if 'REST' in os.environ: down ^= {n for n in names if n not in L.get('rise', {})}     # REST=1: every wire without a pull-up rests at the other level
    if deny is not None: down = {n for k, n in enumerate(names) if not p.idle >> k & 1 and n not in L.get('rise', {})}       # a middle that cuts the wires lets go of them: they need resistors to their resting level
    for n in down: b.pulldown(left[n]); b.pulldown(right[n])
    for n, ns in L.get('rise', {}).items(): b.rise(ns, left[n], right[n])
    # chips: 0 = A (left), 1 = B (right), 2 = listener (right), 3 = listener (left), 4 = middle
    sides = [dict(left), dict(right), dict(right), dict(left), dict(left)]; far = dict(right)            # which net a chip uses for a program pin
    if xcvr is not None:
        for ch in c: ch.write(2, 3, 2)                         # the flash gate gives its pins to the cores
        def link(i, pin, bus): c[i].wire(f'uo{pin}', f'tx{i}{pin}'); c[i].wire(f'ui{pin}', f'rx{i}{pin}'); b.xcvr(f'tx{i}{pin}', bus, f'rx{i}{pin}', xcvr); return f'rx{i}{pin}'
        for k, n in enumerate(names):
            for i in range(len(c)): sides[i][n] = link(i, 3 + k, (right if i in (1, 2) else left)[n])
            if middle: far[n] = link(4, 3 + len(names) + k, right[n])
    for k, n in enumerate(names if xcvr is None else ()):
        for i, side in ((0, left), (1, right), (2, right), (3, left)):
            if i < len(c): c[i].wire(f'uio{k}', side[n])
        if middle: c[4].wire(f'uio{k}', left[n]); c[4].wire(f'uio{k + 4}', right[n])
    q = prog(L['prog'], **{**L.get('params', {}), **L['pparams']}) if 'pparams' in L else p
    roles = [(A, sides[0], None), (B, sides[1], None), (MON, sides[2], None), (MON, sides[3], None), (MID, sides[4], far)]
    rl = L.get('rules', {})
    for i, ch in enumerate(c):
        r, x, y = roles[i]; tg = 0xFFFF & ~sum(1 << p.tags[t] for t in L.get('mute', {}).get(r, ()))
        ch.load(0, q if r != A else p, r, x, y, tags=tg, rules=rl.get(r, ()), start=False)
    b.run(1)
    def talk(first, spikes=()):
        """everybody sends what the setup says -> what every chip has reported"""
        qa, qb = list(L.get('a', ())), list(L.get('b', ()))
        late = list(L['bdelay']) if L.get('bdelay') else None     # B gets these bytes only after it has reported that many records
        n = min([8] + [i for i, x in enumerate(qa) if isinstance(x, float)]); c[1].send(0, *qb[:8]); qb = qb[8:]; c[0].send(0, *qa[:n]); qa = qa[n:]
        if first:
            for i in range(len(c) - 1, -1, -1): c[i].start(0)
        b.clear(); got = [[] for _ in c]; t0 = b.ns; t_end = t0 + L['us'] * (1000 if first else 2000); need = [len(both(L, i, roles[i][0], ())[1]) for i in range(len(c))]; hold = 0; spikes = sorted(spikes)
        if hasattr(c[0], 'auto'): b.auto_on()
        else: b.auto(c)
        b.push(c[1], qb)
        while b.ns < t_end or qa:
            while qa and b.ns >= hold:                             # a float in A's queue is a pause in microseconds
                x = qa.pop(0)
                if isinstance(x, float): hold = b.ns + x * 1000
                else: b.push(c[0], [x])
            for i, ch in enumerate(c): got[i] += b.pull(ch)
            if late and len(got[1]) >= late[0]: b.push(c[1], late[1]); b.run(20); qa += late[2]; late = None
            if spikes and b.ns >= t0 + spikes[0][0] * 1000: _, w, d = spikes.pop(0); ns = list(dict.fromkeys([*left.values(), *right.values()])); b.spike(ns[w % len(ns)], d)
            else: b.run(L.get('step', 5))
            if b.ns > t_end + 5e6: break
            if not first and not qa and all(len(g) >= n for g, n in zip(got, need)): b.run(L['us'] / 20); break      # a repeat may start late, and is over when everybody has everything
        b.auto_stop()
        for i, ch in enumerate(c): got[i] += b.pull(ch) + ch.recv(0)
        return got, b.ns > t_end + 5e6
    if noise is not None: return after_noise(L, b, c, roles, p, talk, noise)
    if deny is not None: return after_block(L, b, c, roles, p, talk, deny)
    got, stuck = talk(True)
    if stuck: err.append('host queue never drained')
    want = L['want']; nm = ('A', 'B', 'listener', 'listener on the left', 'middle')
    for i in range(len(c)):
        g, w = both(L, i, roles[i][0], got[i])
        if g != w:
            k = next((k for k, (a, c_) in enumerate(zip(g, w)) if a != c_), min(len(g), len(w))); err.append(f'{nm[i]}: record {k} of {len(w)}: got {g[max(k - 1, 0):k + 4]}, want {w[max(k - 1, 0):k + 4]}')
        if i in L.get('quiet', ()): continue
        st = c[i].status(0)
        if st['ovf']: err.append(f'{nm[i]}: queue overflow')
        if st['blocked'] or st['lost']: err.append(f'{nm[i]}: blocked or lost {st}')
    if b.fights: err.append(f'{b.fights} wire fights')
    sg = None
    if L.get('sigrok'):
        dec, ann, exp = L['sigrok']
        out = b.sigrok(dec.format(**{n: right[n] for n in names}), [right[n] for n in names], ann)
        if exp is None: print(('   sigrok says: ' + str(out))[:600])
        sg = True if exp is None else exp(out) if callable(exp) else out == exp if isinstance(exp, list) else all(e in out for e in exp)
        if not sg: err.append(f'sigrok read {out}, expected {exp}')
    if L.get('check'):
        e = L['check'](b, right); 
        if e: err.append(e)
    cov = {}                                                   # source line -> 1 it jumped, 2 it went on (0: never run)
    for i, ch in enumerate(c):
        for (no, _), k in zip((q if roles[i][0] != A else p).lines, range(256)): cov.setdefault(no, 0)
        for bit, adr in zip((1, 2), ch.coverage()):
            for a in adr: cov[(q if roles[i][0] != A else p).lines[a][0]] |= bit
    return dict(err=err, cov=cov, cycles=b.cycles, words=len(p.words), sigrok=bool(sg), trace=b if '-w' in sys.argv else None)

def job(name, mid):
    import languages                                           # by name: the checks of a setup need not travel between processes
    L = next(x for x in languages.ALL if x['name'] == name); t = time.time()
    if mid and L.get('nomiddle'): return None, 0
    try: r = play(L, mid)
    except Exception as e: r = dict(err=[f'{type(e).__name__}: {e}'], cov={}, cycles=0, words=0, sigrok=False)
    r.pop('trace', None); return r, time.time() - t

def coverage(cov, show):
    """cov: program -> line -> 1 jumped, 2 went on. Which instructions has no chip ever finished, in no role, in no setup?"""
    n = m = one = two = 0
    for p, c in sorted(cov.items()):
        src = open(os.path.join(PDIR, p + '.bn')).read().split('\n')
        for no, v in sorted(c.items()):
            s = src[no - 1].split(';')[0].strip(); br = re.search(r'\bj(if|not|r|rn|last)\b', s); n += 1; m += v == 0; two += bool(br)
            if br and v in (1, 2): one += 1
            if show and (v == 0 or br and v in (1, 2)): print(f"   {p}.bn:{no}: {s}   <- {'never run' if v == 0 else 'always jumps' if v == 1 else 'never jumps'}")
    print(f'program lines run: {n - m} of {n}; decisions seen both ways: {two - one} of {two}')

if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import languages; want = [a for a in sys.argv[1:] if not a.startswith('-')]
    Ls = [L for L in languages.ALL if not want or L['name'] in want or L['prog'] in want]
    if 'MHZ' in os.environ: Ls = [L for L in Ls if '.need CLK' not in open(os.path.join(PDIR, L['prog'] + '.bn')).read()]
    lost = [w for w in want if not any(w in (L['name'], L['prog']) for L in languages.ALL)]; assert not lost, f'no such setup: {lost}'
    if os.environ.get('PART'): k, n = map(int, os.environ['PART'].split('/')); Ls = sorted(Ls, key=lambda x: -x['us'])[k - 1::n]           # PART=2/3: the second third
    bad = 0; res = {}; cov = {}; N = 9999 if '-v' in sys.argv else 330
    with ProcessPoolExecutor(min(12, os.cpu_count() or 4)) as ex:
        fu = {(x['name'], m): ex.submit(job, x['name'], m) for x in sorted(Ls, key=lambda x: -x['us']) for m in (True, False)}           # the longest first: nobody waits for a straggler
        for L in Ls:
            r, dt = zip(*(fu[L['name'], m].result() for m in (False, True))); name = L['name']
            for x in r:
                for no, v in ((x or {}).get('cov') or {}).items(): c = cov.setdefault(L['prog'], {}); c[no] = c.get(no, 0) | v
            ok = ['-' if x is None else 'ok' if not x['err'] else 'FAIL' for x in r]
            print(f"{name:26s} one bus {ok[0]:4s}  middle {ok[1]:4s}  sigrok {'ok' if r[0]['sigrok'] else '-' if not L.get('sigrok') else 'FAIL':4s} {r[0]['words']:3d} words  {sum(dt):5.1f} s", flush=True)
            for w, x in zip(('one bus', 'middle'), r):
                es = (x or {'err': []})['err']; bad += len(es); seen = {}
                for e in es: k = e.split(': ', 1); seen.setdefault(k[-1], []).append(k[0])
                for e, who in seen.items(): print(f"   {w}: {', '.join(who)}: {e}"[:N])
            res[name] = dict(prog=L['prog'], title=L.get('title', name), one=ok[0], middle=ok[1], sigrok=(' + '.join(x.split(':')[0] for x in L['sigrok'][0].split(',')) if L.get('sigrok') else None), own=L.get('check') and (2 if getattr(getattr(L['check'], 'func', 0), '__name__', '') == '_judge' else 1) or 0, words=r[0]['words'])
    if not want and not os.environ.get('PART') and 'MHZ' not in os.environ and 'SEED' not in os.environ: json.dump(res, open(os.path.join(HERE, 'results.json'), 'w'), indent=1)
    coverage(cov, '-c' in sys.argv); print(f'{len(Ls)} languages, {bad} problems'); sys.exit(bad > 0)
