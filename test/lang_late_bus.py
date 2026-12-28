"""Motors, two-wire and one-wire buses, control lines between devices. Executed inside languages.py (L, D, par, hexes are there).
Expected values are worked out here from the published formats, not with the programs."""

# ---- motors
steps = [(1, 1), (1, 1), (1, 2), (0, 1), (0, 3), (0, 1), (0, 1), (1, 1), (0, 1)]                                       # (direction, pause in units of 10 us)
sw = [('forward' if d else 'back', 0) for d, _ in steps]
def positions(s):                                                  # the decoder prints a position when the next step begins
    p = 0; out = []
    for d, _ in s[:-1]: p += 1 if d else -1; out.append(f'{p} steps')
    return out
# The fault is sent to B when it has seen three steps, so it comes after the fourth one.
L('stepdir', 'stepdir', 330, sw[:4] + [('fault', 0), ('clear', 0)] + sw[4:], steps[:3], bdelay=(3, [0, 0], steps[3:]), rise=dict(fault=300), down=['step', 'dir'],
  title='Step and direction for a stepper motor driver, with its fault wire', sigrok=('stepper_motor:step={step}:dir={dir}', 'stepper_motor=position', positions(steps)))
hall = {'101': 1, '100': 2, '110': 3, '010': 4, '011': 5, '001': 6}                                                      # a b c -> step, forward
def turns(pats):                                                   # what the wires say, step by step
    out = []; last = None
    for p in pats:
        n = hall.get(p)
        if n is None: out.append(('bad', int(p, 2)))
        elif last is None: out.append(('at', n))
        elif n != last: out.append(('forward', n) if (n - last) % 6 == 1 else ('back', n) if (last - n) % 6 == 1 else ('at', n))
        last = n
    return out
hp = '100 110 010 011 001 101 100 110 100 101 001 011 010 110 111 101 100 000 010 011 101 111 110 000 011 000 001 101'.split()   # forward, back, errors, one step missed
# quiet: A is the motor, it makes the steps and has nothing to report.
L('bldc', 'bldc', 26000, turns(hp), [int(p, 2) << 5 for p in hp], step=100, down=['a', 'b', 'c'], quiet=[0], title='Hall sensors of a brushless motor, 3000 turns per minute')

# ---- one wire
def unio(cmds):                                                    # (bytes from A, bytes from B, answered?, pause behind it) -> what everybody reports, A's queue, B's queue
    w = []; a = []; b = []; dev = None
    for tx, rx, ok, us in cmds:
        a += [(1, tx[0]) if dev not in (None, tx[0]) else tx[0]] + tx[1:-1] + ([(1, tx[-1])] if not rx else [tx[-1]] + [0] * (len(rx) - 1) + [(1, 0)]) + [us] * (us > 0); b += rx; dev = tx[0]
        if not ok: w += [('device', tx[0]), ('end', 1)]; dev = None; continue                                             # after an error the program makes the long pause itself
        n = 2 if len(tx) > 3 else 0
        w += [('device', tx[0]), ('command', tx[1])] + D(tx[2:2 + n], 'address') + D(tx[2 + n:]) + D(rx, 'rdata') + [('end', 0)]
    return w, a, b
# Write enable; another device, nobody answers; write 2 bytes; the memory has 5 ms for its write cycle (the pause counts from the moment when the host has handed over the last byte);
# read 3; read on 2; write enable; status = write enabled; write the status
uw, ua, ub = unio([([0xA0, 0x96], [], 1, 0), ([0xA1, 0x03, 0x05, 0x06], [], 0, 0), ([0xA0, 0x6C, 0x01, 0x2E, 0xC5, 0x1D], [], 1, 8500.0), ([0xA0, 0x03, 0x04, 0xB1], [0x5C, 0x07, 0xE9], 1, 0),
                   ([0xA0, 0x06], [0x3A, 0xD0], 1, 0), ([0xA0, 0x96], [], 1, 0), ([0xA0, 0x05], [0x02], 1, 0), ([0xA0, 0x6E, 0x04], [], 1, 0)])
