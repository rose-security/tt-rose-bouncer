"""The first steps of docs/info.md, exactly as they are written there, and the host library. The line has no pull-up: it rests at the wrong level.
SPDX-License-Identifier: Apache-2.0"""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'host'))
from board import *
import json, subprocess, bouncer
R = os.path.join(HERE, '..'); bad = 0
def check(name, got, want):
    global bad; ok = got == want; bad += not ok; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {got}\n   want {want}'))
def js(*a): return json.loads(subprocess.run([sys.executable, os.path.join(R, 'tools', 'basm.py'), '--json', os.path.join(R, 'programs', a[0]), *a[1:]], capture_output=True, text=True, check=True).stdout)
def one():
    b = Board(); c = b.chip(60, 0); b.pulldown('d'); c.wire('uio0', 'd'); return b, c

text = open(os.path.join(R, 'docs', 'info.md')).read(); uart = js('uart.bn', 'BAUD=115200')
for name in ('uart', 'gate'):
    b, c = one(); lines = re.search(rf'```bouncer {name}\n(.*?)```', text, re.S)[1].strip().split('\n')
    for l in lines:
        m = re.match(r'(read|write) +(\w) (\w{3}) (->)? *((?:[0-9A-F]+ )+|PROGRAM )', l + ' '); assert m, l
        s, a, w = int(m[2], 16), int(m[3], 16), uart['words'] if m[5] == 'PROGRAM ' else [int(x, 16) for x in m[5].split()]
        if m[1] == 'write': c.write(s, a, *w); b.run(100 if s == 1 else 1)
        else: check(f'info.md, {name}: {l[:24]}', c.read(s, a), w[0])
def bytes_of(got): return bytes(v for t, v, f in got)
for guard in (False, True):
    b, c = one(); chip = bouncer.Bouncer(c.spi, guard); n = 'host/bouncer.py' + ', with guard' * guard + ': '; msg = b'More than eight bytes'
    chip.load(0, uart, 'A', {'d': 0}); chip.load(1, uart, 'B', {'d': 0}); chip.start(0, 1); chip.send(0, msg); got = chip.receive(1); b.run(900)
    got += chip.receive(1); check(n + 'UART', got, [('data', v, '') for v in msg]); s = chip.status(1); check(n + 'status', (s['run'], s['received'], s['alert'], s['halted']), (1, 0, 0, 0))
    chip.load(2, uart, 'listen', {'d': 0}, rules=[('deny', 'data', 0x41), ('deny', 'data', 0x60, 0xF0)]); chip.start(2); chip.send(0, b'0A1c'); b.run(500)
    check(n + 'rules', chip.receive(2), [('data', 0x30, ''), ('data', 0x41, 'x'), ('data', 0x31, ''), ('data', 0x63, 'x')])
    try: chip.load(3, dict(uart, words=uart['words'][:-1]), 'A', {'d': 0}); r = 'accepted'
    except ValueError: r = 'refused'
    check(n + 'a damaged program', r, 'refused' if guard else 'accepted')
    if guard:
        c.write(1, 3 << 8 | 7, 0)
        try: chip.start(3); r = 'started'
        except OSError: r = 'refused'
        check(n + 'and start it anyway', r, 'refused')
    else:
        try: chip.send(3, bytes(9)); r = 'waits for ever'
        except OSError: r = 'error'
        check(n + 'send to a stopped core', r, 'error')
try: bouncer.Bouncer(lambda d: bytes(len(d))); r = 'found'
except OSError: r = 'error'
check('no chip', r, 'error'); print(f'first steps: {bad} problems'); sys.exit(bad > 0)
