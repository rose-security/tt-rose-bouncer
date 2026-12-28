"""What happens after noise on the wires? Every language, every role: a transfer with random spikes (1 to 8, on any wire), a pause, then the same transfer without spikes.
noise.py [runs] [seed] [name ...]     -> how many setups are right again at once, at the second try, only after the host has started the cores again, or never
SPDX-License-Identifier: Apache-2.0"""
import collections, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import languages, run
from concurrent.futures import ProcessPoolExecutor
KIND = ('at once', 'second try', 'cores started again', 'never')
def one(a):
    name, mid, k, mhz = a; L = next(x for x in languages.ALL if x['name'] == name); r = random.Random(f'{name} {mid} {k}')
    if mid and L.get('nomiddle'): return a, None, ''
    sp = [] if k == 0 else [(r.uniform(0, L['us']), r.randrange(8), 0.03 * (L['us'] / 0.6) ** r.random()) for _ in range(r.randint(1, 8))]      # 30 ns up to 5 % of the time
    try: t = run.at(mhz, L, mid, sp)['tries']
    except Exception as e: return a, 3, f'{type(e).__name__}: {e}'
    return a, len(t) - 1 if all(t[-1]) else 3, '' if all(t[0]) else 'wrong at first: ' + ', '.join(n for n, ok in zip(('A', 'B', 'listener', 'left listener', 'middle'), t[0]) if not ok)
if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3; s = int(sys.argv[2]) if len(sys.argv) > 2 else 1; want = sys.argv[3:]
    Ls = [L for L in languages.ALL if not want or L['name'] in want or L['prog'] in want]; res = {}; tot = collections.Counter()
    Ls.sort(key=lambda L: -L['us'])
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 12))) as ex: nm = [L['name'] for L in Ls]; mhz = dict(zip(nm, ex.map(run.clock, nm)))
    jobs = [(L['name'], m, k, mhz[L['name']]) for L in Ls for k in [0, *range(s, s + n)] for m in (True, False)]       # 0: no spikes at all. If that is not right at once, the setup cannot simply be repeated
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 12))) as ex:
        for a, k, why in ex.map(one, jobs):
            if k is None: continue
            done = sum(tot.values()); done % 100 == 99 and print(f'... {done + 1} of {len(jobs)}', flush=True)
            res.setdefault(a[0], []).append((a[1], a[2], KIND[k], why)); tot[('no spikes' if a[2] == 0 else 'middle' if a[1] else 'one bus', KIND[k])] += 1
            if k == 3 or a[2] == 0 and k: print(f'{a[0]:26s} {"middle" if a[1] else "one bus":8s} run {a[2]}: {KIND[k]}  {why}', flush=True)
    for w in ('no spikes', 'one bus', 'middle'): print(f'{w:10s}', ', '.join(f'{k}: {tot[(w, k)]}' for k in KIND))
    F = os.path.join(run.HERE, '..', 'test', 'noise.json'); old = json.load(open(F)) if want and os.path.exists(F) else {}       # with names: the other results stay
    names = {L['name'] for L in languages.ALL}; json.dump({k: v for k, v in {**old, **res}.items() if k in names}, open(F, 'w'), indent=0)
    sys.exit(any(tot[(w, 'never')] for w in ('no spikes', 'one bus', 'middle')))
