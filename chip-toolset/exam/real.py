"""Part 5, the real chip: reads the folder of a finished LibreLane run and the result of the Tiny Tapeout precheck. All of these are must-haves.
SPDX-License-Identifier: Apache-2.0"""
import glob, json, os, re


def find_run(path):
    """the folder that holds final/metrics.json: the run itself, or somewhere below"""
    for p in (path, *sorted(glob.glob(os.path.join(path, '*'))), *sorted(glob.glob(os.path.join(path, 'runs', '*')))):
        if os.path.exists(os.path.join(p, 'final', 'metrics.json')): return p
    return None


def read(run, precheck=None, folder=None):
    """-> dict(checks=[(name, True / False / None, text)], clock=MHz that the layout was made for, notes=[...])"""
    d = find_run(run); out = dict(checks=[], clock=None, notes=[]); add = lambda n, ok, t='': out['checks'].append((n, ok, str(t)))
    if not d: add('a finished layout', False, f'no final/metrics.json in {run}'); return out
    m = json.load(open(os.path.join(d, 'final', 'metrics.json'))); g = lambda k: m.get(k)
    def zero(name, *keys):
        v = [(k, g(k)) for k in keys if g(k) is not None]; add(name, bool(v) and all(x == 0 for _, x in v), ', '.join(f'{k} = {x}' for k, x in v) or 'not in the report')
    zero('no wire errors', 'route__drc_errors'); zero('no antenna errors', 'antenna__violating__nets', 'antenna__violating__pins'); zero('the layout equals the netlist (LVS)', 'design__lvs_error__count')
    zero('no pin left open', 'design__critical_disconnected_pin__count')
    if g('klayout__drc_error__count') is not None: zero('no KLayout DRC errors', 'klayout__drc_error__count')
    corners = sorted({k.split('corner:')[1] for k in m if k.startswith('timing__setup_vio__count__corner:')}); kinds = {w for w in ('slow', 'typ', 'fast') if any(w in c for c in corners)}
    add('timing measured in three corners', len(kinds) == 3, ', '.join(corners) or 'none')
    for c in corners:
        s, h = g(f'timing__setup_vio__count__corner:{c}'), g(f'timing__hold_vio__count__corner:{c}'); add(f'setup and hold, {c}', s == 0 and h == 0, f'{s} setup, {h} hold violations; reserve {g(f"timing__setup__ws__corner:{c}"):.3f} / {g(f"timing__hold__ws__corner:{c}"):.3f} ns')
    for f in glob.glob(os.path.join(d, 'final', 'sdc', '*.sdc')):
        x = re.search(r'create_clock[^\n]*-period\s+([0-9.]+)[^\n]*get_ports\s+\{?clk\}?', open(f).read())
        if x: out['clock'] = 1000 / float(x[1])
    out['notes'].append(f'the layout was made for {out["clock"]:.1f} MHz' if out['clock'] else 'the clock of the layout was not found')
    for k in ('design__max_slew_violation__count', 'design__max_cap_violation__count', 'design__power_grid_violation__count', 'magic__drc_error__count', 'magic__illegal_overlap__count'):
        if g(k): out['notes'].append(f'{k} = {g(k)} (not a must-have, but the write-up should explain it)')
    # does this layout belong to this chip?
    if folder:
        try: files = json.load(open(os.path.join(d, 'resolved.json'))).get('VERILOG_FILES') or []
        except (OSError, ValueError): files = []
        diff = []; seen = 0
        for f in files:
            mine = os.path.join(folder, 'src', os.path.basename(f))
            f = f if os.path.exists(f) else os.path.join(d, '..', '..', 'src', os.path.basename(f))
            if os.path.exists(f) and os.path.exists(mine): seen += 1; diff += [os.path.basename(f)] if open(f, 'rb').read() != open(mine, 'rb').read() else []
            elif not os.path.exists(mine): diff.append(os.path.basename(f))
        add('the layout was made from this Verilog', (not diff) if seen else None, f'different: {", ".join(diff)}' if diff else f'{seen} files are equal' if seen else 'the Verilog of the layout was not found')
    if precheck is None:
        c = [p for p in (os.path.join(d, 'results.md'), os.path.join(d, '..', '..', 'precheck', 'results.md')) if os.path.exists(p)]; precheck = c[0] if c else None
    if precheck and os.path.isdir(precheck): precheck = os.path.join(precheck, 'results.md')
    if precheck and os.path.exists(precheck):
        rows = re.findall(r'^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$', open(precheck).read(), re.M); rows = [(a, b) for a, b in rows if a not in ('Check',) and not a.startswith('-')]
        bad = [a for a, b in rows if '✅' not in b]; add('Tiny Tapeout precheck', bool(rows) and not bad, f'{len(rows) - len(bad)} of {len(rows)} checks passed' + (f', not: {", ".join(bad)}' if bad else ''))
    else: add('Tiny Tapeout precheck', None, 'no results.md given (--precheck)')
    return out


def verdict(r):
    """'passed', 'failed' or 'not judged yet'"""
    s = [ok for _, ok, _ in r['checks']]; return 'failed' if False in s else 'not judged yet' if None in s else 'passed'
