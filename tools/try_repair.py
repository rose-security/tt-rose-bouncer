#!/usr/bin/env python3
"""Try other settings for the layout's last timing repair, in minutes instead of an hour.   SPDX-License-Identifier: Apache-2.0
  python3 tools/try_repair.py <run folder of LibreLane> [KEY=json ...] [-- KEY=json ...]     needs $PDK_ROOT and docker

Repeats only the repair after global routing (OpenROAD.ResizerTimingPostGRT) of a run that exists, once for each group of settings, side by side. Then it
measures setup in the slow corner and hold in the fast one, before the wires are drawn. No setting = the run as it is. Example:
  python3 tools/try_repair.py runs/wokwi -- GRT_RESIZER_FIX_HOLD_FIRST=true -- GRT_RESIZER_SETUP_SLACK_MARGIN=0.4 GRT_RESIZER_FIX_HOLD_FIRST=true"""
import glob, json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
IMG = 'ghcr.io/librelane/librelane:3.1.0'; CORNERS = (('setup, slow', 'nom_slow_1p08V_125C', 'max'), ('hold, fast', 'nom_fast_1p32V_m40C', 'min'))

def step(cfg, state, out, mounts):
    r = subprocess.run(['docker', 'run', '--rm', *mounts, '-w', os.path.dirname(out), '--entrypoint', 'python3', IMG, '-m', 'librelane.steps', 'run', '-c', cfg, '-i', state,
                        '-o', out, '--pdk-root', PDK, '--hide-progress-bar'], capture_output=True, text=True)
    if r.returncode: sys.exit(f'{out}: the step failed\n' + (r.stdout + r.stderr)[-1500:])

def slacks(rpt):                                                   # the worst slack of every end point that the main clock reads
    d = {}
    for p in open(rpt).read().split('Startpoint: ')[1:]:
        if re.search(r'Path Group: clk\s', p): e = re.search(r'Endpoint: (\S+)', p)[1]; d[e] = min(d.get(e, 99), float(re.search(r'(-?[\d.]+)\s+slack', p)[1]))
    return sorted(d.values())

def attempt(a):
    n, keys = a; d = f'{TMP}/{n}'; os.mkdir(d); c = json.load(open(REP + '/config.json'))
    for k in keys:
        k, v = k.split('=', 1)
        if k not in c: sys.exit(f'{k}: the repair step has no such setting')
        c[k] = json.loads(v)
    json.dump(c, open(d + '/repair.json', 'w')); step(d + '/repair.json', REP + '/state_in.json', d + '/repair', MOUNTS); o = []
    for name, corner, k in CORNERS:
        m = json.load(open(STA + '/config.json')); m['PNR_CORNERS'] = [corner]; json.dump(m, open(f'{d}/{k}.json', 'w')); step(f'{d}/{k}.json', d + '/repair/state_out.json', f'{d}/{k}', MOUNTS)
        s = slacks(f'{d}/{k}/{k}.rpt'); o.append(f'   {name}: worst {" ".join(f"{x:.3f}" for x in s[:4])} ns, {sum(x < 0 for x in s)} below zero')
    return '\n'.join([' '.join(keys) or 'as it is', *o])

if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    PDK = os.path.realpath(os.environ['PDK_ROOT']); RUN = os.path.realpath(sys.argv[1]); groups = [g.split() for g in ' '.join(sys.argv[2:]).split('--')] if len(sys.argv) > 2 else [[]]
    REP = sorted(glob.glob(RUN + '/*-openroad-resizertimingpostgrt'))[-1]; n = int(os.path.basename(REP).split('-')[0]); STA = glob.glob(f'{RUN}/{n + 1}-openroad-stamidpnr*')[0]
    with tempfile.TemporaryDirectory(dir=RUN) as TMP:              # inside the run folder, so that docker sees it under the same name
        top = os.path.dirname(os.path.dirname(RUN)); MOUNTS = ['-v', f'{top}:{top}', '-v', f'{PDK}:{PDK}:ro']
        with ThreadPoolExecutor(3) as ex:
            for r in ex.map(attempt, enumerate(groups)): print(r, flush=True)
