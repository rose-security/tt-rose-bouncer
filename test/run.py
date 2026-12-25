"""Runs every language in test/languages.py on two boards made of complete chips with unrelated clocks:
  1. one bus: party A, party B, a listener
  2. two bus halves: A + listener | our chip in the middle | B + listener
All chips must report exactly the same records. Where sigrok has a decoder, it must read the wires the same way.
usage: run.py [name ...] [-v]     SPDX-License-Identifier: Apache-2.0"""
import os, sys, time, json, random
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
from concurrent.futures import ProcessPoolExecutor
PDIR = os.path.join(HERE, '..', 'programs')

def prog(n, **k):
    if 'MHZ' in os.environ: k['CLK'] = int(os.environ['MHZ']) * 1_000_000
    return assemble(open(os.path.join(PDIR, n + '.bn')).read(), **k)

def play(L, middle):
    """-> dict(ok, errors, sigrok, records)"""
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
    for n in L.get('down', ()): b.pulldown(left[n]); b.pulldown(right[n])
    for n, ns in L.get('rise', {}).items(): b.rise(ns, left[n], right[n])
    # chips: 0 = A (left), 1 = B (right), 2 = listener (right), 3 = listener (left), 4 = middle
    for k, n in enumerate(names):
        for i, side in ((0, left), (1, right), (2, right), (3, left)):
            if i < len(c): c[i].wire(f'uio{k}', side[n])
        if middle: c[4].wire(f'uio{k}', left[n]); c[4].wire(f'uio{k + 4}', right[n])
    roles = [(A, left, None), (B, right, None), (MON, right, None), (MON, left, None), (MID, left, right)]
    rl = L.get('rules', {})
    for i, ch in enumerate(c):
        r, x, y = roles[i]; tg = 0xFFFF & ~sum(1 << p.tags[t] for t in L.get('mute', {}).get(r, ()))
        ch.load(0, prog(L['prog'], **{**L.get('params', {}), **L['pparams']}) if r != A and 'pparams' in L else p, r, x, y, tags=tg, rules=rl.get(r, ()), start=False)
    b.run(1)
    qa, qb = list(L.get('a', ())), list(L.get('b', ()))
    late = list(L['bdelay']) if L.get('bdelay') else None     # B gets these bytes only after it has reported that many records
    n = min([8] + [i for i, x in enumerate(qa) if isinstance(x, float)]); c[1].send(0, *qb[:8]); qb = qb[8:]; c[0].send(0, *qa[:n]); qa = qa[n:]
    for i in range(len(c) - 1, -1, -1): c[i].start(0)
    b.clear(); got = [[] for _ in c]; t_end = b.ns + L['us'] * 1000; hold = 0; b.auto(c); b.push(c[1], qb)
    while b.ns < t_end or qa:
        while qa and b.ns >= hold:                             # a float in A's queue is a pause in microseconds
            x = qa.pop(0)
            if isinstance(x, float): hold = b.ns + x * 1000
            else: b.push(c[0], [x])
        for i, ch in enumerate(c): got[i] += b.pull(ch)
        if late and len(got[1]) >= late[0]: b.push(c[1], late[1]); b.run(20); qa += late[2]; late = None
        b.run(L.get('step', 5))
        if b.ns > t_end + 5e6: err.append('host queue never drained'); break
    b.auto_stop()
    for i, ch in enumerate(c): got[i] += b.pull(ch) + ch.recv(0)
    want = L['want']; nm = ('A', 'B', 'listener', 'listener on the left', 'middle')
    for i in range(len(c)):
        g = [(t, v) for t, v, f in got[i] if t not in L.get('ignore', ())]
        if i in L.get('quiet', ()): continue                       # this role reports nothing in this language
        for t, (div, off) in L.get('norm', {}).items(): g = [(a, round(v / div) + off if a == t else v) for a, v in g]   # measured times: allow for jitter
        al = L.get('alias', {}) if roles[i][0] == MON else {}                                      # a listener cannot tell the sides apart
        w = [(al.get(x[0], x[0]), x[1]) for x in want if x[0] not in L.get('mute', {}).get(roles[i][0], ())]                   # this chip does not report its own bytes
        if g != w:
            k = next((k for k, (a, c_) in enumerate(zip(g, w)) if a != c_), min(len(g), len(w))); err.append(f'{nm[i]}: record {k} of {len(w)}: got {g[max(k - 1, 0):k + 4]}, want {w[max(k - 1, 0):k + 4]}')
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
    return dict(err=err, cycles=b.cycles, words=len(p.words), sigrok=bool(sg), trace=b if '-w' in sys.argv else None)

def job(L):
    t = time.time(); r = []
    for mid in (False, True):
        if mid and L.get('nomiddle'): r.append(None); continue
        try: r.append(play(L, mid))
        except Exception as e: r.append(dict(err=[f'{type(e).__name__}: {e}'], cycles=0, words=0, sigrok=False))
    return L['name'], r, time.time() - t

if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import languages
    want = [a for a in sys.argv[1:] if not a.startswith('-')]
    Ls = [L for L in languages.ALL if not want or L['name'] in want or L['prog'] in want]
    if 'MHZ' in os.environ: Ls = [L for L in Ls if '.need CLK' not in open(os.path.join(PDIR, L['prog'] + '.bn')).read()]
    bad = 0; res = {}; N = 9999 if '-v' in sys.argv else 330
    ex = ProcessPoolExecutor(12) if len(Ls) > 1 else None
    for name, r, dt in (ex.map(job, Ls) if ex else map(job, Ls)):
        L = next(x for x in Ls if x['name'] == name)
        ok = ['-' if x is None else 'ok' if not x['err'] else 'FAIL' for x in r]
        print(f"{name:26s} one bus {ok[0]:4s}  middle {ok[1]:4s}  sigrok {'ok' if r[0]['sigrok'] else '-' if not L.get('sigrok') else 'FAIL':4s} {r[0]['words']:3d} words  {dt:5.1f} s")
        for w, x in zip(('one bus', 'middle'), r):
            es = (x or {'err': []})['err']; bad += len(es); seen = {}
            for e in es: k = e.split(': ', 1); seen.setdefault(k[-1], []).append(k[0])
            for e, who in seen.items(): print(f"   {w}: {', '.join(who)}: {e}"[:N])
        res[name] = dict(prog=L['prog'], title=L.get('title', name), one=ok[0], middle=ok[1], sigrok=(' + '.join(x.split(':')[0] for x in L['sigrok'][0].split(',')) if L.get('sigrok') else None), words=r[0]['words'])
    if not want and 'MHZ' not in os.environ and 'SEED' not in os.environ: json.dump(res, open(os.path.join(HERE, 'results.json'), 'w'), indent=1)
    print(f'{len(Ls)} languages, {bad} problems'); sys.exit(bad > 0)
