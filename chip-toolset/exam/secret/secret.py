"""The 10 secret languages. Not for the examinee before the chip is frozen. The text of each class is the task; `exam.py text --secret` writes one file for each.
They are new on purpose: known ideas with other times, other checks and other frames. So nobody can bring a finished program.   SPDX-License-Identifier: Apache-2.0"""
from talk import Lang, Talk
from wires import bytes_lsb, bytes_msb, crc, lsb, msb, near, need, to_lsb, to_msb
rb = lambda r, n: [r.choice((r.randrange(256), r.randrange(256), 0, 255)) if r.random() < .3 else r.randrange(256) for _ in range(n)]
ones = lambda v: bin(v).count('1')
ALL = []
def language(c): ALL.append(c()); return c


@language
class PulsePairs(Lang):
    """Two wires `p` and `n`, both from the controller, both rest low. A bit is one high pulse of 3 us on one of the two wires: on `p` for a 1, on `n` for a 0. A new bit starts every 8 us. The two wires are never high together. All times +- 5 %.
    A word has 24 bits, lowest bit first. Bits 0 to 22 are the value, bit 23 makes the number of ones in the word odd. After the last pulse of a word both wires are low for at least 60 us, then the next word can start.
    A frame of the controller is [value], a number of 23 bits. The target reports [value] for every word. A word with the wrong parity must not be reported."""
    name = 's01-pulse-pairs'; title = 'pulses on two wires'; wires = {'p': 'down', 'n': 'down'}; cases = [dict(clock=24)]
    def make(s, r, c): a = [[r.choice((r.getrandbits(23), r.getrandbits(23), 0, 0x7FFFFF))] for _ in range(5)]; return Talk(a, [], [], a, [[x[0], 1 - ones(x[0]) % 2] for x in a], 5 * 270, 280)
    def read(s, w, c):
        p = sorted([(t, l, 1) for t, l in w.pulses('p', 1)] + [(t, l, 0) for t, l in w.pulses('n', 1)]); out = [[]]
        for i, (t, l, b) in enumerate(p):
            near(l, 3, .15, 'pulse')
            if i:
                d = t - p[i - 1][0]
                if d > 30: need(d - p[i - 1][1] >= 59.5, 'the pause between two words'); out.append([])
                else: near(d, 8, .4, 'time of a bit')
            out[-1].append(b)
        need(all(len(x) == 24 for x in out), f'words with {[len(x) for x in out]} bits'); return [[lsb(x[:23]), x[23]] for x in out]


def check4(nibbles):
    return crc([b for n in nibbles for b in to_msb(n, 4)], 4, 0xD, 5)
@language
class FallDistance(Lang):
    """One wire `d` from the controller, rests high. The wire only makes low pulses of 5 ticks; a tick is 4 us (+- 1.5 %). The message is the time from the start of one low pulse to the start of the next one.
    A message: first a distance of 48 ticks (the start), then 8 distances of 10 + n ticks, each one carries a number n from 0 to 15. So a message has 10 low pulses, the last one only marks the end. Then the wire is high for at least 60 ticks.
    The 8 numbers: status, six numbers with a value of 24 bits (highest four bits first), check. The check: a register of 4 bits starts with 5. For each of the 28 bits before it (each number highest bit first): shift the register one to the left; if the bit that falls out differs from the data bit, xor the register with 13.
    A frame of the controller is [status, value]. The target reports the same. A message with a wrong check must not be reported."""
    name = 's02-fall-distance'; title = 'the distance of falling edges is the value'; wires = {'d': 'up'}; cases = [dict(clock=12)]
    def make(s, r, c): a = [[r.randrange(16), r.choice((r.getrandbits(24), r.getrandbits(24), 0, 0xFFFFFF))] for _ in range(3)]; return Talk(a, [], [], a, a, 3 * 1200, 1300)
    def read(s, w, c):
        p = w.pulses('d', 0); need(len(p) % 10 == 0, f'{len(p)} pulses'); out = []
        for i in range(0, len(p), 10):
            q = p[i:i + 10]; d = [(y[0] - x[0]) / 4 for x, y in zip(q, q[1:])]
            for t, l in q: near(l, 20, 1, 'low pulse')
            for x in d: need(abs(x - round(x)) <= .2 + .01 * x, f'a distance of {x:.2f} ticks')
            n = [round(x) - 10 for x in d[1:]]; need(abs(d[0] - 48) < .8 and all(0 <= x < 16 for x in n), 'the start, or a number out of range'); need(check4(n[:7]) == n[7], 'wrong check on the wire')
            need(not i or q[0][0] - p[i - 1][0] >= 64 * 4, 'the pause between two messages'); out.append([n[0], msb([b for x in n[1:7] for b in to_msb(x, 4)])])
        return out


