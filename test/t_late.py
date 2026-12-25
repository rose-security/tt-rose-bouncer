"""The strict mark (docs/SPEC.md section 3): a program that misses its time lets go of the wires and stops."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'sim'))
from board import *
def check(name, got, want):
    ok = got == want; print(('ok   ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {got}\n   want {want}')); check.bad += not ok
check.bad = 0
GOOD, STOP = (0, 0, 0), (1, 1, 1)

def flags(c):
    s = c.status(0); return s['halted'], s['alert'], s['late']

def case(name, body, want, drives=None, held=False):
    """one chip, one pin; held: another party holds the wire low until long after the time of the instruction"""
    b = Board(); c = b.chip(60, 0); c.wire('uio0', 'd')
    p = assemble('.name late\n.pins d\n.idle1 d\n' + ('.od d\n' if held else '') + 'sys frame\n' + body)
    if held: b.ext('d', 0)
    c.load(0, p, A, {'d': 'd'}); b.run(6); got = [flags(c)]
    if held: b.ext('d', None); b.run(2); got.append(flags(c)); want = [GOOD, want]
    else: want = [want]
    if drives is not None: got.append(c.read(2, 1) >> 16 & 1); want.append(drives)
    check(name, got, want)

if __name__ == '__main__':
    end = 'e: jmp e\n'; wait = 'sys clr0\n'                                    # one clock each; T = 1 right after the event
    for i, keeps in (('tick', 0), ('bit A:d', 1), ('get A:d', 0), ('drv A d 0', 1), ('edge A d 0', 1)):
        case(f'{i}: waits for its time', f'sys event\n{i} @20!\n' + end, GOOD, keeps)
        case(f'{i}: starts exactly at its time', 'sys event\n' + wait * 9 + f'{i} @10!\n' + end, GOOD, keeps)
        case(f'{i}: one clock late, so it stops and lets go', 'sys event\n' + wait * 10 + f'{i} @10!\n' + end, STOP, 0)
        case(f'{i}: one clock late without the mark', 'sys event\n' + wait * 10 + f'{i} @10\n' + end, GOOD, keeps)
    case('an edge of the other side is never late', 'sys event\n' + wait * 10 + 'edge B d 1 @2!\n' + end, GOOD)
    case('a clock that the other side stretches is not late', 'sys event\nedge A d 1 @20!\n' + end, GOOD, held=True)
    case('a wait for data from the host is not late', 'sys event\nedge A d 0 rdy @20!\n' + end, GOOD, 0)
    case('stops after a driven bit', 'sys event\ndrv A d 0 @5!\n' + wait * 9 + 'drv A d 0 @7!\n' + end, STOP, 0)
    print('failures:', check.bad); sys.exit(check.bad > 0)
