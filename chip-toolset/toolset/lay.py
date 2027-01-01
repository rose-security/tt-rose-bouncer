#!/usr/bin/env python3
"""lay.py: from Verilog to a finished Tiny Tapeout layout, without wasted hours.   SPDX-License-Identifier: Apache-2.0

  lay.py init PROJECT          writes the recommended layout settings into PROJECT/src/config.json (only those that are missing)
  lay.py look PROJECT [TAG]    two looks before the wires are drawn, about 3 and 7 minutes for a big chip. Answer: GO or NO, and why
  lay.py draw PROJECT [TAG]    after a GO: draws the wires, repairs antennas, measures the timing in all corners, runs the official precheck
  lay.py all  PROJECT [TAG]    look, and on a GO draw
  lay.py precheck PROJECT [TAG] only the official precheck, on the last drawn layout
  lay.py show PROJECT [TAG]    prints the last results again

PROJECT is a Tiny Tapeout folder (info.yaml, src/). It is copied, so you can go on working in it. TAG names the copy (default: the folder's name).
Results: $CHIP_WORK/TAG/result.json, times of every step: $CHIP_WORK/times.jsonl
Needs: $CHIP_TOOLS (default ~/tt-build) with venv/ (LibreLane), tt/ (tt-support-tools), pdk/, and docker. CHIP_WORK: default $CHIP_TOOLS/lay
Exit code: 0 = GO or finished without errors, 1 = NO, 2 = a tool stopped."""
import atexit, collections, glob, json, os, re, shutil, signal, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

TOOLS = os.path.realpath(os.path.expanduser(os.environ.get('CHIP_TOOLS', '~/tt-build'))); WORK = os.path.expanduser(os.environ.get('CHIP_WORK', TOOLS + '/lay'))
PDK = os.environ.get('PDK', 'ihp-sg13cmos5l'); N = os.cpu_count() or 4; CORES = int(os.environ.get('CHIP_CORES', N if N < 9 else N - 4)); FEW = min(6, CORES); IMG = 'ghcr.io/librelane/librelane:3.1.0'
# drt.tcl next to this file replaces LibreLane's own file inside the container: our list of rounds for drawing the wires. Only with CHIP_ROUNDS=fast: it won on one layout (12 instead of 22 min) and lost on another (48 instead of 28)
DRT = ['--docker-mount', os.path.dirname(os.path.realpath(__file__)) + '/drt.tcl:/nix/store/nm5xp3zdgz01fd84grzfasb28mhpfvas-python3-3.14.10-env/lib/python3.14/site-packages/librelane/scripts/openroad/common/drt.tcl:ro'] if os.environ.get('CHIP_ROUNDS') == 'fast' else []
# CORES: a drawing takes every processor it may have. Four stay free, or the helpers' tests stand still for minutes. Nothing else is running? CHIP_CORES=15
# FEW: the placement waits at every step for its slowest thread. With tests running beside it 15 threads needed 349 s, 6 threads 30 s, and on a free computer 6 are not slower than 15
SLOW, FAST = 'nom_slow_1p08V_125C', 'nom_fast_1p32V_m40C'
# The files of the factory know a wire's capacitance only towards the ground (0.093 fF per um). In 18 finished layouts it was 0.15 to 0.19, because half of it goes to the neighbours.
WIRE = {'*': {'Metal1': {'res': 0.00069, 'cap': 0.00018}, **{m: {'res': 0.00052, 'cap': 0.00018} for m in ('Metal2', 'Metal3', 'Metal4')}}}      # kOhm and pF per um
# measured on 14 layouts of one chip with 29,000 to 46,000 cells; the reasons are in README.md
ADVICE = {'LAYERS_RC': WIRE,                                     # without it every forecast of the setup time was 1.4 to 2.7 ns too good, on 16 layouts of two chips
          'GRT_LAYER_ADJUSTMENTS': [0, 0.5, 0, 0, 0],            # half as many wires on layer 2: they move up to the nearly empty layer 4
          'RUN_MAGIC_DRC': 0,                                    # minutes over the filler cells. The official precheck looks for the same mistakes with KLayout, and that one counts
          'DRT_ANTENNA_REPAIR_ITERS': 3,                         # the tool draws all wires again up to 8 times, also when nothing is left to repair
          'PL_RESIZER_HOLD_SLACK_MARGIN': 0.1, 'GRT_RESIZER_HOLD_SLACK_MARGIN': 0.15,
          'GRT_RESIZER_SETUP_SLACK_MARGIN': 0.4, 'GRT_RESIZER_FIX_HOLD_FIRST': True, 'RUN_POST_GRT_RESIZER_TIMING': True, 'RUN_POST_GRT_DESIGN_REPAIR': True}