def check8(b): return crc([x for v in b for x in to_msb(v, 8)], 8, 0x2F, 0xFF, 0xFF)
@language
class LevelLength(Lang):
    """One wire `d` from the controller, rests low. Every bit is one level of the wire, low and high take turns, and the length of the level is the bit. Start of a message: high for 150 us. Then the first bit is a low level, the second bit a high level, and so on.
    Low level: 48 us = 0, 96 us = 1. High level: 48 us = 1, 96 us = 0. (+- 7 us, the start +- 12 us.) Bytes, highest bit first. After the last bit the wire stays low; low for 200 us is the end of the message. At least 350 us low between two messages.
    The last byte is a check: a register of 8 bits starts with 255; for each bit (highest bit of each byte first): shift left; if the bit that falls out differs from the data bit, xor with 47. At the end turn all 8 bits round.
    A frame of the controller is a list of 1 to 7 bytes without the check. The target reports the same. A message with a wrong check must not be reported."""
    name = 's03-level-length'; title = 'the length of a level is the bit'; wires = {'d': 'down'}; cases = [dict(clock=12)]
    def make(s, r, c): a = [rb(r, n) for n in (r.randint(1, 3), r.randint(4, 7))]; return Talk(a, [], [], a, a, sum(1100 + 800 * len(x) for x in a), 6800)
    def read(s, w, c):
        L = w.levels('d'); out = []; i = 0
        while i < len(L):
            need(L[i][0] == 1, 'level'); near(L[i][2], 150, 12, 'start'); i += 1; b = []
            while L[i][2] < 200: long = L[i][2] > 72; near(L[i][2], 96 if long else 48, 7, 'level'); b.append(int(long) ^ L[i][0]); i += 1
            need(L[i][0] == 0 and L[i][2] >= 340, 'the pause after a message'); i += 1; x = bytes_msb(b); need(check8(x[:-1]) == x[-1], 'wrong check on the wire'); out.append(x[:-1])
        return out


@language
class SquareWave(Lang):
    """One wire `d` from the controller. It never rests: the controller sends bits all the time. A 1 is 29 us high, then 29 us low (+- 3 us). A 0 is 50 us high, then 50 us low (+- 4 us). The controller sends ones as long as there is nothing to say (before the first frame the wire may rest low).
    A frame: at least 14 ones, then for each byte a 0 and 8 bits (highest bit first), and after the last byte a 1. This last 1 may already belong to the next row of ones. The last byte is a check: the inverse of the sum of all bytes before (modulo 256).
    A frame of the controller is a list of 2 to 5 bytes without the check. The target reports the same. A frame with a wrong check must not be reported."""
    name = 's04-square-wave'; title = 'a wave with two lengths'; wires = {'d': 'down'}; cases = [dict(clock=12)]
    def make(s, r, c): a = [rb(r, n) for n in (2, r.randint(3, 5), r.randint(2, 4))]; return Talk(a, [], [], a, a, sum(2500 + 900 * len(x) for x in a), 1000)
    def read(s, w, c):
        L = w.levels('d'); need(L[0][0] == 1, 'level'); bits = []; out = []; i = 0
        for x, y in zip(L[::2], L[1::2]):
            if y[2] > 1e6: break
            one = x[2] < 40; near(x[2], 29 if one else 50, 3 if one else 4, 'high half'); near(y[2], 29 if one else 50, 3 if one else 4, 'low half'); bits.append(int(one))
        while i < len(bits):
            n = 0
            while i < len(bits) and bits[i]: n += 1; i += 1
            if i >= len(bits): break
            need(n >= 14, f'only {n} ones in front of a frame'); f = []
            while bits[i] == 0: f.append(msb(bits[i + 1:i + 9])); i += 9
            need(~sum(f[:-1]) & 255 == f[-1], 'wrong check on the wire'); out.append(f[:-1])
        return out


