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
noise = json.load(open(H + '/test/noise.json'))
def after(k):
    v = noise.get(k, [])
    if not v or any(x[2] != 'at once' for x in v if x[1] == 0): return '-'          # this setup cannot simply be repeated
    return 'by itself' if all(x[2] in ('at once', 'second try') for x in v) else 'restart'
o = ['# What it speaks', '', f'{len(r)} tested setups from {len({x["prog"] for x in r.values()})} programs. Made by `tools/langdoc.py` from the last full run of `test/run.py`.', '',
     '- **One bus:** three chips on the same wires (A, B and a listener), clocks up to 1 % apart. All three must report the same.',
     '- **Middle:** five chips. The one in the middle joins two separate wires and passes everything on. All five must report the same.',
     '- **Read from outside by:** if all our chips had the same mistake, they would still understand each other. So somebody else has to read the wires too: a decoder of the free logic analyser software sigrok, written by other people, our own reader (`test/lang_*.py`), written from the published format, or an *unseen reader* (`test/readers_*.py`): written from the published format and a recording of the wires, by an AI session that never saw our program.',
     '- **After noise:** `test/noise.py` damages a transfer with random spikes. *By itself:* the next transfer or the one after it is right again, in all runs. *Restart:* in some runs the host had to start the cores again, for example because the language does not say how long a silence may be. *-:* this setup cannot simply be repeated.',
     '- **Words:** program size. The memory of one core holds 256.', '', '| Setup | Program | Words | One bus | Middle | After noise | Read from outside by |', '|---|---|---|---|---|---|---|']
for k, x in r.items(): o.append(f"| {x['title'] if x['title'] != k else k.upper() if len(k) < 5 else k} | [{x['prog']}.bn](../programs/{x['prog']}.bn) | {x['words']} | {x['one']} | {x['middle']} | {after(k)} | {' + '.join((['sigrok: ' + x['sigrok']] if x['sigrok'] else []) + (['unseen reader'] if x['own'] == 2 else ['own reader'] if x['own'] and not x['sigrok'] else [])) or 'nobody'} |")
o += ['', '## Not a program: Ethernet', '', '100 Mbit/s (RMII) and 10 Mbit/s (10BASE-T) have their own block, see [SPEC.md](SPEC.md), section 11. Tested by `sim/eth.cpp`.']
o += ['', '## The programs', '', '| Program | About |', '|---|---|'] + [f"| [{p}.bn](../programs/{p}.bn) | {about(p)} |" for p in sorted({x['prog'] for x in r.values()})]
open(H + '/docs/LANGUAGES.md', 'w').write('\n'.join(o) + '\n'); print(len(r), 'setups,', len({x['prog'] for x in r.values()}), 'programs,', sum(1 for x in r.values() if x['sigrok']), 'read by sigrok,', sum(1 for x in r.values() if x['own'] == 1 and not x['sigrok']), 'only by an own reader,', sum(1 for x in r.values() if x['own'] == 2), 'by an unseen reader,', sum(1 for x in r.values() if not x['own'] and not x['sigrok']), 'by nobody')