LIMIT = {1: (-0.3, 0.07), 2: (0.05, 0.07)}                        # look 1, look 2: (setup, hold) in ns of the main clock. With WIRE the finished setup was between 0.03 worse and 0.93 better than look 2, on 16 layouts
FULL = 50                                                         # % of the area right after synthesis. Above it the wires get crowded, drawing takes 20 minutes and more
WIRES = [(0, 0.5), (42, 6), (56, 9), (64, 21), (66, 26), (70, 40)]  # how full the fullest wire layer is (%) -> minutes to draw 8x4 tiles, 15 processors, +-40 %; smaller chips in proportion to their area

def say(*a): print(*a, flush=True)
def note(tag, what, t, **k):
    os.makedirs(WORK, exist_ok=True); open(WORK + '/times.jsonl', 'a').write(json.dumps({'tag': tag, 'step': what, 'seconds': round(time.time() - t, 1), 'at': time.strftime('%F %T'), **k}) + '\n')
def env(): return {**os.environ, 'PATH': f'{TOOLS}/venv/bin:{TOOLS}/bin:' + os.environ['PATH'], 'PDK_ROOT': TOOLS + '/pdk', 'PDK': PDK, 'CI': '1', 'DYLD_FALLBACK_LIBRARY_PATH': '/opt/homebrew/lib', 'VIRTUAL_ENV': TOOLS + '/venv'}
def stop(msg): say('STOPPED: ' + msg); sys.exit(2)

def prepare(project, d):
    if not os.path.realpath(d).startswith(os.path.realpath(os.path.expanduser('~')) + '/'): stop(f'CHIP_WORK ({WORK}) has to be inside your home folder: the layout tool in docker sees nothing else')
    shutil.rmtree(d, ignore_errors=True); os.makedirs(d); os.makedirs(WORK, exist_ok=True)
    link = os.path.join(os.path.dirname(d), 'tt')
    try: os.symlink(TOOLS + '/tt', link)
    except FileExistsError: pass                                   # two layouts may start at the same moment
    for x in os.listdir(project):                                  # everything the layout can need, but no old runs, no simulators
        if x in ('runs', '.git', 'tt', 'sim', 'test', 'docs', 'node_modules') or x.startswith('obj_'): continue
        (shutil.copytree if os.path.isdir(f'{project}/{x}') else shutil.copy)(f'{project}/{x}', f'{d}/{x}')
    for x in ('docs', 'test'): os.path.isdir(f'{project}/{x}') and not os.path.exists(f'{d}/{x}') and os.makedirs(f'{d}/{x}')
    if os.path.exists(f'{project}/docs/info.md'): shutil.copy(f'{project}/docs/info.md', f'{d}/docs/')
    os.symlink('../tt', d + '/tt')
    r = subprocess.run([f'{TOOLS}/venv/bin/python', './tt/tt_tool.py', '--create-user-config', '--pdk', PDK], cwd=d, env=env(), capture_output=True, text=True)
    if r.returncode: stop('tt_tool cannot read the project\n' + (r.stdout + r.stderr)[-1200:])
    f = d + '/src/config_merged.json'; c = json.load(open(f)); missing = [k for k in ADVICE if k not in c]; c['OPENROAD_THREADS'] = FEW; json.dump(c, open(f, 'w'), indent=1)
    if missing: say(f'note: src/config.json does not set {", ".join(missing)}. "lay.py init" adds the recommended values')