@language
class TwoWay(Lang):
    """Two wires, both rest low: `m` from the controller, `s` from the target. Both sides use the same frame: 34 bits of 100 us (+- 3 %), each in two halves: 1 = high, then low. 0 = low, then high.
    Bit 1 of the frame is a 1 (start), then come 32 bits, then a 1 (stop). The first of the 32 bits makes the number of ones in the 32 bits even. The other 31 are the value, highest bit first.
    The target answers every question: its frame starts 1.5 to 20 ms after the end of the question. The controller waits at least 9 ms after the end of the answer before the next question.
    A frame of the controller is [value] with 31 bits; frame k of the target, also [value], is the answer to question k. Each side reports the values of the other side. A frame with a wrong parity must not be reported."""
    name = 's05-two-way'; title = 'question and answer in halves'; wires = {'m': 'down', 's': 'down'}; cases = [dict(clock=12)]
    def make(s, r, c): v = lambda: [r.choice((r.getrandbits(31), r.getrandbits(31), 0, 0x7FFFFFFF))]; a = [v() for _ in range(3)]; b = [v() for _ in a]; return Talk(a, b, b, a, [x for p, q in zip(a, b) for x in (['m', *p], ['s', *q])], 3 * 22000, 37000)
    def read(s, w, c):
        out = []
        for n in ('m', 's'):
            e = w.turns(n); end = -1e9
            for t in e:
                if t < end: continue
                b = []
                for k in range(34):
                    h, l = w.at(n, t + 100 * k + 25), w.at(n, t + 100 * k + 75); need(h != l, f'no change in the middle of bit {k + 1}'); b.append(h)
                for x in e:
                    if t < x < t + 3390: d = (x - t) / 50; need(abs(d - round(d)) < .06 + .015 * d, f'an edge after {d:.2f} half bits: wrong speed')
                end = t + 3400; need(b[0] == b[33] == 1, 'start or stop'); need(sum(b[1:33]) % 2 == 0, 'wrong parity on the wire'); out.append((t, end, n, msb(b[2:33])))
        out.sort()
        for x, y in zip(out, out[1:]): g = y[0] - x[1]; need(g >= 8950 if y[2] == 'm' else 1450 <= g <= 20100, f'a pause of {g / 1000:.2f} ms before {y[2]}')
        return [[n, v] for _, _, n, v in out]


