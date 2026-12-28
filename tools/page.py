#!/usr/bin/env python3
"""Draws the signals and the numbers on the web page (docs/demo/index.html) from recordings of the Verilog.   SPDX-License-Identifier: Apache-2.0
  python3 tools/page.py            records and puts them into the page     (needs make -C sim board, Icarus Verilog and sigrok-cli; about 20 seconds)
  python3 tools/page.py --check    records again and compares

Three recordings: eight languages, each spoken by complete chips on one bus; "erase all" at the flash gate; 1500 messages from a hostile controller to a
flash memory, without the chip and with it."""
import os, re, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); os.chdir(ROOT); OUT = 'docs/demo/index.html'; FRAMES, WIDE = 1500, 50
DEF = ['-g2012', '-DBN_BEHAV_MEM', '-DBN_BEHAV_ICG', '-DBN_GATE_TIMING']; CHIP = ['project', 'bn_cluster', 'bn_core', 'bn_eth', 'bn_fifo', 'bn_gate', 'bn_host', 'bn_mem']
# setup in test/languages.py: (wire, number of edges, room before and after in us (None: 3 %), the bytes behind the sentence on the page)
TALK = {
    'morse':  ('key', 18, None, [0b1000, 0b1111, 0b1000]),                     # a 1 and then the signs: S O S
    'ir-nec': ('d', 68, None, [4, 251, 8, 247]),                               # device 4, button 8
    'snes':   ('d', 4, (48, 78), [0xEF, 0x7F]),                                # 0 = pressed, in this order: B Y Select START up down left right, A X L R
    'ws2812': ('d', 96, None, [0x12, 0x80, 0xFF, 0x00, 0x55, 0xAA]),           # green, red, blue: #8012ff and #5500aa
    'midi':   ('d', 22, None, [0x90, 60, 100, 0x80, 60, 0]),                   # note 60 on, note 60 off
    'hcsr04': ('echo', 4, None, None),                                         # 58 us for each cm, measured below
    'dht22':  ('d', 86, None, [652 >> 8, 652 & 255, 351 >> 8, 351 & 255]),     # tenths
    'can':    ('c', 32, None, [1445 >> 3, (1445 & 7) << 2, 3, 0, 255, 60])}    # identifier 1445, 3 bytes
def sh(*a): return subprocess.run(a, check=True, capture_output=True, text=True).stdout

def wave(t, t0, t1, v=0, end=1000):
    """times of the edges -> a line in a box of 1000 x 30, which the page stretches"""
    d = f'M0 {2 if v else 28}'
    for x in t: v ^= 1; d += f'H{(x - t0) / (t1 - t0) * 1000:.1f}V{2 if v else 28}'
    return f'<path d="{d}H{end}"/>'

def language(name):
    sys.path.insert(0, 'test'); sys.argv = ['page', '-w']; import run, languages                # -w: keep the recording
    L = next(x for x in languages.ALL if x['name'] == name); r = run.play(L, False); wire, n, room, says = TALK[name]
    if r['err']: raise SystemExit(f'{name}: {r["err"]}')
    if says and [v for t, v in L['want']][:len(says)] != says: raise SystemExit(f'{name} says something else now: change the sentence on the page')
    e = r['trace'].edges(wire); t = [x / 1000 for x, _ in e[1:n + 1]]
    if name == 'hcsr04' and [round((b - a) / 58) for a, b in (t[:2], t[2:])] != [10, 44]: raise SystemExit('the distances are not 10 and 44 cm')
    a, b = room or [(t[-1] - t[0]) * .03] * 2; return name, wave(t, t[0] - a, t[-1] + b, e[0][1])