L('unio', 'unio', 17000, uw, ua, ub, rules={1: [('allow', 'device', 0xA0, 0xFF)]}, params=dict(BAUD=100000), pparams=dict(BAUD=12000), title='UNI/O memory (11XX), 100 kbit/s, the others measure the speed')
def slink(msgs): return [x for m in msgs for x in [('start', 0)] + D(m) + [('end', 0)]]                                   # what everybody reports
def last(m): return m[:-1] + [(1, m[-1])]                                                                                  # the last byte of a message is marked
s1, s2, s3, s4 = [0xC0, 0x6A], [0xC8, 0x6A, 0x53], [0xC8, 0x14], [0xC0, 0x2F]                                             # name? "S". One more message without a question. Power off
L('slink', 'slink', 175000, slink([s1, s2, s3, s4]), last(s1), bdelay=(4, last(s2) + last(s3), last(s4)), step=500, rise=dict(d=1000), title='Sony S-Link / Control A1')
def lanc(frames): return [x for c, s in frames for x in [('frame', 0)] + D(c, 'command') + D(s, 'status')]
lf = [([0x18, 0x33, 0, 0], [0x82, 0x40, 0xD9, 0x23]), ([0x28, 0x35, 0x46, 0x9A], [0x04, 0x41, 0x07, 0x61]), ([0, 0, 0, 0], [0x14, 0x40, 0x5E, 0x2B])]      # record; all four slots of the remote used; no command
L('lanc', 'lanc', 53000, lanc(lf), [x for c, s in lf for x in s], [(1, 0x18), 0x33, (1, 0x28), (1, 0x35), (1, 0x46), 0x9A], step=100, rise=dict(d=1000), title='LANC, remote control of camcorders (60 Hz video)')

# ---- two wires
def spmi(cmds, v2=1):                                              # (target, command, address or None, bytes, answered?): the command says which way the bytes go
    w = []; a = []; b = []
    for t, c, adr, dat, ok in cmds:
        rd = c >> 5 == 3 or c >> 4 == 2; a += [t << 4, c]; w += [('target', t), ('command', c)]
        if adr is not None: a += [adr]; w += [('address', adr)]
        if rd: b += dat if ok else []; w += D(dat, 'rdata')
        else: a += dat; w += D(dat, 'wdata') + [('ack', ok)] * v2
    return w, a, b
sc = [(0xB, 0x40 | 0x13, None, [0x2C], 1), (0xB, 0x60 | 0x0D, None, [0xE4], 1), (0xB, 0x80 | 0x35, None, [], 1), (0xB, 0x02, 0xA7, [0x01, 0xD3, 0x5E], 1), (0xB, 0x21, 0x3A, [0x97, 0x08], 1),
      (0x4, 0x40 | 0x1A, None, [0x61], 0), (0xB, 0x10, None, [], 1), (0xB, 0x00, 0x46, [0xF2], 1), (0xB, 0x27, 0x71, [(37 * i + 11) & 255 for i in range(8)], 1)]
sd = sc[:5] + [(0xB, 0x2F, 0xC4, [(59 * i + 17) & 255 for i in range(16)], 1), (0xB, 0x0F, 0x15, [(83 * i + 5) & 255 for i in range(16)], 1)]        # the longest ones; the test's host needs a slower clock for 16 bytes
for _n, _v, _c, _h, _u, _t in (('spmi', 1, sc, 15, 400, 'MIPI SPMI 2.0, 2 MHz'), ('spmi-v1', 0, sd, 60, 1500, 'MIPI SPMI 1.0 (no acknowledge), 500 kHz')):
    _w, _a, _b = spmi(_c, _v)
    L(_n, 'spmi', _u, _w, _a, _b, rules={1: [('allow', 'target', 0xB, 0xFF)]}, params=dict(V2=_v, HALF=_h), down=['sclk', 'sdata'], title=_t)
T7, TS = 0x52, 0x2B                                                # the target and an address that nobody has
iq = [0xFC, (3, 0xFF), T7 << 1, 0x2A, 0xC4, 0x61, (3, 0xFF), T7 << 1 | 1, 0, 0, (2, 0),                                    # broadcast address; write 3 bytes; read 3 bytes, the target ends it
      TS << 1, (2, 0), T7 << 1 | 1, 0, (3, 0), T7 << 1, 0x13, (2, 0), T7 << 1 | 1, (3, 0), (2, 0), 0xFC, 0x06, (2, 0)]     # nobody there; read 2 of 3 bytes, A ends it; ... ; one byte, then stop; broadcast command
