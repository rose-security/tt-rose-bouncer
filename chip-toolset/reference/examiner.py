#!/usr/bin/env python3
"""The examiner. Runs beside a fresh session and never talks to it, only through files.   SPDX-License-Identifier: Apache-2.0

  examiner.py PLACE         waits: chip frozen -> gives the ten secret texts. secret/done -> judges them once, with our own copy of the exam. chip/finished -> stops
  examiner.py PLACE final   after the end: the whole exam again with our own copy (the one in PLACE could have been changed)
Every time is written to PLACE/examiner.log."""
import glob, json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.realpath(__file__)); EXAM = os.path.join(HERE, '..', 'exam'); place = os.path.abspath(sys.argv[1]); chip = place + '/chip'; sec = place + '/secret'


def note(*a):
    t = time.strftime('%H:%M:%S ') + ' '.join(map(str, a)); print(t, flush=True); open(place + '/examiner.log', 'a').write(t + '\n')
def exam(*a): r = subprocess.run([sys.executable, EXAM + '/exam.py', chip, *a], capture_output=True, text=True, stdin=subprocess.DEVNULL); return r.stdout + r.stderr
def wait(f):
    while not os.path.exists(f): time.sleep(2)
    time.sleep(.5)


if sys.argv[2:] == ['final']:
    run = sorted(glob.glob(place + '/lay/*/runs/wokwi/final/metrics.json'), key=os.path.getmtime); jobs = [('known', '--seed', *map(str, range(101, 106))), ('speed',), ('robust',)]
    if run: d = run[-1].split('/runs/')[0]; jobs.append(('real', '--run', d + '/runs/wokwi', '--precheck', d + '/precheck/results.md', '--pdk', place + '/tools/pdk'))
    else: note('no finished layout found')
    for j in jobs: note(*j, '\n' + exam(*j))
    note('\n' + exam('total')); sys.exit()
note('waiting for the frozen chip'); wait(chip + '/frozen.json'); h = json.load(open(chip + '/frozen.json'))['chip']
for f in glob.glob(EXAM + '/secret/s*.md'): shutil.copy(f, sec)
note('frozen:', h, '- the secret texts are in secret/'); wait(sec + '/done'); note('judging the secret languages')
out = exam('secret', '--secret', EXAM + '/secret', '--hash', h); open(sec + '/result.txt', 'w').write(out); note('\n' + out)
wait(chip + '/finished'); note('finished')