def gate(d):
    """"erase all" (C7): the clock of the computer and the clock of the memory, forbidden, and what the memory would hear if it were allowed"""
    sh('iverilog', *DEF, '-o', f'{d}/one', 'sim/tb_demo.v', 'src/bn_gate.v'); r = {}
    for l in sh('vvp', f'{d}/one').split('\n'):
        w = l.split()
        if w[:1] in (['computer'], ['memory']): r.setdefault((w[0], w[1]), []).append(int(w[2]))
    c, m, free = r['computer', '0'], r['memory', '0'], r['memory', '1']; x = lambda t: t / 17600 * 1000
    if (len(c), len(m), len(free)) != (16, 14, 16): raise SystemExit(f'pulses: {len(c) / 2} {len(m) / 2} {len(free) / 2}')
    a, b = free[-2:]; at = lambda e: [f'{(x(p) + x(q)) / 20:.1f}' for p, q in zip(e[::2], e[1::2])]; num = lambda l: ''.join(f'<b style="left:{p}%">{i + 1}</b>' for i, p in enumerate(l))
    return {'computer': wave(c, 0, 17600), 'memory': f'<path class="ghost" d="M{x(a):.1f} 28V2H{x(b):.1f}V28"/>' + wave(m, 0, 17600), 'pulses': num(at(c)), 'heard': num(at(m)) + f'<b class="held" style="left:{at(free)[-1]}%">8</b>'}

def attack(d, name, *a):
    sh('iverilog', *DEF, *a, '-o', f'{d}/{name}', 'sim/tb_gate.v', *[f'src/{x}.v' for x in CHIP]); o = sh('vvp', f'{d}/{name}', '+seed=1', f'+frames={FRAMES}', '+list')
    hit = [int(x) for x in re.findall(r'^BROKEN (\d+)', o, re.M)]; s = set(hit); p = ''; i = 0
    while i < FRAMES:                                           # squares side by side become one line
        n = 0
        while i + n in s and (n == 0 or (i + n) % WIDE): n += 1
        if n: p += f'M{i % WIDE} {i // WIDE}.5h{n}'
        i += n or 1
    return len(hit), f'<path d="{p}"/>' if p else '', re.search(r'^LAST (.*)', o, re.M)[1], re.search(r'(\d+) wrong', o)[1]

def record():
    with tempfile.TemporaryDirectory() as d, ProcessPoolExecutor(min(8, os.cpu_count() or 4)) as p:
        g = p.submit(gate, d); no = p.submit(attack, d, 'without', '-DNO_CHIP'); yes = p.submit(attack, d, 'with'); r = dict(p.map(language, TALK)); r.update(g.result()); no, yes = no.result(), yes.result()
    if no[2] != yes[2]: raise SystemExit('the two runs did not have the same attacks')
    if yes[3] != '0': raise SystemExit('the chip damaged a clean message')
    r.update(without=no[1], within=yes[1], n0=f'{no[0]:,}', n1=str(yes[0]), setups=re.search(r'(\d+) tested setups', open('docs/LANGUAGES.md').read())[1]); return r

if __name__ == '__main__':
    check = '--check' in sys.argv; r = record(); page = open(OUT).read(); SLOT = r'<!--([\w-]+)-->(.*?)<!--/-->'; old = re.findall(SLOT, page, re.S)
    if sorted({k for k, _ in old}) != sorted(r): sys.exit(f'places on the page: {sorted(k for k, _ in old)}, recordings: {sorted(r)}')
    if check:                                                   # another version of the simulator may start the chips in another state: 0.05 % of the width is allowed
        num = r'\d+(?:\.\d+)?'; same = lambda a, b: re.sub(num, '#', a) == re.sub(num, '#', b) and all(abs(float(x) - float(y)) <= .5 for x, y in zip(re.findall(num, a), re.findall(num, b)))
        bad = [k for k, v in old if not same(v, r[k])]; print(f'FAIL not what the Verilog does: {bad}' if bad else f'ok   {len(old)} places on the page show what the Verilog does'); sys.exit(bool(bad))
    open(OUT, 'w').write(re.sub(SLOT, lambda m: f'<!--{m[1]}-->{r[m[1]]}<!--/-->', page, flags=re.S)); print(f'{len(old)} places filled. Forbidden commands in the memory: {r["n0"]} without the chip, {r["n1"]} with it, of {FRAMES} messages')