def alone(d):
    """two runs with the same TAG would delete each other's files"""
    f = d + '.running'
    for i in range(21):                                              # loop.py stops an old run and starts the new one at once: the old one needs some seconds to stop its container
        try: pid = int(open(f).read()); os.kill(pid, 0)
        except (OSError, ValueError): break
        if i == 20: stop(f'TAG "{os.path.basename(d)}" is in use by another lay.py (process {pid}). Give this run another TAG')
        time.sleep(1)
    os.makedirs(WORK, exist_ok=True); open(f, 'w').write(str(os.getpid())); atexit.register(lambda: os.path.exists(f) and os.remove(f))

def tidy(d):
    """when this program is stopped, its container would work on and take the processors away from everything else"""
    def end(*_):
        ids = subprocess.run(['docker', 'ps', '-q', '--filter', 'ancestor=' + IMG], capture_output=True, text=True).stdout.split()
        for i in ids:
            w = subprocess.run(['docker', 'inspect', '-f', '{{.Config.WorkingDir}}', i], capture_output=True, text=True).stdout.strip()
            if w == d or w.startswith(d + '/'): subprocess.run(['docker', 'kill', i], capture_output=True)
        sys.exit(143)
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP): signal.signal(s, end)

def latches(d, state):
    """the timing tool does not follow a way that begins at a signal which opens a latch, unless this signal is declared as a clock"""
    nl = json.load(open(state)).get('nl'); n = len(re.findall(r'^\s*sg13\w*_dl[hl]\w*\s', open(nl, errors='replace').read(), re.M)) if nl and os.path.exists(nl) else 0
    if n: say(f'   careful: {n} latches. The ways that begin when a latch opens are NOT measured here. How to measure them: toolset/latch.tcl')

def flow(d, tag, what, *args):
    t = time.time(); log = f'{d}/{what}.log'; os.makedirs(d + '/runs/wokwi', exist_ok=True)
    r = subprocess.run([f'{TOOLS}/venv/bin/python', '-m', 'librelane', '--pdk-root', TOOLS + '/pdk', '--docker-no-tty', *DRT, '--dockerized', '--pdk-root', TOOLS + '/pdk', '--manual-pdk', '-p', PDK, '--run-tag', 'wokwi',
                        '--force-run-dir', 'runs/wokwi', '--hide-progress-bar', *args, 'src/config_merged.json'], cwd=d, env=env(), stdout=open(log, 'w'), stderr=subprocess.STDOUT)
    note(tag, what, t, exit=r.returncode); return r.returncode, log

def why(log):
    l = [x.rstrip() for x in open(log, errors='replace') if x.strip()]; e = [x for x in l if re.search(r'error|ERROR|Error', x)]; return '\n'.join('   ' + x[:220] for x in (e[-8:] or l[-8:]))
def last(d, name): g = sorted(glob.glob(f'{d}/runs/wokwi/*-{name}'), key=lambda x: int(os.path.basename(x).split('-')[0])); return g[-1] if g else None
def slack(rpt):
    g = {}
    for p in open(rpt, errors='replace').read().split('Startpoint: ')[1:]:
        a, s, e = re.search(r'Path Group: (\S+)', p), re.search(r'(-?[\d.]+)\s+slack', p), re.search(r'Endpoint: (\S+)', p)
        if a and s and float(s[1]) < g.get(a[1], (99,))[0]: g[a[1]] = (float(s[1]), p.split()[0], e[1] if e else '?')
    return g