@language
class LowLength(Lang):
    """One wire `d`, open drain with a resistor (100 ns), rests high. Both sides use it. Every bit starts with a falling edge: low for 1.5 us = 1, low for 4.5 us = 0 (+- 0.4 us). The next bit starts 6 us after the start of the last one (+- 0.5 us; between two bytes and before the final pulse up to 9 us). Lowest bit first.
    The controller sends one byte and then a final pulse (low for 1.5 us, +- 0.4). The target answers with 3 bytes and a final pulse (low for 1.5 to 3.5 us). The answer starts 2 to 12 us after the end of the controller's final pulse. The wire is high for at least 20 us before the next question.
    A frame of the controller is [byte], frame k of the target is [byte, byte, byte], the answer to question k. Each side reports the frames of the other side."""
    name = 's06-low-length'; title = 'question and answer on one wire'; wires = {'d': 'od:100'}; cases = [dict()]
    def make(s, r, c): a = [rb(r, 1) for _ in range(4)]; b = [rb(r, 3) for _ in a]; return Talk(a, b, b, a, [x for p, q in zip(a, b) for x in (p, q)], 4 * 230, 260)
    def read(s, w, c):
        p = w.pulses('d', 0); need(len(p) % 34 == 0, f'{len(p)} pulses'); out = []
        for i in range(0, len(p), 34):
            for q, n in ((p[i:i + 9], 1), (p[i + 9:i + 34], 3)):
                b = [int(l < 3) for t, l in q[:-1]]
                for (t, l), v in zip(q, b): near(l, 1.5 if v else 4.5, .4, 'low time')
                need(1.1 <= q[-1][1] <= (3.6 if n == 3 else 1.9), 'final pulse')
                for k in range(1, len(q)): d = q[k][0] - q[k - 1][0]; need(5.5 <= d <= (9 if k % 8 == 0 else 6.5), f'time of a bit: {d:.2f} us')
                out.append(bytes_lsb(b))
            z = p[i + 8][0] + p[i + 8][1]; need(1.9 <= p[i + 9][0] - z <= 12.2, f'the answer starts after {p[i + 9][0] - z:.2f} us'); need(i + 34 >= len(p) or p[i + 34][0] - p[i + 33][0] - p[i + 33][1] >= 20, 'the pause before the next question')
        return out


@language
class Handshake(Lang):
    """Two wires `x` and `y`, open drain with resistors (1 us), both rest high. There is no clock and no fixed time: each step waits for the other side. One bit takes four steps. For a 0 the sender uses `x` and the receiver `y`; for a 1 the sender uses `y` and the receiver `x`:
    1. the sender pulls its wire low, 2. the receiver pulls the other wire low, 3. the sender lets go and its wire gets high, 4. the receiver lets go and the other wire gets high. Then the next bit can start. Between two steps at least 1 us, the whole bit in at most 60 us.
    Bytes, lowest bit first. A message: number of data bytes, the data bytes, check = xor of all bytes before it. The controller sends a message, then the target sends a message (its answer), and so on. The exam gives the controller its next frame only after the answer.
    A frame of either side is a list of 1 to 4 data bytes. Frame k of the target is the answer to frame k of the controller. Each side reports the frames of the other side. A message with a wrong check must not be reported."""
    name = 's07-handshake'; title = 'two wires that wait for each other'; wires = {'x': 'od:1000', 'y': 'od:1000'}; cases = [dict(clock=24)]
    def make(s, r, c):
        a = [rb(r, r.randint(1, 4)) for _ in range(3)]; b = [rb(r, r.randint(1, 4)) for _ in a]
        def m(d):
            x = [len(d), *d]; k = 0
            for v in x: k ^= v
            return x + [k]
        return Talk(a, b, b, a, [m(x) for p, q in zip(a, b) for x in (p, q)], 3 * 5000, 6500)
    def read(s, w, c):
        ev = sorted([(t, 'x', v) for t, v in w.edges('x')[1:]] + [(t, 'y', v) for t, v in w.edges('y')[1:]]); need(len(ev) % 4 == 0, f'{len(ev)} edges'); bits = []
        for i in range(0, len(ev), 4):
            q = ev[i:i + 4]; a = q[0][1]; b = 'y' if a == 'x' else 'x'; need([e[1:] for e in q] == [(a, 0), (b, 0), (a, 1), (b, 1)], f'the steps of bit {i // 4 + 1}'); bits.append(int(a == 'y')); need(q[3][0] - q[0][0] <= 60, 'a bit takes more than 60 us')
            for x, y in zip(q, q[1:]): need(y[0] - x[0] >= .95, 'two steps in less than 1 us')
        b = bytes_lsb(bits); out = []; i = 0
        while i < len(b): n = b[i] + 2; out.append(b[i:i + n]); i += n
        return out


