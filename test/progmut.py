"""Are the language tests blind? Put one mistake into a program, give the same wrong program to ALL chips, and see whether the test fails.
Chips with the same mistake understand each other, so only an independent look at the wires (sigrok, a wire check) can notice many of these.
  python3 test/progmut.py [mistakes per setup] [seed] [jobs] [setup names ...]        SPDX-License-Identifier: Apache-2.0"""
import os, random, re, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run, languages

def sites(text):
    """(line, kind, new line) for every place where a mistake fits"""
    out = []
    for n, l in enumerate(text.split('\n')):
        c = l.split(';')[0]
        m = re.search(r'\bedge\s+\w+\s+\w+\s+([01])\b', c)
        if m: out.append((n, 'edge the wrong way', l[:m.start(1)] + '10'[int(m[1])] + l[m.end(1):]))
        if re.search(r'\bload\b.*\brev\b', c): out.append((n, 'bit order when sending', re.sub(r'\s+rev\b', '', l, count=1)))
        elif re.search(r'\bload\s+[AB]\s+fifo\b', c): out.append((n, 'bit order when sending', re.sub(r'\bfifo\b', 'fifo rev', l, count=1)))
        m = re.match(r'(\.time\s+\w+\s*=\s*)([^;]+)', l)
        if m: out.append((n, 'time doubled', f'{m[1]}2 * ({m[2].strip()})'))
        m = re.match(r'(\.crc\s+\d+\s+)(0x[0-9A-Fa-f]+)', l)
        if m: out.append((n, 'wrong checksum formula', f'{m[1]}{int(m[2], 16) ^ 6:#x}' + l[m.end():]))
        m = re.search(r'\bdrv\s+\w+\s+\w+\s+([01])\b', c)
        if m: out.append((n, 'wrong level', l[:m.start(1)] + '10'[int(m[1])] + l[m.end(1):]))
    return out

def trial(a):
    name, n, kind, new = a; L = next(l for l in languages.ALL if l['name'] == name); src = open(os.path.join(HERE_P, L['prog'] + '.bn')).read().split('\n'); old = src[n]; src[n] = new
    pk = L.get('params', {}); w0 = run.prog(L['prog'], **pk).words
    with tempfile.TemporaryDirectory(prefix='bn_pm_') as d:
        open(os.path.join(d, L['prog'] + '.bn'), 'w').write('\n'.join(src)); run.PDIR = d
        try:
            if run.prog(L['prog'], **pk).words == w0: return name, kind, None, '', ''              # a line that this setup does not use
            r = run.play(L, False)['err']
        except AssertionError: raise
        except Exception as e: r = [f'{type(e).__name__}: {e}']
        finally: run.PDIR = HERE_P
    return name, kind, bool(r), f"{L['prog']}.bn:{n + 1}: {old.strip()[:60]}  ->  {new.strip()[:60]}", (r or [''])[0][:90]

HERE_P = run.PDIR
if __name__ == '__main__':
    k = int(sys.argv[1]) if len(sys.argv) > 1 else 3; rnd = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1); jobs = int(sys.argv[3]) if len(sys.argv) > 3 else 6; T = []
    for L in languages.ALL:
        if len(sys.argv) > 4 and L['name'] not in sys.argv[4:]: continue
        s = sites(open(os.path.join(HERE_P, L['prog'] + '.bn')).read()); rnd.shuffle(s); T += [(L['name'], *x) for x in s[:k]]
    tot = {}; miss = 0; unused = 0
    with ProcessPoolExecutor(jobs) as ex:
        for name, kind, found, what, why in ex.map(trial, T):
            if found is None: unused += 1; continue
            x = tot.setdefault(kind, [0, 0]); x[0] += 1; x[1] += found; miss += not found
            if not found: print(f'NOT NOTICED  {name:24s} {kind:24s} {what}')
    for kind, (a, b) in sorted(tot.items()): print(f'{kind:26s} {b} of {a} noticed')
    n = len(T) - unused; print(f'{n} mistakes, {n - miss} noticed, {miss} not')