def timing(d, state, n):
    """Setup in the slow corner and hold in the fast one, for the chip as it is now, with the wires estimated."""
    sta = last(d, 'openroad-stamidpnr*'); out = {}
    def one(x):
        corner, kind = x; o = f'{d}/look{n}_{kind}'; shutil.rmtree(o, ignore_errors=True); os.makedirs(o); c = json.load(open(sta + '/config.json')); c['PNR_CORNERS'] = [corner]; c['LAYERS_RC'] = c.get('LAYERS_RC') or WIRE; json.dump(c, open(o + '/c.json', 'w'))
        top = [os.path.realpath(WORK), TOOLS]; m = sum([['-v', f'{p}:{p}'] for p in dict.fromkeys(top)], [])
        r = subprocess.run(['docker', 'run', '--rm', *m, '-w', o, '--entrypoint', 'python3', IMG, '-m', 'librelane.steps', 'run', '-c', o + '/c.json', '-i', state, '-o', o + '/out', '--pdk-root', TOOLS + '/pdk', '--hide-progress-bar'], capture_output=True, text=True)
        rep = f'{o}/out/{"max" if kind == "setup" else "min"}.rpt'
        if r.returncode or not os.path.exists(rep): stop(f'timing look failed, see {o}\n' + (r.stdout + r.stderr)[-800:])
        out[kind] = slack(rep)
    with ThreadPoolExecutor(2) as ex: list(ex.map(one, ((SLOW, 'setup'), (FAST, 'hold'))))
    return out

def judge(n, t, main):
    bad = []
    for kind, lim in zip(('setup', 'hold'), LIMIT[n]):
        for g, (s, a, e) in sorted(t[kind].items()):
            l = lim if g == main else 0.0 if g not in ('asynchronous', 'path') else -99; ok = s >= l
            say(f'   {"ok " if ok else "BAD"} {kind:5s} {g:14s} {s:7.3f} ns' + ('' if ok else f'   needs {l:.2f}: {a} -> {e}'))
            if not ok: bad.append((kind, g, s, a, e))
    return bad
HINT = {'setup': 'setup too small: the logic between these two is too long. Split it with a register, or do less in one clock.',
        'hold': 'hold too small: data arrives too early. Raise PL_RESIZER_HOLD_SLACK_MARGIN and GRT_RESIZER_HOLD_SLACK_MARGIN by 0.05, or look at the clock of these two.'}

def clock_name(d):
    c = json.load(open(d + '/src/config_merged.json')); return c.get('CLOCK_PORT', 'clk') if isinstance(c.get('CLOCK_PORT', 'clk'), str) else c['CLOCK_PORT'][0]

def early(d, t0, end):
    """the size of the chip is known in the first minute, long before the first look"""
    while not end.wait(1):
        f = last(d, 'openroad-floorplan')
        if not f or not os.path.exists(f + '/state_out.json'): continue
        m = json.load(open(f + '/state_out.json'))['metrics']; u = 100 * float(m.get('design__instance__utilization') or 0)
        say(f'after {(time.time() - t0) / 60:.1f} min: {m.get("design__instance__count__stdcell")} cells and the memories fill {u:.0f} % of the area' + (f'. CROWDED (more than {FULL} %): if the rules allow more tiles, stop this and take them' if u > FULL else '')); return

def power(d):
    """is every cell of the finished drawing connected to power? (the number in metrics.json is counted before the last stripes are drawn)"""
    f = d + '/power.tcl'; odb = glob.glob(d + '/runs/wokwi/final/odb/*.odb')[0]; open(f, 'w').write(f'read_db {odb}\nforeach n {{VPWR VGND}} {{ if {{[catch {{check_power_grid -net $n}} e]}} {{ puts "RESULT $n $e" }} else {{ puts "RESULT $n ok" }} }}\nexit\n'); w = os.path.realpath(WORK)
    r = subprocess.run(['docker', 'run', '--rm', '-v', f'{w}:{w}', '-w', d, '--entrypoint', 'openroad', IMG, '-exit', f], capture_output=True, text=True); o = r.stdout + r.stderr; open(d + '/power.log', 'w').write(o)
    return len(re.findall(r'PSM-003[89]\] Unconnected', o)) if o.count('RESULT') == 2 else None

