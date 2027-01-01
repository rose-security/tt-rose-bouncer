"""Ethernet, a part of the speed points. The chip does the whole frame itself: preamble, checksum, line code, and it finds the clock of the other side.   SPDX-License-Identifier: Apache-2.0"""
import zlib
from talk import Lang, Talk
from wires import Bad, need


def fcs(b): return list(zlib.crc32(bytes(b)).to_bytes(4, 'little'))
def frames(r): return [[r.randrange(256) for _ in range(n)] for n in (60, r.randint(61, 64), r.randint(60, 200))]
def unpack(bits, what):
    """bits as they were on the wire, from the first one of the preamble -> the frame without preamble and checksum"""
    b = [sum(x << i for i, x in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)]; need(len(bits) % 8 == 0, f'{what}: {len(bits)} bits are no whole bytes')
    need(b[:8] == [0x55] * 7 + [0xD5], f'{what}: the preamble is {bytes(b[:8]).hex()}'); f = b[8:]; need(len(f) >= 64, f'{what}: only {len(f)} bytes'); need(f[-4:] == fcs(f[:-4]), f'{what}: wrong checksum'); return f[:-4]


class Ether10(Lang):
    """Ethernet with 10 Mbit/s, 10BASE-T. Two wires `p` and `m` from the controller, both rest low (a transformer and two resistors would come after them). Every bit takes 100 ns in Manchester code: 0 = `p` high, then low; 1 = `p` low, then high. `m` is always the opposite of `p` inside a frame.
    A frame on the wire: 7 bytes 0x55, the byte 0xD5, the bytes of the frame, 4 bytes checksum (CRC-32 of IEEE 802.3), each byte lowest bit first. After the last bit `p` stays high and `m` low for 250 to 450 ns, then both rest. At least 9.6 us of rest between two frames. Edges +- 11 ns, the clocks of the two chips differ by up to 0.02 %.
    Frames of the controller are lists of 60 to 200 bytes, from the first address byte to the last data byte: the chip adds the preamble and the checksum. The target reports the same lists. A frame with a wrong checksum must not be reported."""
    name = 'ether-10'; title = 'Ethernet 10BASE-T'; wires = {'p': 'down', 'm': 'down'}; cases = [dict(speed=10000000)]; checked = True; error = (.0001, -.0001); points = 1

    def make(s, r, c): a = frames(r); return Talk(a, [], [], a, a, sum(len(f) + 12 for f in a) * .8 + 60, 20)
    def read(s, w, c):
        e = w.edges('p')[1:]; out = []; i = 0; both = lambda t: (w.at('p', t), w.at('m', t))
        while i < len(e):
            t = e[i][0]; k = i                                               # the preamble begins with a 1: p goes up in the middle of the first bit
            while k + 1 < len(e) and e[k + 1][0] - e[k][0] < .17: k += 1
            if k - i < 20: i = k + 1; continue                               # a link pulse
            t0 = t - .05; bits = []; n = 0
            while True:
                x, y = both(t0 + n * .1 + .025), both(t0 + n * .1 + .075)
                if n and x == (1, 0) and y == (1, 0) or x == (0, 0): break
                if n: need(x in ((0, 1), (1, 0)) and y == x[::-1], f'bit {n} of the frame at {t:.2f} us: p, m = {x}, then {y}')
                bits.append(y[0]); n += 1; need(n < 3000, 'a frame without an end')
            idle = t0 + n * .1
            for q in range(i, k + 1):
                d = (e[q][0] - t0) / .05; need(abs(d - round(d)) * 50 <= 11 + (e[q][0] - t0) * .1, f'an edge {(d - round(d)) * 50:.0f} ns beside its place, {e[q][0] - t0:.2f} us after the start of the frame')
            stop = next((x for x, v in e[k:] if v == 0 and x > idle), None); need(stop and .23 <= stop - idle <= .47, f'the end of the frame at {idle:.2f} us: p high for {-1 if not stop else (stop - idle) * 1000:.0f} ns')
            need(not out or t0 - s.last >= 9.5, f'only {0 if not out else t0 - s.last:.1f} us between two frames'); s.last = stop; out.append(unpack(bits, f'the frame at {t:.1f} us')); i = next((q for q in range(i, len(e)) if e[q][0] > stop), len(e))
        return out


class Ether100(Lang):
    """Ethernet with 100 Mbit/s: the RMII wires between a network chip (PHY) and yours. `d0`, `d1` and `en` from the controller, all rest low. **Both chips run from the same 50 MHz clock**, it is the clock of the wires too (`job.clock_mhz` is 50). At every rising clock edge while `en` is high two bits are taken, `d0` is the earlier one.
    The frame as in `ether-10`, `en` is high from the first bit of the preamble to the last bit of the checksum. At least 0.96 us of rest between two frames. Frames of both sides as in `ether-10`."""
    name = 'ether-100'; title = 'Ethernet 100 Mbit/s, RMII'; wires = {'d0': 'down', 'd1': 'down', 'en': 'down'}; cases = [dict(speed=100000000, clock=50)]; checked = True; error = (0, 0); points = 1; same_clock = True

    def make(s, r, c): a = frames(r); return Talk(a, [], [], a, a, sum(len(f) + 12 for f in a) * .08 + 60, 20)
    def read(s, w, c):
        out = []; last = None
        for t, d in w.pulses('en', 1):
            n = round(d / .02); need(abs(d - n * .02) < .002, f'en is high for {d:.3f} us, no whole number of clocks'); need(last is None or t - last >= .95, f'only {0 if last is None else t - last:.2f} us between two frames'); last = t + d
            for x in ('d0', 'd1'):
                for q in w.turns(x, None, t, t + d): need(abs((q - t) / .02 - round((q - t) / .02)) < .1, f'{x} changes {(q - t) % .02 * 1000:.0f} ns after a clock edge')
            out.append(unpack([w.at(x, t + (k + .5) * .02) for k in range(n) for x in ('d0', 'd1')], f'the frame at {t:.1f} us'))
        return out


ALL = [Ether10(), Ether100()]
