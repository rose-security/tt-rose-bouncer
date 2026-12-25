"""Buses with a transceiver: the program's one wire becomes two pins, uo[k] to TXD and ui[k] from RXD (pin number 8 + k in the map). The transceiver answers late.
t_xcvr.py [delay each way in ns ...]        SPDX-License-Identifier: Apache-2.0"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import languages, run
from concurrent.futures import ProcessPoolExecutor
from functools import partial
SAMPLE = int(os.environ.get('SAMPLE', 70))
NAMES = os.environ.get('ONLY', 'can can-fd can-fd-1M lin iso9141 kwp2000 j1708').split()
def one(a):
    name, mid, d = a; L = next(x for x in languages.ALL if x['name'] == name)
    if L['prog'] == 'can_fd': L = dict(L, params={**L['params'], 'SAMPLE': SAMPLE}, check=partial(L['check'].func, *L['check'].args[:-1], SAMPLE / 100))     # the reader has to know it too: the speed changes at this point
    return a, run.at(12 if L['us'] > 10000 else 60, L, mid, xcvr=d)['err']       # slow ones with a slower clock: less to compute
if __name__ == '__main__':
    ds = [int(x) for x in sys.argv[1:]] or [70]; bad = 0; have = {L['name'] for L in languages.ALL}
    with ProcessPoolExecutor(min(8, os.cpu_count() or 4)) as ex:
        for (n, m, d), e in ex.map(one, [(n, m, d) for n in NAMES if n in have for m in (False, True) for d in ds]): bad += bool(e); print(('FAIL' if e else 'ok  '), n, 'middle' if m else 'one bus', f'{d} ns', str(e[:2])[:300] if e else '', flush=True)
    print(f'transceivers: {bad} problems'); sys.exit(bad > 0)
