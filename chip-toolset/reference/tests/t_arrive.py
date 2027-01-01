"""A record that arrives while the host is reading: it must be seen exactly once, whatever the moment. None of the older tests noticed such a bug. Run it in the top folder of this repository.   SPDX-License-Identifier: Apache-2.0"""
import sys; sys.path[:0]=['test','sim']; sys.dont_write_bytecode=True
from board import *
def arrive():
    P = lambda d: assemble(f""".name x
.pins d
.time w = {d}
.tag data 0
        tick @w
        push imm=0x5A tag=data
        push imm=0xA5 tag=data
e:      tick @50
        jmp e
""")
    err = []
    for d in range(200, 1500, 7):                    # the host needs about 9 clocks per bit: every place in the word and between words
        b = Board(); c = b.chip(60, 5); c.wire('uio0', 'd'); c.load(0, P(d), MON, {'d': 'd'}, start=False); c.start(0)
        v = c.read(1, 5, 4); got = [x & 255 for w in v for x in (w >> 16, w & 0xFFFF) if x >> 15]; b.run(us=40); got += [x[1] for x in c.recv(0)]
        if got != [0x5A, 0xA5]: err.append((d, got))
    return err
e = arrive(); print(len(e), 'wrong of', len(range(200,1500,7)), e[:4]); sys.exit(len(e) > 0)