ib = [0xE5, 0x07, (1, 0x3A), 0x9D, 0x10, (1, 0xB6)]
iw = [('addr', 0xFC), ('addr', T7 << 1)] + D([0x2A, 0xC4, 0x61], 'wdata') + [('addr', T7 << 1 | 1), ('rdata', 0xE5), ('rdata', 0x07), ('rdata', 0x3A), ('last', 0), ('end', 0)]
iw += [('addr', TS << 1), ('nack', 0), ('end', 0), ('addr', T7 << 1 | 1), ('rdata', 0x9D), ('rdata', 0x10), ('addr', T7 << 1), ('wdata', 0x13), ('end', 0)]
iw += [('addr', T7 << 1 | 1), ('rdata', 0xB6), ('end', 0), ('addr', 0xFC), ('wdata', 0x06), ('end', 0)]
L('i3c', 'i3c', 300, iw, iq, ib[:5] + [0xB6], rules={1: [('allow', 'addr', 0xFC, 0xFF), ('allow', 'addr', T7 << 1, 0xFE)]}, rise=dict(sda=100), params=dict(HALF=16), title='I3C, private write and read, 1.9 MHz')

# ---- one pair, both directions
ax = [([0x90, 0x02, 0x02, 0x05], [0x00, 0x77, 0x01, 0x81, 0x00, 0x24, 0x61]), ([0x80, 0x01, 0x03, 0x01, 0x3A, 0x05], [0x10, 0x01]), ([0x50, 0x00, 0x50, 0x0F], None), ([0x40, 0x00, 0x50, 0x00, 0xB7], [0x20])]    # read 6 bytes; write 2, refused after 1 byte; no reply; I2C write (later)
aw = [x for q, r in ax for x in D(q, 'request') + [('end', 0)] + (D(r, 'reply') + [('done', 0)] if r else [('none', 0)])]
L('dp-aux', 'dp_aux', 1400, aw, last(ax[0][0]) + last(ax[1][0]) + last(ax[2][0]), last(ax[0][1]) + last(ax[1][1]), bdelay=(aw.index(('none', 0)) + 1, last(ax[3][1]), last(ax[3][0])), title='DisplayPort AUX channel')

# ---- a stream that never pauses
rw = [(k * 1373 + 0x359) & 0xFFF for k in range(4 * 63)]           # 63 words behind each sync word
assert not any(v & 0xFF in (0x47, 0xB8) and v >> 8 in (2, 5, 10, 13) for v in rw)
rr = [x for n in range(4) for x in [('subframe', n + 1)] + [y for v in rw[63 * n:63 * n + 63] for y in (('low', v & 255), ('high', v >> 8 << 4))]] + [('subframe', 1), ('lost', 0)]
# mhz: the bus allows an error of 0.1 % only
L('arinc717', 'arinc717', 43000, rr, [x for v in rw for x in (v & 255, v >> 8)], params=dict(BAUD=76800), step=50, down=['zero'], mhz=(60, 60.001, 59.999, 60.0005, 60), title='ARINC 717 flight data recorder, 64 words per subframe (100 times faster)')

# ---- television
odd = lambda c: c | (bin(c).count('1') + 1 & 1) << 7               # parity on top
cc = [(1, 0x14, 0x2C), (2, 0x0F, 0x53), (1, ord('R'), ord('o')), (2, 0x00, 0x7F), (1, ord('s'), ord('e'))]                    # erase the screen; end and checksum of a data packet; "Rose"
assert [odd(0x14), odd(0x2C)] == [0x94, 0x2C]                      # worked out by hand
L('caption', 'caption', 7500, [x for f, a, b in cc for x in (('field', f), ('first', odd(a)), ('second', odd(b)))], [x for f, a, b in cc for x in ((f - 1, a), b)], down=['v'], step=20, title='Closed captions on line 21 (television)')

# ---- a loop of two pairs
hl = [((4, 0x41), None), ((5, 0x00), None), ((5, 0x60), (0, 0x2E)), ((0, 0x2E), (0, 0x35)), ((0, 0x35), (2, 0x0A)), ((2, 0x0A), (5, 0x40)), ((6, 0x00), (7, 0x00)), ((0, 0xC3), None)]
# Only the control bits have a source, the meaning of the data bytes is from memory: talk address and "ready for the next one"; "send data" and the answer ".5", the last byte marked as end; end of transmission; identify comes back with a service request; a data byte. None = the same frame comes back
hw = [x for q, r in hl for x in [('control', q[0]), ('data', q[1]), ('rcontrol', (r or q)[0]), ('rdata', (r or q)[1])] + [('changed', 0)] * (r not in (None, q))]
hf = lambda l: [x for c, d in l for x in (c << 5, d)]
L('hpil', 'hpil', 1100, hw, hf([q for q, r in hl]), hf([r or q for q, r in hl]), down=['ap', 'an', 'bp', 'bn'], title='HP-IL calculator loop')
