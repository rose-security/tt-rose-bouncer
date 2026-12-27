"""Is every power shape and every supply pin in the finished layout connected?   SPDX-License-Identifier: Apache-2.0
  python3 tools/power_check.py <run folder of LibreLane, or layout.odb>     needs docker, takes seconds
Geometry only, from the final database: shapes of one net that touch on a layer, or are joined by a via, form one island.
Every island must hold a power pin of the tile, every supply pin of every cell and SRAM must touch its own net, and the two nets must not touch.
OpenROAD's own voltage-drop report does not see the stripes that ExtendPowerStripes puts over the SRAMs."""
import glob, os, subprocess, sys
from collections import defaultdict
try: import odb
except ImportError:                                            # normal Python: start again inside OpenROAD
    if len(sys.argv) != 2: sys.exit(__doc__)
    p = os.path.realpath(sys.argv[1]); p = p if os.path.isfile(p) else (glob.glob(p + '/final/odb/*.odb') or sys.exit('no final/odb/*.odb in ' + p))[0]
    r = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '-v', f'{p}:/l.odb:ro', '-v', f'{os.path.realpath(__file__)}:/p.py:ro', 'ghcr.io/librelane/librelane:3.1.0',
                        'openroad', '-exit', '-no_splash', '-python', '/p.py', '/l.odb'], capture_output=True, text=True)
    print(r.stdout[r.stdout.find('VPWR:'):] if 'VPWR:' in r.stdout else r.stdout + r.stderr, end=''); sys.exit(not r.stdout.rstrip().endswith('\n0 problems'))
db = odb.dbDatabase.create(); odb.read_db(db, sys.argv[1]); block = db.getChip().getBlock(); U = block.getDbUnitsPerMicron(); G = 10 * U; bad = 0
def rect(b, x=0, y=0): return (b.xMin() + x, b.yMin() + y, b.xMax() + x, b.yMax() + y)
def meet(a, b): return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]
class Net:
    def __init__(s, net):
        s.shape, s.up, s.grid, s.pins = [], [], defaultdict(list), []
        for w in net.getSWires():
            for b in w.getWires():
                if not b.isVia(): s.add(b.getTechLayer().getName(), rect(b)); continue
                v = b.getBlockVia() or b.getTechVia(); x, y = b.getViaXY(); ids = [s.add(c.getTechLayer().getName(), rect(c, x, y)) for c in v.getBoxes()]
                for i in ids[1:]: s.join(ids[0], i)
        for t in net.getBTerms(): s.pins += [(b.getTechLayer().getName(), rect(b)) for p in t.getBPins() for b in p.getBoxes()]
    def root(s, i):
        while s.up[i] != i: s.up[i] = s.up[s.up[i]]; i = s.up[i]
        return i
    def join(s, a, b): s.up[s.root(a)] = s.root(b)
    def cells(s, l, r): return ((l, x, y) for x in range(r[0] // G, r[2] // G + 1) for y in range(r[1] // G, r[3] // G + 1))
    def touch(s, l, r): return {i for c in s.cells(l, r) for i in s.grid.get(c, ()) if meet(s.shape[i][1], r)}
    def add(s, l, r):
        n = len(s.shape); hit = s.touch(l, r); s.shape.append((l, r)); s.up.append(n)
        for c in s.cells(l, r): s.grid[c].append(n)
        for i in hit: s.join(n, i)
        return n
nets = {n: Net(block.findNet(n)) for n in ('VPWR', 'VGND')}
for n, s in nets.items():
    fed = {s.root(i) for l, r in s.pins for i in s.touch(l, r)}; isl = {s.root(i) for i in range(len(s.shape))}; loose = isl - fed; bad += len(loose)
    print(f'{n}: {len(s.shape)} shapes, {len(s.pins)} tile pins, {len(isl)} island(s), {len(loose)} without a tile pin')
short = sum(1 for l, r in nets['VPWR'].shape if nets['VGND'].touch(l, r)); bad += short; print(f'VPWR shapes that touch VGND: {short}')
count, fail, ram = defaultdict(int), [], defaultdict(lambda: [0, 0])
for inst in block.getInsts():
    big = inst.getMaster().isBlock()
    for it in inst.getITerms():
        m = it.getMTerm()
        if m.getSigType() not in ('POWER', 'GROUND'): continue
        net = it.getNet(); name = net.getName() if net else None; count[name] += 1
        want = 'VPWR' if m.getSigType() == 'POWER' else 'VGND'; other = nets['VGND' if want == 'VPWR' else 'VPWR']; ok = 0; rs = [(l.getName(), rect(r)) for l, r in it.getGeometries()]
        for l, r in rs:
            hit = bool(nets[want].touch(l, r)); ok += hit
            if other.touch(l, r): fail.append(f'{inst.getName()}/{m.getName()} touches the wrong net at {[v / U for v in r]} {l}')
            if big: k = ram[inst.getName(), m.getName(), l]; k[0] += hit; k[1] += 1
        if name != want or not ok: fail.append(f'{inst.getName()}/{m.getName()} net {name}, {ok} of {len(rs)} shapes touch {want}')
print('supply pins of cells and SRAMs:', dict(count))
for (i, p, l), (a, b) in sorted(ram.items()): print(f'  {i}/{p} {l}: {a} of {b} shapes touch the grid')
for f in fail[:20]: print('  FAIL', f)
bad += len(fail); print(f'{bad} problems'); sys.exit(bad > 0)
