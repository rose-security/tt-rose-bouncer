"""docs/LANGUAGES.md from the last full test run (sim/results.json).   SPDX-License-Identifier: Apache-2.0"""
import json, os, re
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); r = json.load(open(H + '/sim/results.json'))
bad = [k for k, x in r.items() if x['one'] != 'ok' or x['middle'] not in ('ok', '-')]; assert not bad, bad
def about(p):
    c = []
    for l in open(f'{H}/programs/{p}.bn'):
        if not l.startswith(';'): break
        c.append(l[1:].strip())
    return re.split(r'(?<=[a-z0-9)])[.:] ', ' '.join(c))[0].rstrip('.')
o = ['# What it speaks', '', f'{len(r)} tested setups from {len({x["prog"] for x in r.values()})} programs. Made by `tools/langdoc.py` from the last full run of `test/run.py`.', '',
     '- **One bus:** three chips on the same wires (A, B and a listener), clocks up to 1 % apart. All three must report the same.',
     '- **Middle:** five chips. The one in the middle joins two separate wires and passes everything on. All five must report the same.',
     '- **sigrok:** the free logic analyser software, written by other people, reads the wires and must get the same message.',
     '- **Words:** program size. The memory of one core holds 256.', '', '| Setup | Program | Words | One bus | Middle | sigrok decoder |', '|---|---|---|---|---|---|']
for k, x in r.items(): o.append(f"| {x['title'] if x['title'] != k else k.upper() if len(k) < 5 else k} | [{x['prog']}.bn](../programs/{x['prog']}.bn) | {x['words']} | {x['one']} | {x['middle']} | {x['sigrok'] or 'none exists or not used'} |")
o += ['', '## The programs', '', '| Program | About |', '|---|---|'] + [f"| [{p}.bn](../programs/{p}.bn) | {about(p)} |" for p in sorted({x['prog'] for x in r.values()})]
open(H + '/docs/LANGUAGES.md', 'w').write('\n'.join(o) + '\n'); print(len(r), 'setups,', len({x['prog'] for x in r.values()}), 'programs,', sum(1 for x in r.values() if x['sigrok']), 'read by sigrok')
