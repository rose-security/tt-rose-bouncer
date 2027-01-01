#!/usr/bin/env python3
"""place.py: writes the places of all memories and their power lines into src/config.json.   SPDX-License-Identifier: Apache-2.0

  place.py PROJECT 256x32 c0.prog.sram c0.data.sram 'core[1].mem.sram' ...

The first row lies at the bottom, what does not fit goes to the top. The pins look at the logic in the middle. The names are the ways to the memories in your Verilog, from the top module on.
Needs $CHIP_TOOLS with pdk/. Run it again after every change of the names or of `tiles` in info.yaml: it replaces what it wrote before."""
import glob, json, os, re, sys
if len(sys.argv) < 4: sys.exit(__doc__)
p, size, names = sys.argv[1], sys.argv[2], sys.argv[3:]
if any(re.search(r'\s', n) for n in names) or len(set(names)) < len(names): sys.exit('each name is a word of its own, and there is no name twice')
T = os.path.expanduser(os.environ.get('CHIP_TOOLS', '~/tt-build')); LIB = 'libs.ref/sg13cmos5l_sram'
lef = glob.glob(f'{T}/pdk/ihp-sg13cmos5l/{LIB}/lef/RM_IHPSG13_1P_{size}_*.lef')
if len(lef) != 1: sys.exit('no such memory: ' + size + '. There are: ' + ', '.join(sorted({os.path.basename(x).split('_')[3] for x in glob.glob(f'{T}/pdk/ihp-sg13cmos5l/{LIB}/lef/RM_IHPSG13_1P_*.lef')})))
block = os.path.basename(lef[0])[:-4]; w, h = map(float, re.search(r'SIZE\s+([\d.]+)\s+BY\s+([\d.]+)', open(lef[0]).read()).groups())
tiles = re.search(r'^\s*tiles:\s*"?(\d+x\d+)', open(p + '/info.yaml').read(), re.M)[1]; die = [float(v) for v in re.search(rf'^{tiles}:\s*"([^"]+)"', open(f'{T}/tt/tech/ihp-sg13cmos5l/tile_sizes.yaml').read(), re.M)[1].split()]; W, H = die[2], die[3]
STEP = 11.24                                                              # the power columns of a memory repeat after 11.24 um: on this grid they meet the chip's own power lines
pitch = -int(-(w + 10) // STEP) * STEP; row = int((W - 6.72 - w) // pitch) + 1 if W > w + 6.72 else 0      # at least 10 um between two memories
if row > 1: pitch = int((W - 6.72 - w) / (row - 1) / STEP) * STEP
cols = [round(3.36 + i * pitch, 2) for i in range(row)]
top = [x for x in reversed(cols) if x > 215]                             # the chip's pins are at the top edge, x = 30 to 191 um. A memory there would cover them
if len(names) > len(cols) + len(top) or H < (2 if len(names) > row else 1) * (h + 60): sys.exit(f'{len(names)} memories of {w:.0f} x {h:.0f} um do not fit on {tiles} tiles ({W:.0f} x {H:.0f} um). Room for {len(cols) + len(top) if H >= 2 * (h + 60) else len(cols) if H >= h + 60 else 0}')
# both rows use the same columns: the power lines over a memory run through the whole height and would cut through one that sits a little beside
spots = [(x, 3.78, 'FS') for x in cols] + [(x, round(int((H - h - 3.78) / 3.78) * 3.78, 2), 'N') for x in top]
place = {n: {'location': [x, y], 'orientation': o} for n, (x, y, o) in zip(names, spots)}
f = p + '/src/config.json'; c = json.load(open(f)); d = f'pdk_dir::{LIB}'
lib = {f'*_{a}_*': [f'{d}/lib/{os.path.basename(x)}'] for a in ('typ', 'fast', 'slow') for x in glob.glob(f'{T}/pdk/ihp-sg13cmos5l/{LIB}/lib/{block}_{a}_*.lib')[:1]}
c['MACROS'] = {block: {'instances': place, 'gds': [f'{d}/gds/{block}.gds'], 'lef': [f'{d}/lef/{block}.lef'], 'lib': lib}}
esc = lambda n: n.replace('.', r'\.').replace('[', r'\\?\[').replace(']', r'\\?\]')      # LibreLane reads the names as search patterns
c['PDN_MACRO_CONNECTIONS'] = [f'{esc(n)} VPWR VGND {v} VSS!' for n in names for v in ('VDD!', 'VDDARRAY!')]; json.dump(c, open(f, 'w'), indent=2)
print(f'{block}, {w:.0f} x {h:.0f} um, on {tiles} tiles:'); [print('  ', n, *v['location'], v['orientation']) for n, v in place.items()]