def look(project, d, tag):
    t0 = time.time(); prepare(project, d); main = clock_name(d); res = {'tag': tag, 'go': False}; end = threading.Event(); threading.Thread(target=early, args=(d, t0, end), daemon=True).start(); atexit.register(end.set)
    for n, (a, z, state) in enumerate((((), 'OpenROAD.ResizerTimingPostCTS', 'openroad-resizertimingpostcts'), (('--from', 'OpenROAD.GlobalRouting'), 'OpenROAD.ResizerTimingPostGRT', 'openroad-resizertimingpostgrt')), 1):
        r, log = flow(d, tag, f'look{n}', *a, '--to', z)
        if r: stop(f'the flow stopped, see {log}\n' + why(log))
        s = last(d, state) + '/state_out.json'; m = json.load(open(s))['metrics']; t = timing(d, s, n)
        say(f'look {n} after {(time.time() - t0) / 60:.1f} min: {m.get("design__instance__count__stdcell")} cells, {100 * float(m.get("design__instance__utilization") or 0):.0f} % of the area'); bad = judge(n, t, main); n == 2 and latches(d, s)
        res[f'look{n}'] = {'minutes': round((time.time() - t0) / 60, 2), 'cells': m.get('design__instance__count__stdcell'), 'timing': t}
        if n == 2:
            g = open(glob.glob(last(d, 'openroad-globalrouting') + '/*.log')[0], errors='replace').read(); full = {a: float(p) for a, p in re.findall(r'^(Metal\d)\s+\d+\s+\d+\s+([\d.]+)%', g, re.M)}; adj = json.load(open(d + '/src/config_merged.json')).get('GRT_LAYER_ADJUSTMENTS') or []; w = max([p for a, p in full.items() if not (len(adj) >= int(a[-1]) and float(adj[int(a[-1]) - 1]) > 0)] or [0])      # a layer that we made smaller on purpose does not count
            i = next((i for i in range(1, len(WIRES)) if w <= WIRES[i][0]), len(WIRES) - 1); (x0, y0), (x1, y1) = WIRES[i - 1], WIRES[i]; x = [float(v) for v in str(json.load(open(d + '/src/config_merged.json')).get('DIE_AREA')).strip('[]').replace(',', ' ').split()]; f = max(0.2, (y0 + (y1 - y0) * (w - x0) / (x1 - x0)) * min(1, (x[2] - x[0]) * (x[3] - x[1]) / 1225257))
            say('   wire layers ' + ', '.join(f'{a} {p:.0f} %' for a, p in full.items() if p) + f'. Drawing will take about {f:.0f} min (+-40 %)'); res['forecast_min'] = round(f, 1); res['layers'] = full
        if bad:
            say(f'NO. Do not draw this chip.'); [say('   ' + HINT[k]) for k in dict.fromkeys(b[0] for b in bad)]; json.dump(res, open(d + '/result.json', 'w'), indent=1); return False
    say('GO.'); res['go'] = True; json.dump(res, open(d + '/result.json', 'w'), indent=1); return True

def draw(d, tag):
    t0 = time.time(); res = json.load(open(d + '/result.json'))
    if not res.get('go'): say('NO: the last look did not say GO.'); return False
    shutil.rmtree(d + '/runs/wokwi/final', ignore_errors=True)       # it holds the numbers of the looks
    g = d + '/src/config_merged.json'; c = json.load(open(g)); c['OPENROAD_THREADS'] = CORES; json.dump(c, open(g, 'w'), indent=1)      # drawing gives every free thread the next piece: here all of them help
    r, log = flow(d, tag, 'draw', '--from', 'OpenROAD.DetailedRouting')
    f = d + '/runs/wokwi/final/metrics.json'
    if not os.path.exists(f) or not glob.glob(d + '/runs/wokwi/final/gds/*.gds'): stop(f'the flow stopped before the layout was finished, see {log}\n' + why(log))
    m = json.load(open(f)); rows = [('wire errors', 'route__drc_errors'), ('antenna errors', 'antenna__violating__nets'), ('LVS errors', 'design__lvs_error__count'), ('setup errors', 'timing__setup_vio__count'), ('hold errors', 'timing__hold_vio__count')]
    say(f'drawn in {(time.time() - t0) / 60:.1f} min'); ok = r == 0
    v = {n: m.get(k) for n, k in rows}; v['cells without power'] = power(d)
    for n, x in v.items(): good = x in (0, '0') or (x is None and n != 'cells without power'); ok &= good; say(f'   {"ok  " if good else "BAD "} {n}: {"not measured" if x is None else x}')
    for c in (SLOW, 'nom_typ_1p20V_25C', FAST): say(f'       {c}: setup {m.get("timing__setup__ws__corner:" + c)}, hold {m.get("timing__hold__ws__corner:" + c)}')
    res['draw'] = {'minutes': round((time.time() - t0) / 60, 2), 'flow_exit': r, **v}; res['precheck'] = p = precheck(d, tag); ok &= p == 'passed'; res['finished'] = ok
    json.dump(res, open(d + '/result.json', 'w'), indent=1); say('FINISHED without errors.' if ok else f'NOT CLEAN, see {log}'); return ok

