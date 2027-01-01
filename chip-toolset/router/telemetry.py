#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""telemetry.py LOG [PICTURE.svg]: where did the router spend its time? Reads the log of a run with `set_debug_level DRT autotuner 1` and "ROUND n END" lines.
Per round: tiles worked on, processor time, how much of it went into tiles that had no mistake before and none after, the slowest tile, and what more processors could still bring."""
import collections, re, sys
t = re.sub(r'\s+', ' ', open(sys.argv[1], errors='replace').read()); W = re.compile(r'worker \(([\d.]+) ([\d.]+)\) \(([\d.]+) ([\d.]+)\) time ([\d.e-]+) prev_#DRVs (\d+) curr_#DRVs (\d+)')
parts = re.split(r'ROUND (\d+) END', t); R = [(int(parts[i + 1]), [tuple(map(float, w)) for w in W.findall(parts[i])]) for i in range(0, len(parts) - 1, 2)]
heat = collections.Counter(); hits = collections.Counter(); tot = clean = 0
print('round  tiles  processor s  clean tiles: share of tiles / of time   slowest tile s   10 slowest tiles: share of time')
for n, w in R:
    if not w: print(f'{n:5d}  nothing recorded'); continue
    cpu = sum(x[4] for x in w); c = [x for x in w if x[5] == 0 and x[6] == 0]; cc = sum(x[4] for x in c); s = sorted((x[4] for x in w), reverse=True); tot += cpu; clean += cc if n > 2 else 0
    print(f'{n:5d} {len(w):6d} {cpu:12.1f}  {100 * len(c) / len(w):10.0f} % / {100 * cc / max(cpu, 1e-9):3.0f} % {s[0]:24.2f} {100 * sum(s[:10]) / max(cpu, 1e-9):24.0f} %')
    for x in w: k = (round((x[0] + x[2]) / 2 / 50), round((x[1] + x[3]) / 2 / 50)); heat[k] += x[4]; hits[k] += x[6] if n == R[-1][0] else 0
print(f'all: {tot / 60:.1f} processor minutes')
top = heat.most_common(12); print('the busiest places (50 x 50 um):', ', '.join(f'({k[0] * 50},{k[1] * 50}) {v / tot * 100:.1f} %' for k, v in top))
if len(sys.argv) > 2 and heat:
    X, Y, m = max(k[0] for k in heat) + 1, max(k[1] for k in heat) + 1, max(heat.values()); z = max(6, min(40, 1100 // X)); o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{X * z + 40}" height="{Y * z + 90}" font-family="Helvetica, Arial"><rect width="100%" height="100%" fill="#fff"/><text x="20" y="28" font-size="18" font-weight="700" fill="#1d2430">Where the router spends its time</text><text x="20" y="50" font-size="13" fill="#5a6475">each square is 50 x 50 um of the chip, dark = much processor time</text>']
    for (x, y), v in heat.items(): a = (v / m) ** .6; o.append(f'<rect x="{20 + x * z}" y="{66 + (Y - 1 - y) * z}" width="{z - 1}" height="{z - 1}" fill="rgb({int(250 - 60 * a)},{int(240 - 200 * a)},{int(228 - 190 * a)})"/>')
    open(sys.argv[2], 'w').write('\n'.join(o) + '</svg>')