def crc16x(b): return crc([x for v in b for x in to_lsb(v, 8)], 16, 0x1021, 0xFFFF, 0xFFFF)                 # the highest bit goes out first
@language
class PulsePlace(Lang):
    """One wire `d` from the controller, rests high. Time is cut into slots of 10 us (+- 1 %). The wire is low only in single slots; the place of the low slot is the information.
    A symbol has 8 slots and carries two bits: low in slot 1 = 0, in slot 3 = 1, in slot 5 = 2, in slot 7 = 3 (the slots count from 0). A frame starts with 8 slots, low in slots 0 and 5. Then the symbols follow without a gap: 4 for each byte, the lowest two bits first. The frame ends with 4 slots, low in slot 2.
    The last two bytes are a check: a register of 16 bits starts with 65535; for each bit in the order of sending (lowest bit of each byte first): shift left; if the bit that falls out differs from the data bit, xor with 4129. At the end turn all 16 bits round and send the register highest bit first
    (so bit 15 of the register is the lowest bit of the first check byte). At least 100 us high between two frames.
    A frame of the controller is a list of 1 to 8 bytes without the check. The target reports the same. A frame with a wrong check must not be reported."""
    name = 's08-pulse-place'; title = 'the place of a pulse is the value'; wires = {'d': 'up'}; cases = [dict(clock=24)]
    def make(s, r, c): a = [rb(r, r.randint(1, 8)) for _ in range(3)]; return Talk(a, [], [], a, a, sum(1000 + 330 * len(x) for x in a), 3800)
    def read(s, w, c):
        p = w.pulses('d', 0); out = []; i = 0
        for t, l in p: near(l, 10, .5, 'low slot')
        while i < len(p):
            t0 = p[i][0]; near(p[i + 1][0] - t0, 50, .8, 'the start'); need(not i or t0 - p[i - 1][0] >= 100, 'the pause between two frames'); ref = p[i + 1][0] + 30; i += 2; v = []
            while True:
                x = (p[i][0] - ref) / 10; k = round(x); need(abs(x - k) < .12, f'a low slot at place {x:.2f}'); i += 1
                if k == 2: break
                need(k in (1, 3, 5, 7), f'a low slot at place {k}'); v.append(k // 2); ref = p[i - 1][0] + (8 - k) * 10
            b = bytes_lsb([q for x in v for q in to_lsb(x, 2)]); need(crc16x(b[:-2]) == msb(to_lsb(b[-2], 8) + to_lsb(b[-1], 8)), 'wrong check on the wire'); out.append(b[:-2])
        return out


@language
class Encoder(Lang):
    """A sensor for a position, two wires: `clk` from the controller, rests high; `d` from the target, rests high. The clock has 1 MHz (+- 3 %) during a reading. The target changes `d` after a rising clock edge, the controller takes it at the next falling edge.
    A reading: the controller starts with a falling edge of `clk`. After the second rising edge the target pulls `d` low (I am here). It keeps `d` low while it measures: 1 to 20 clocks. Then the bits, one for each clock: 1 (start), 0, 12 bits position (highest first), 2 bits flags, 6 bits check. Then the target pulls `d` low again.
    The check: a register of 6 bits starts with 0; for each of the 14 bits of position and flags: shift left; if the bit that falls out differs from the data bit, xor with 3. The check is sent with all bits turned round, highest bit first.
    After the check the clock makes one more rising edge and then stops for at least 20 us. If the controller wants to give the target a 1, it pulls `clk` low again after this edge and holds it low; for a 0 the clock stays high.
    After the clock has stood still for 15 to 25 us the target lets `d` get high, then `clk` gets high (if it was low). The next reading starts at least 20 us later.
    A frame of the controller is [k]: one reading that gives the target the bit k. The target sends one frame [position, flags] for each reading. The controller reports [position, flags] (not if the check is wrong), the target reports [k]."""
    name = 's09-encoder'; title = 'a position sensor'; wires = {'clk': 'up', 'd': 'up'}; cases = [dict()]
    def make(s, r, c): k = [0, 1, r.randrange(2)]; r.shuffle(k); a = [[x] for x in k]; b = [[r.choice((r.getrandbits(12), 0, 4095, r.getrandbits(12))), r.randrange(4)] for _ in a]; return Talk(a, b, b, a, [x + y for x, y in zip(a, b)], 3 * 120, 250)
    def read(s, w, c):
        f = w.turns('clk', 0); g = [[]]
        for x in f:
            if g[-1] and x - g[-1][-1] > 10: g.append([])
            g[-1].append(x)
        out = []
        for i, e in enumerate(g):
            r = w.turns('clk', 1, e[0]); d = [w.at('d', t - .004) for t in e]; need(d[0] == d[1] == 1 and d[2] == 0, 'the answer "I am here"'); k = d.index(1, 2); need(3 <= k <= 22, f'{k - 2} clocks to measure'); b = d[k:k + 22]
            for x, y in zip(e[:k + 21], e[1:k + 22]): near(y - x, 1, .035, 'the clock')
            need(len(b) == 22 and b[1] == 0, 'the bits'); need(crc(b[2:16], 6, 3, 0, 63) == msb(b[16:]), 'wrong check on the wire'); n = len(e) - k - 22; need(n in (0, 1), f'{n} clocks too many')
            z = [t for t in r if t > e[k + 21]][0]; last = e[-1] if n else z; up = w.turns('d', 1, last); need(up and 14.5 <= up[0] - last <= 25.5, f'd gets high {(up[0] if up else 0) - last:.1f} us after the last clock edge'); need(w.at('d', up[0] - .1) == 0, 'd must be low while the clock stands still')
            if n: need(w.turns('clk', 1, last)[0] >= up[0], 'the clock gets high before d')
            need(i + 1 == len(g) or g[i + 1][0] - up[0] >= 19, 'the pause between two readings'); out.append([n, msb(b[2:14]), msb(b[14:16])])
        return out
    def hold(s, w, c):
        for t in w.turns('clk', 0): need(not w.turns('d', None, t - .1, t + .02), 'd changes too close to the falling clock')


@language
class Marks(Lang):
    """Two wires from the controller: `clk` rests low, `d` rests high. Clock 500 kHz (+- 3 %). `d` changes after the falling clock edge and is taken at the rising edge. The clock may pause (low).
    A frame: a mark (the 8 bits 0, 1, 1, 1, 1, 1, 1, 0), the data bytes, two check bytes, a mark. Lowest bit of each byte first. Inside the frame the sender puts in a 0 after every five ones in a row, so that no mark can show up in the data; the receiver takes it out. The marks have no such extra bits.
    The check: a register of 16 bits starts with 65535; for each data bit in the order of sending: shift left; if the bit that falls out differs from the data bit, xor with 4129. At the end turn all 16 bits round and send the register highest bit first (so bit 15 is the lowest bit of the first check byte).
    A frame of the controller is a list of 1 to 12 bytes without the check. The target reports the same. A frame with a wrong check must not be reported."""
    name = 's10-marks'; title = 'frames between two marks'; wires = {'clk': 'down', 'd': 'up'}; cases = [dict(speed=500000)]
    def make(s, r, c): a = [[r.choice((255, 0x7E, 0x1F, 0xF8, r.randrange(256))) for _ in range(n)] for n in (r.randint(1, 4), r.randint(5, 12), 3)]; return Talk(a, [], [], a, a, sum(60 + 20 * len(x) for x in a), 20)
    def read(s, w, c):
        x = ''.join(str(w.at('d', t - .004)) for t in w.turns('clk', 1)); m = [i for i in range(len(x) - 7) if x[i:i + 8] == '01111110']; out = []
        for a, z in zip(m, m[1:]):
            q = x[a + 8:z]
            if len(q) < 16: continue
            need('111111' not in q, 'six ones inside a frame'); b = bytes_lsb([int(v) for v in q.replace('111110', '11111')]); need(crc16x(b[:-2]) == msb(to_lsb(b[-2], 8) + to_lsb(b[-1], 8)), 'wrong check on the wire'); out.append(b[:-2])
        return out
    def hold(s, w, c):
        w.steady('clk', 1e6 / c['speed'], .03)
        for t in w.turns('clk', 1): need(not w.turns('d', None, t - .1, t + .1), 'd changes too close to the rising clock')