def precheck(d, tag):
    t = time.time(); top = json.load(open(d + '/src/config_merged.json'))['DESIGN_NAME']; f = d + '/runs/wokwi/final'; p = d + '/precheck'; shutil.rmtree(p, ignore_errors=True); os.makedirs(p); w = p + '/tool'
    shutil.copytree(TOOLS + '/tt', w, symlinks=True, ignore=shutil.ignore_patterns('.git', 'reports')); os.makedirs(w + '/precheck/reports')      # a copy, because it writes into its own folder
    shutil.copy(d + '/info.yaml', p); shutil.copy(f'{f}/gds/{top}.gds', p); shutil.copy(f'{f}/lef/{top}.lef', p); shutil.copy(f'{f}/nl/{top}.nl.v', f'{p}/{top}.v')
    r = subprocess.run([f'{TOOLS}/venv/bin/python', 'precheck.py', '--gds', f'{p}/{top}.gds', '--tech', PDK], cwd=w + '/precheck', env=env(), stdout=open(p + '/log.txt', 'w'), stderr=subprocess.STDOUT); note(tag, 'precheck', t, exit=r.returncode)
    for x in glob.glob(w + '/precheck/reports/results.md'): shutil.copy(x, p)
    bad = [l.strip()[:200] for l in open(p + '/results.md') if re.search('fail|❌', l, re.I)] if os.path.exists(p + '/results.md') else ['the check program itself stopped:', *why(p + '/log.txt').split('\n')[-3:]]
    shutil.rmtree(w, ignore_errors=True); a = 'passed' if r.returncode == 0 else 'FAILED'; say(f'   {"ok " if r.returncode == 0 else "BAD"} official precheck {a}, {(time.time() - t) / 60:.1f} min')
    if r.returncode: [say('       ' + b) for b in bad]
    return a

def init(project):
    f = project + '/src/config.json'; c = json.load(open(f)) if os.path.exists(f) else {}; advice = {**ADVICE, **({'RUN_IRDROP_REPORT': False, 'ERROR_ON_ILLEGAL_OVERLAPS': 0} if c.get('MACROS') else {})}; new = {k: v for k, v in advice.items() if k not in c}; other = {k: (c[k], v) for k, v in ADVICE.items() if k in c and c[k] != v}; c.update(new); json.dump(c, open(f, 'w'), indent=2); say('added: ' + (', '.join(new) or 'nothing, all there')); [say(f'left as it is: {k} = {a}, recommended is {b}') for k, (a, b) in other.items()]

if __name__ == '__main__':
    if len(sys.argv) < 3 or sys.argv[1] not in ('init', 'look', 'draw', 'all', 'show', 'precheck'): sys.exit(__doc__)
    cmd, project = sys.argv[1], os.path.realpath(sys.argv[2]); tag = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(project); d = os.path.join(os.path.realpath(WORK), tag)
    if not re.fullmatch(r'[\w.-]+', tag): sys.exit('TAG: letters, digits, . _ - only')
    if cmd == 'init': init(project); sys.exit(0)
    if cmd == 'show': say(open(d + '/result.json').read()); sys.exit(0)
    if cmd == 'precheck': sys.exit(0 if precheck(d, tag) == 'passed' else 1)
    alone(d); tidy(d); ok = look(project, d, tag) if cmd in ('look', 'all') else True
    if ok and cmd in ('draw', 'all'): ok = draw(d, tag)
    sys.exit(0 if ok else 1)
