#!/usr/bin/env python3
"""Lists every place where two clocks meet. Reads a netlist of gates (after synthesis):  python3 tools/cdc.py netlist.nl.v
A flip-flop belongs to the clock port that its clock pin comes from. For each one, all sources of its data are searched:
other flip-flops, latches, memories and pins. A source from another clock, or a pin without one, is a crossing."""
import re, sys, collections
s = open(sys.argv[1]).read()
norm = lambda n: re.sub(r'\s+', '', n.replace('\\', ''))
drv, cells, alias = {}, {}, {}
OUT = {'X', 'Y', 'Z', 'Q', 'Q_N', 'GCLK', 'L_HI', 'L_LO'}
for m in re.finditer(r'^\s*(sg13\w+|RM_\w+)\s+(\\\S+|\w+)\s*\((.*?)\);', s, re.S | re.M):
    c, n, b = m.group(1), norm(m.group(2)), m.group(3)
    pins = {a: norm(x) for a, x in re.findall(r'\.(\w+)\s*\(((?:\{[^}]*\})|[^()]*)\)', b)}
    cells[n] = (c, pins)
    for a, x in pins.items():
        if a in OUT or a == 'A_DOUT':
            for y in x.strip('{}').split(','): drv[y] = n
for a, b in re.findall(r'^\s*assign\s+(\S+(?:\s\[\d+\])?)\s*=\s*(\S+(?:\s\[\d+\])?)\s*;', s, re.M): alias[norm(a)] = norm(b)
def res(n):
    while n in alias and n not in drv: n = alias[n]
    return n
seq = lambda c: 'dfr' in c or 'dlh' in c or 'dll' in c or 'sdf' in c or c.startswith('RM_')
def kind(c): return 'memory' if c.startswith('RM_') else 'latch' if 'dl' in c and 'dly' not in c else 'ff'
def root(net):                                             # the ports a clock pin comes from
    seen, todo, r = set(), [res(net)], set()
    while todo:
        n = res(todo.pop())
        if n in seen: continue
        seen.add(n)
        if n not in drv:
            if not n.startswith("1'"): r.add(n)
            continue
        c, p = cells[drv[n]]
        if seq(c): continue
        todo += [p['CLK']] if 'lgcp' in c else [x for a, x in p.items() if a not in OUT]
    return frozenset(r)
ck = {n: root(p.get('CLK') or p.get('CLK_N') or p.get('GATE') or p.get('GATE_N') or p.get('A_CLK')) for n, (c, p) in cells.items() if seq(c)}
def name(n):
    c, p = cells[n]; return kind(c) + ' ' + (p.get('Q') or p.get('Q_N') or n)
def sources(net):
    seen, todo, r = set(), [net], set()
    while todo:
        n = res(todo.pop())
        if n in seen: continue
        seen.add(n)
        if n not in drv:
            if not re.match(r"\d*'|^$", n): r.add(('pin', n))
            continue
        i = drv[n]; c, p = cells[i]
        if seq(c): r.add(('cell', i))
        else: todo += [x for a, x in p.items() if a not in OUT]
    return r
short = lambda n: re.sub(r'\[\d+\]$', '[*]', n)
print('clocks:', dict(collections.Counter(' + '.join(sorted(v)) for v in ck.values())))
found = collections.Counter()
for n, (c, p) in cells.items():
    if not seq(c): continue
    for pin, net in p.items():
        if pin in OUT or pin in ('CLK', 'CLK_N', 'GATE', 'GATE_N', 'A_CLK', 'A_DOUT') or pin.startswith('A_BIST'): continue
        for y in net.strip('{}').split(','):
            for k, x in sources(y):
                if k == 'pin' and x == 'rst_n': continue
                if k == 'cell' and ck[x] == ck[n]: continue
                src = f'pin {x}' if k == 'pin' else name(x) + ' (' + '+'.join(sorted(ck[x])) + ')'
                found[(short(src) if k == 'cell' else src, short(name(n)), '+'.join(sorted(ck[n])), pin)] += 1
group = collections.defaultdict(set)
for (a, b, d, pin), k in found.items(): group[d, f'{b}.{pin}'].add(re.sub(r' \(.*| (?=\()', '', re.sub(r'\[\d+\]', '', a)))
# First flip-flops of the synchronisers. sk may hear a spike, because several signals meet in front of it: it only counts with two equal samples.
# act_s is followed by `opened`. hi is a chain of three that cs_n clears.
FIRST = ('u_cl.s1', 'u_cl.u1', 'u_gate.sa', 'u_gate.sc', 'u_gate.sk', 'u_gate.act_s', 'u_gate.hi', 'u_eth.n1')
bad = 0
for (d, b), a in sorted(group.items()):
    if d == 'clk':                                         # into the main clock: only a synchroniser, or the log's data (held still by its handshake)
        ok = any(f' {f}[' in f' {b}' or f' {f}.' in f' {b}' for f in FIRST) or ('u_log.mem' in b and a <= {'ff log_data', 'ff u_gate.lbad'})
    else:                                                  # into the gate: settings that only change while the gate is closed, its own pins, and hi:
                                                           # it falls with cs_n itself. A clock that comes before all this has settled ends the frame (check `soon`)
        ok = all(x.split()[1] in ('ui_in', 'gmode', 'rn', 'chk_cmd', 'chk_en', 'region', 'fine', 'g_act', 'u_gate.act', 'u_gate.allow', 'u_gate.hi') for x in a)
    bad += not ok
    if not ok or '-v' in sys.argv: print('ok ' if ok else 'BAD', f'{b} ({d}) <- {", ".join(sorted(a))}')
print(f'{len(group)} places where clocks meet, {bad} bad'); sys.exit(bad > 0)
