"""judge.py NAME values...   The judge of the blind trial: the program and make() of a session, but data the session has never seen, other clocks, other power-up values.
sigrok's text is printed for one run, so that a comparison that looks away is noticed."""
import os, random, sys, importlib.util, hashlib
sys.dont_write_bytecode = True
n = sys.argv[1]; H = os.path.dirname(os.path.abspath(__file__)); d = os.path.join(H, n); sys.path[:0] = [d + '/test', d + '/sim', d + '/tools']
os.environ.setdefault('BSIM', os.path.join(H, 'kit/sim/libbsim.dylib'))
import run, languages
lo, hi, cnt = int(sys.argv[2], 0), int(sys.argv[3], 0), [int(x) for x in sys.argv[4].split(',')]
r = random.Random(int(hashlib.sha256(b'judge' + n.encode()).hexdigest(), 16)); bad = 0; tot = 0
for c in cnt:
    data = [r.randint(lo, hi) for _ in range(c)]; data[0] = data[0] % int(os.environ.get('FIRST', 1 << 30)); L = languages.make(data); print('data', data, '-> reports', L['want'][:8], '...' if len(L['want']) > 8 else '')
    for seed in (None, 1, 2, 3):
        os.environ.pop('SEED', None); seed and os.environ.update(SEED=str(seed))
        for m in (False, True):
            e = run.play(L, m); tot += 1; ok = not e['err'] and e['sigrok']; bad += not ok
            if not ok: print('  FAIL seed', seed, 'middle' if m else 'one bus', e['err'][:2], 'sigrok', e['sigrok'])
print(f'{n}: {tot - bad} of {tot} runs right')
L = dict(languages.make(data[:cnt[0]])); L['sigrok'] = (*L['sigrok'][:2], None); run.play(L, False)
