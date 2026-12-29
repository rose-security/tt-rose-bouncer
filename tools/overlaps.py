#!/usr/bin/env python3
"""Where are the "illegal overlaps" that Magic counts in the finished layout?   SPDX-License-Identifier: Apache-2.0
  python3 tools/overlaps.py <run folder of LibreLane>     needs $PDK_ROOT for the size of the SRAM
Expected: all of them inside the four SRAMs, where the added power stripes (metal 4) cross the area that the SRAM's outline marks as blocked."""
import collections, glob, os, re, sys
one = lambda p: (sorted(glob.glob(p, recursive=True)) or sys.exit(f'not found: {p}'))[-1]
D = one(sys.argv[1] + '/*-magic-spiceextraction'); t = open(D + '/feedback.txt').read(); u = float(open(D + '/cif_scale.txt').read().split()[0])
box = [tuple(float(x) * u for x in m) for m in re.findall(r'^box (\S+) (\S+) (\S+) (\S+)', t, re.M)]; why = collections.Counter(re.findall(r'feedback add "([^"]*)', t))
W, H = map(float, re.search(r'SIZE ([\d.]+) BY ([\d.]+)', open(one(os.environ['PDK_ROOT'] + '/**/RM_IHPSG13_1P_256x32_c2_bm_bist.lef')).read()).groups())
sram = [(m[0].replace('\\', ''), int(m[1]) / 1000, int(m[2]) / 1000) for m in re.findall(r'- (\S+) RM_IHPSG13_1P_256x32\S* .*?FIXED \( (\d+) (\d+) \)', open(one(sys.argv[1] + '/final/def/*.def')).read())]
n = collections.Counter(next((s for s, x, y in sram if x <= a and c <= x + W and y <= b and d <= y + H), 'outside') for a, b, c, d in box)
for k, v in why.items(): print(f'{v:4d}  {k}')
for s, x, y in sram: print(f'{n[s]:4d}  inside {s} ({x:.2f} {y:.2f} to {x + W:.2f} {y + H:.2f} um)')
print(f'{n["outside"]:4d}  outside the SRAMs'); sys.exit(n['outside'] > 0)
