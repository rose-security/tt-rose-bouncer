"""What does a forbidden byte do in every language? The middle forbids one byte (label and value) of a transfer; listeners on both sides say what came through.
  not complete   the far side never gets this byte
  rest cut       the far side gets the byte, but nothing after it in this frame
  passed         the far side gets the byte and all that follows: in this language every byte is a frame of its own, or the frame was over already
Then the rule goes away, and the same transfer has to work again.
block.py [bytes per language] [name ...]        SPDX-License-Identifier: Apache-2.0"""
import collections, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import languages, run
from concurrent.futures import ProcessPoolExecutor
def one(a):
    name, d, mhz = a; L = next(x for x in languages.ALL if x['name'] == name)
    try: r = run.at(mhz, L, True, deny=d)
    except Exception as e: return a, 'error', f'{type(e).__name__}: {e}', 9
    (R, W), (E, _) = r['right'], r['left']; al = L.get('alias', {}); x = (al.get(d[0], d[0]), d[1]); k = W.index(x); far = min((R, E), key=lambda z: (z.count(x), len(z)))       # the sender's own side has everything
    ok = far[:k] == W[:k]; n = len(W) - k - 1
    if not ok: res = 'bytes before it are wrong'
    elif x not in far: res = 'not complete'
    else: res = 'rest cut' if far[k + 1:k + 2] != W[k + 1:k + 2] or n == 0 and False else 'passed'
    if not any(m[0] == 'stopped' or (m[2] & 1 if isinstance(m[2], int) else 'x' in str(m[2])) for m in r['marks']): res += ', not reported'
    return a, res, f'{d} record {k + 1} of {len(W)}; far side has {len(far)}; two against each other {r["fights"]}', r['again']
if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 2; want = sys.argv[2:]; jobs = []
    Ls = [L for L in sorted(languages.ALL, key=lambda L: -L['us']) if (not want or L['name'] in want or L['prog'] in want) and not L.get('nomiddle') and 4 not in L.get('quiet', ())]
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 12))) as ex: nm = [L['name'] for L in Ls]; mhz = dict(zip(nm, ex.map(run.clock, nm)))
    for L in Ls:
        rec = [x for x in dict.fromkeys(x[:2] for x in L['want'][:-1]) if x[0] not in L.get('norm', {})] or [L['want'][0][:2]]
        jobs += [(L['name'], d, mhz[L['name']]) for d in random.Random(L['name']).sample(rec, min(n, len(rec)))]
    tot = collections.Counter(); out = {}
    with ProcessPoolExecutor(int(os.environ.get('JOBS', 12))) as ex:
        for (name, d, _), res, why, again in ex.map(one, jobs):
            tot[res] += 1; tot[f'works again: {["", "at once", "second try", "cores started again"][again] if again < 9 else "never"}'] += 1; out.setdefault(name, []).append((d, res, again)); print(f'{name:24s} {res:28s} {"" if again == 1 else "again: " + {2: "second try", 3: "after a restart"}.get(again, "NEVER"):18s} {why}', flush=True)
    for k, v in sorted(tot.items()): print(f'{v:4d} {k}')
    F = os.path.join(run.HERE, '..', 'test', 'block.json'); old = json.load(open(F)) if want and os.path.exists(F) else {}       # with names: the other results stay
    names = {L['name'] for L in languages.ALL}; json.dump({k: v for k, v in {**old, **out}.items() if k in names}, open(F, 'w'), indent=0)
