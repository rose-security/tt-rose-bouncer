"""One program after noise and after a partner that does not answer: is the next transfer right again?  t_noise.py PROGRAM     Run it in the top folder of this repository.
Fault: it needs more help than in the finished chip (test/noise.json).        SPDX-License-Identifier: Apache-2.0"""
import json, sys; sys.path[:0] = ['test', 'sim']; sys.dont_write_bytecode = True
import languages, noise, run
known = json.load(open('test/noise.json')); bad = 0
for L in [x for x in languages.ALL if x['prog'] == sys.argv[1]]:
    mhz = run.clock(L['name'])
    for mid in (False, True):
        old = max([noise.KIND.index(x[2]) for x in known.get(L['name'], []) if x[0] == mid] or [2])
        for k in range(4):
            a, now, why = noise.one((L['name'], mid, k, mhz))
            if now is not None and now > old: bad += 1; print(f'FAIL {L["name"]}, {"middle" if mid else "one bus"}, run {k}: right again only: {noise.KIND[now]} (before: {noise.KIND[old]}). {why}')
print(f'{bad} problems'); sys.exit(bad > 0)
