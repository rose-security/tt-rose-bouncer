"""The 20 known languages. The text of each class is the task for the examinee; `exam.py text` collects them in LANGUAGES.md.
Every language has a judge that sees only the wires: a decoder of sigrok where there is a good one, and a reader for the times.
SPDX-License-Identifier: Apache-2.0"""
import re
from talk import Lang, Talk
from wires import Bad, bytes_lsb, bytes_msb, chunks, crc, lsb, msb, near, need, to_lsb, to_msb
rb = lambda r, n: [r.choice((r.randrange(256), r.randrange(256), 0, 255)) if r.random() < .3 else r.randrange(256) for _ in range(n)]
par = lambda v, odd=0: (bin(v).count('1') + odd) & 1
ALL = []
def language(c): ALL.append(c()); return c


@language
class Uart(Lang):
    """One wire `d`, rests high. Start bit (low), 8 data bits, lowest first, one stop bit (high).
    Settings: `baud`.
    A frame of the controller is a list of bytes. The target reports the bytes. Frames of the report may be cut anywhere."""
    name = 'uart'; title = 'UART 8N1'; wires = {'d': 'up'}; stream = True
    cases = [dict(baud=9600, clock=12), dict(baud=115200, clock=24), dict(baud=1000000)]
    def make(s, r, c): d = rb(r, 4 if c['baud'] < 20000 else 24); return Talk([d[:len(d) // 2], d[len(d) // 2:]], [], [], [d], d, len(d) * 10e6 / c['baud'])
    def read(s, w, c):
        x = w.sigrok('uart:rx={d}:baudrate=%d' % round(c['baud']), 'uart=rx-data:rx-warnings'); need(all(re.fullmatch('[0-9A-F]{2}', q) for q in x), f'sigrok: {x[:5]}'); return [int(q, 16) for q in x]
    def hold(s, w, c): need([v for _, _, v in w.chars('d', 1e6 / c['baud'])] == s.read(w, c), 'the two readers do not agree')


@language
class UartModes(Lang):
    """One wire `d`: a serial line with other settings. Start bit, data bits (lowest first), parity bit, stop bits.
    Settings: `baud`, `bits` (7 or 8), `parity` ('even' or 'odd': the number of ones in data and parity), `stop` (1 or 2), `inverted` (1: rests low, all levels are turned round).
    Frames as in `uart`. A 7-bit number is reported as a number from 0 to 127."""
    name = 'uart-modes'; title = 'UART with parity, 7 bits, 2 stop bits, inverted'; stream = True
    cases = [dict(baud=57600, bits=8, parity='even', stop=1, inverted=0, clock=24), dict(baud=19200, bits=7, parity='odd', stop=1, inverted=0, clock=12), dict(baud=100000, bits=8, parity='even', stop=2, inverted=1, clock=24)]
    def bus(s, c): return {'d': 'down' if c['inverted'] else 'up'}
    def make(s, r, c): d = [v & (1 << c['bits']) - 1 for v in rb(r, 6 if c['baud'] < 20000 else 16)]; return Talk([d], [], [], [d], d, len(d) * 12e6 / c['baud'])
    def read(s, w, c):
        x = w.sigrok('uart:rx={d}:baudrate=%d:parity=%s:data_bits=%d:stop_bits=%d.0%s' % (c['baud'], c['parity'], c['bits'], c['stop'], ':invert_rx=yes' if c['inverted'] else ''), 'uart=rx-data:rx-warnings:rx-parity-err')
        need(all(re.fullmatch('[0-9A-F]{2}', q) for q in x), f'sigrok: {x[:5]}'); return [int(q, 16) for q in x]
    def hold(s, w, c): need([v for _, _, v in w.chars('d', 1e6 / c['baud'], c['bits'], c['parity'], c['stop'], c['inverted'])] == s.read(w, c), 'the two readers do not agree')


@language
class Spi(Lang):
    """Wires `cs` (rests high, low during a transfer), `sck`, `mosi` (from the controller), `miso` (from the target). Bytes, highest bit first, both directions at once.
    Settings: `mode` 0 to 3, `speed` (clock in Hz). Mode 0: the clock rests low, data is taken at the rising edge and changes at the falling edge. Mode 1: rests low, taken at the falling edge.
    Mode 2: rests high, taken at the falling edge. Mode 3: rests high, taken at the rising edge. In modes 0 and 2 the first bit is there before the first clock edge.
    The clock may pause between two bytes, not inside a byte. The wire `cs` rises after the last byte of a frame.
    Each side sends frames of 1 to 6 bytes; frame number k of the target is the answer to frame number k of the controller and has the same length. Each side reports the frames of the other one.
    The controller starts a new frame at least 60 us after the end of the last one."""
    name = 'spi'; title = 'SPI, modes 0 to 3'; cases = [dict(mode=m, speed=1000000) for m in range(4)]
    def bus(s, c): return {'cs': 'up', 'sck': 'up' if c['mode'] > 1 else 'down', 'mosi': 'up', 'miso': 'up'}
    def make(s, r, c):
        n = [r.randint(1, 6) for _ in range(3)]; a = [rb(r, k) for k in n]; b = [rb(r, k) for k in n]; return Talk(a, b, b, a, [list(zip(x, y)) for x, y in zip(a, b)], sum(n) * 12e6 / c['speed'] + 60, 120)
    def read(s, w, c):
        x = w.sigrok('spi:clk={sck}:mosi={mosi}:miso={miso}:cs={cs}:cpol=%d:cpha=%d' % (c['mode'] >> 1, c['mode'] & 1), 'spi=mosi-data:miso-data'); own = s.own(w, c); f = [sorted(p) for y in own for p in y]
        need([sorted(int(q, 16) for q in p) for p in zip(x[::2], x[1::2])] == f, f'sigrok reads {x[:12]}'); return own
    def own(s, w, c):
        lv = int(c['mode'] in (0, 3)); out = []; f = w.levels('cs'); need(w.edges('cs')[0][1] == 1, 'cs does not rest high')
        for v, t, l in f:
            if v: continue
            e = w.turns('sck', lv, t, t + l); need(len(e) % 8 == 0 and e, f'{len(e)} clocks in a transfer'); need(w.at('sck', t) == c['mode'] >> 1, 'the clock rests at the wrong level')
            out.append([(msb([w.at('mosi', x - .004) for x in k]), msb([w.at('miso', x - .004) for x in k])) for k in chunks(e, 8)])
        return out
    def hold(s, w, c):
        T = 1e6 / c['speed']; lv = int(c['mode'] in (0, 3)); w.steady('sck', T, .03, lv)
        for t in w.turns('sck', lv):                                          # data steady around the edge that takes it
            for n in ('mosi', 'miso'): need(not w.turns(n, None, t - T * .2, t + T * .2), f'{n} changes too close to the clock edge at {t:.2f} us')


@language
class I2c(Lang):
    """Wires `sda` and `scl`, open drain: a chip only pulls low, a resistor makes the wire high (300 ns). 7-bit addresses, highest bit first, acknowledge after each byte.
    Settings: `speed` (100000 or 400000 Hz), `address` (7 bits) of the target. At 400 kHz the clock is low for at least 1.3 us and high for at least 0.6 us, at 100 kHz 4.7 and 4.0 us. The target may hold the clock low.
    Frames of the controller: write [address * 2, register, data ...]: START, these bytes, STOP. Read [address * 2 + 1, register, n]: START, address * 2, register, repeated START, address * 2 + 1, n bytes from the target
    (acknowledged by the controller, except the last one), STOP. The target sends one frame of n bytes for every read.
    Some writes go to an address that nobody has. Then no byte is acknowledged: the target must not answer and not report it. The controller may stop at once or send all bytes, then STOP.
    The controller reports one frame of bytes for each read. The target reports every write as [address * 2, register, data ...] and every read as [address * 2 + 1, register]."""
    name = 'i2c'; title = 'I2C, 100 and 400 kHz'; wires = {'sda': 'od:300', 'scl': 'od:300'}; cases = [dict(speed=400000, address=0x50), dict(speed=100000, address=0x2B, clock=24)]
    def make(s, r, c):
        a, b, ha, hb, w = [], [], [], [], []; A = c['address'] * 2; n = 0
        for k in range(4):
            g = r.randrange(256); m = r.randint(1, 3)
            if k == 0 or k > 1 and r.random() < .5: d = rb(r, m); a.append([A, g, *d]); hb.append([A, g, *d]); w.append(['S', (A, 0), (g, 0), *[(x, 0) for x in d], 'P']); n += 2 + m
            else: d = rb(r, m); a.append([A + 1, g, m]); b.append(d); ha.append(d); hb.append([A + 1, g]); w.append(['S', (A, 0), (g, 0), 'S', (A + 1, 0), *[(x, int(i == m - 1)) for i, x in enumerate(d)], 'P']); n += 3 + m
        x = r.choice([v for v in range(8, 0x78) if v != c['address']]) * 2; i = r.randint(1, 3); a.insert(i, [x, *rb(r, 2)]); w.insert(i, ['S', (x, 1), 'P'])          # somebody else is meant, and he is not there
        return Talk(a, b, ha, hb, w, (n + 4) * 12e6 / c['speed'] + 60, 60)
    def read(s, w, c):
        x = w.sigrok('i2c:scl={scl}:sda={sda}', 'i2c=start:repeat-start:stop:ack:nack:data-read:data-write:address-read:address-write'); out = []; last = None
        for q in x:
            if q in ('Start', 'Start repeat'): out.append(['S']) if q == 'Start' else out[-1].append('S')
            elif q == 'Stop': out[-1].append('P')
            elif q in ('ACK', 'NACK'): out[-1].append((last, int(q == 'NACK')))
            elif ':' in q: last = int(q.split(': ')[1], 16) * (2 if 'Address' in q else 1) + ('Address read' in q)
        for t in out:
            if len(t) > 3 and t[1][1]: need(all(isinstance(q, tuple) and q[1] for q in t[1:-1]), 'an answer from a chip that was not meant'); del t[2:-1]
        return out
    def hold(s, w, c):
        fast = c['speed'] > 100000; lo, hi, su = (1.3, .6, .1) if fast else (4.7, 4.0, .25); T = 1e6 / c['speed']
        lows = [l for v, t, l in w.levels('scl') if v == 0]; highs = [l for v, t, l in w.levels('scl') if v == 1 and l < 1e6]
        need(min(lows) >= lo - .02, f'scl is low for only {min(lows):.2f} us'); need(min(highs) >= hi - .02, f'scl is high for only {min(highs):.2f} us')
        r = w.turns('scl', 1); d = sorted(y - x for x, y in zip(r, r[1:])); need(d[len(d) // 2] <= T * 1.5, f'a clock takes {d[len(d) // 2]:.2f} us: too slow')
        for t in r: need(not w.turns('sda', None, t - su, t + .001), f'sda changes less than {su} us before the clock rises')
        for t in w.turns('sda', 0):
            if w.at('scl', t - .001) and w.at('scl', t + .001): need(not w.turns('scl', 1, t - (.6 if fast else 4.0) + .02, t), 'a START too early')


@language
class OneWire(Lang):
    """One wire `dq`, open drain with a resistor (1 us). The controller makes every slot. Reset: the controller pulls low for 480 to 640 us, then the target answers: after 15 to 60 us it pulls low for 60 to 240 us.
    Slots take 60 to 120 us with at least 1 us high between them. Writing a 1: low for 1 to 15 us. Writing a 0: low for 60 to 120 us. Reading: the controller pulls low for 1 to 15 us and looks before 15 us are over; for a 0 the target pulls low at once and holds for 15 to 60 us. Lowest bit first.
    Settings: `command`: the number of bytes that the controller writes after a reset, `answer`: the number of bytes that the target sends then.
    Frames of the controller: the bytes to write. Frame k of the target is the answer to frame k. Each side reports the frames of the other one. The controller starts a new frame at least 1 ms after the end of the last one."""
    name = 'onewire'; title = '1-Wire'; wires = {'dq': 'od:1000'}; cases = [dict(command=2, answer=2, clock=12)]
    def make(s, r, c):
        a = [[0xCC, r.randrange(1, 255)] for _ in range(2)]; b = [rb(r, 2) for _ in a]; return Talk(a, b, b, a, [('reset', 1)] * 0 + [x for p, q in zip(a, b) for x in ['Presence: true'] + p + q], 2 * (1100 + 32 * 75) + 1000, 6500)
    def read(s, w, c):
        x = w.sigrok('onewire_link:owr={dq}', 'onewire_link'); out = []; b = []
        for q in x:
            if q.startswith('Bit: '):
                b.append(int(q[5:]))
                if len(b) == 8: out.append(lsb(b)); b = []
            elif q.startswith('Presence'): need(not b, 'a reset inside a byte'); out.append(q)
            elif q != 'Reset': raise Bad('sigrok: ' + q)
        return out
    def hold(s, w, c):
        p = w.pulses('dq', 0); k = 0
        for i, (t, l) in enumerate(p):
            if l > 300: need(475 <= l <= 650, f'reset of {l:.0f} us'); need(14 <= p[i + 1][0] - t - l <= 62 and 58 <= p[i + 1][1] <= 242, 'the answer to the reset'); k = 1; continue
            if k == 1: k = 0; continue
            need(.9 <= l <= 15.5 or 14 <= l <= 121, f'low for {l:.1f} us')
            if i and p[i - 1][1] < 121 and p[i - 1][0] > t - 200 and i > 1: need(t - p[i - 1][0] >= 59, 'a slot of less than 60 us')


@language
class I2s(Lang):
    """Wires `sck`, `ws`, `sd`, all from the controller. Two channels of 16 bits, highest bit first. `ws` low = left, high = right. `ws` and `sd` change after the falling clock edge and are taken at the rising edge.
    The first bit of a channel comes one clock after `ws` has changed. Settings: `speed` (clock `sck` in Hz).
    A frame of the controller is one sample [left, right], two numbers of 16 bits. The samples follow each other without a gap; after the last one the clock may stop or go on with zeros. The target reports the samples.
    `ws` rests high before the first sample, so that its first fall marks the first left channel."""
    name = 'i2s'; title = 'I2S audio'; wires = {'sck': 'down', 'ws': 'up', 'sd': 'down'}; cases = [dict(speed=1000000)]
    def make(s, r, c): a = [[r.randrange(1, 65536), r.randrange(1, 65535)] for _ in range(8)]; return Talk(a, [], [], a, a, 8 * 32e6 / c['speed'] + 5)
    def own(s, w, c):
        r = w.turns('sck', 1); b = [(w.at('ws', t - .004), w.at('sd', t - .004)) for t in r]; out = []; i = next(i for i, x in enumerate(b) if x[0] == 0) + 1
        while i + 31 < len(b): need([x[0] for x in b[i:i + 32]] == [0] * 15 + [1] * 16 + [b[i + 31][0]], 'ws at the wrong place'); out.append([msb([x[1] for x in b[i:i + 16]]), msb([x[1] for x in b[i + 16:i + 32]])]); i += 32
        while out and out[-1] == [0, 0]: out.pop()
        return out
    def read(s, w, c):
        x = w.sigrok('i2s:sck={sck}:ws={ws}:sd={sd}', 'i2s=left:right'); own = s.own(w, c); y = [int(q.split(': ')[1], 16) for q in x if ':' in q]
        f = [q for p in own for q in p]; need([q for q in y if q][:len(f) - 1] == [q for q in f if q][:len(f) - 1], f'sigrok reads {x[:6]}'); return own
    def hold(s, w, c): w.steady('sck', 1e6 / c['speed'], .03)


@language
class Can(Lang):
    """One wire `c`: the bus as a chip sees it behind its transceiver, open drain (50 ns): low = dominant (0). CAN 2.0 A and B: start bit, identifier, control, data, CRC-15 (polynomial 0x4599), delimiter, acknowledge, end; a stuff bit after five equal bits.
    Settings: `baud`. The controller sends data frames, the target listens and acknowledges every good frame.
    A frame of the controller is [identifier, extended, data ...]: extended = 0 for 11 bits, 1 for 29 bits, 0 to 8 bytes of data. The target reports the same. A damaged frame must not be reported."""
    name = 'can'; checked = True; title = 'CAN 2.0 A and B'; wires = {'c': 'od:50'}; cases = [dict(baud=500000), dict(baud=125000, clock=24)]
    def make(s, r, c):
        a = []
        for k in range(3): e = (0, 1, r.randrange(2))[k]; a.append([r.randrange(1 << (29 if e else 11)), e, *rb(r, r.choice((0, 1, 3, 8)) if k else 3)])
        
        for x in a: x[0] ^= (x[0] >> (22 if x[1] else 4) & 0x7F == 0x7F) << (28 if x[1] else 10)              # the standard forbids seven ones at the start
        return Talk(a, [], [], a, a, sum(80 + 10 * len(x) for x in a) * 1e6 / c['baud'], 20)
    def read(s, w, c):
        x = w.sigrok('can:can_rx={c}:nominal_bitrate=%d' % c['baud'], 'can=id:full-id:dlc:data:ack-slot:warnings'); out = []; n = 0
        for q in x:
            m = re.search(r'\((0x[0-9a-f]+)\)', q)
            if q.startswith('Identifier:'): out.append([int(m[1], 16), 0])
            elif q.startswith('Full Identifier:'): out[-1][:2] = [int(m[1], 16), 1]
            elif q.startswith('Data length code:'): n = int(q.split(': ')[1])
            elif q.startswith('Data byte'): out[-1].append(int(q.split(': ')[1], 16))
            elif q.startswith('ACK slot'): need(q == 'ACK slot: ACK', 'no acknowledge')
            else: raise Bad('sigrok: ' + q)
        return out
    def hold(s, w, c):
        T = 1e6 / c['baud']; e = w.edges('c'); need(e[0][1] == 1, 'the bus does not rest high'); end = 0
        for x, v in e[1:]:
            if v or x < end: continue
            stop = s.frame(w, x, T); end = stop + 9.5 * T; last = x
            for y, _ in e:
                if x < y < stop - .5 * T: d = (y - last) / T; need(abs(d - round(d)) <= .015 * d + .1, f'{d:.2f} bits between two edges: wrong speed'); last = y
    def frame(s, w, t, T):
        """checks stuffing and CRC -> the time at which the CRC ends. Every edge sets the bit clock right, as in a real receiver."""
        b = []; run = 0; last = None; size = 99; turns = w.turns('c', None, t); i = 0; m = t + T / 2; k = 0
        while len(b) < size:
            while i < len(turns) and turns[i] < m:
                if k: m = turns[i] + T / 2
                i += 1
            v = w.at('c', m); m += T; k += 1
            if run == 5: need(v != last, 'a stuff bit is missing'); last = v; run = 1; continue
            run = run + 1 if v == last else 1; last = v; b.append(v); n = 39 if len(b) > 13 and b[13] else 19
            if len(b) == n: size = n + 8 * min(8, msb(b[-4:])) + 15
        need(crc(b[:-15], 15, 0x4599) == msb(b[-15:]), 'wrong CRC on the wire'); return m - T / 2 + (T if run == 5 else 0)


def pid(i): return i | par(i & 0x17) << 6 | (par(i & 0x3A) ^ 1) << 7
def lin_sum(b):
    t = 0
    for v in b: t += v; t -= 255 * (t > 255)
    return ~t & 255
@language
class Lin(Lang):
    """One wire `d`, open drain with a resistor (2 us). A header from the controller: break (low for 13 to 16 bits), high for 1 to 2 bits, then bytes as on a UART 8N1: 0x55, the protected identifier. Then the answer: data bytes and a checksum.
    Protected identifier: bits 0 to 5 = id, bit 6 = id0 ^ id1 ^ id2 ^ id4, bit 7 = not (id1 ^ id3 ^ id4 ^ id5). Checksum: add the protected identifier and the data; after each addition above 255 subtract 255; send the inverse of the sum.
    Settings: `baud`, `data_bytes`: length of every answer without the checksum. The controller itself answers identifiers from 0 to 31, the target answers identifiers from 32 to 59. The answer starts at most 10 bits after the header.
    A frame of the controller is [id, data ...] for its own identifiers, or [id] if the target has to answer. The target sends one frame [data ...] for each of these.
    The target reports [id, data ...] or [id]. The controller reports [data ...] for each answer of the target. A header with wrong parity bits or an answer with a wrong checksum must not be reported."""
    name = 'lin'; checked = True; title = 'LIN car bus'; wires = {'d': 'od:2000'}; cases = [dict(baud=19200, data_bytes=2, clock=12)]
    def make(s, r, c):
        i = [r.randrange(32), r.randrange(32, 60), r.randrange(32, 60), r.randrange(32)]; d = [rb(r, 2) for _ in i]; a = [[x, *y] if x < 32 else [x] for x, y in zip(i, d)]; b = [y for x, y in zip(i, d) if x > 31]
        return Talk(a, b, b, a, [[pid(x), *y, lin_sum([pid(x), *y])] for x, y in zip(i, d)], 4 * 70e6 / c['baud'], 5000)
    def read(s, w, c):
        x = w.sigrok('uart:rx={d}:baudrate=%d,lin' % c['baud'], 'lin', step_ns=100); own = s.own(w, c); f = [int(q.split('0x')[1], 16) for q in x if '0x' in q]; need(f == [v for y in own for v in y[1:]] and x.count('Break condition') == len(own) == x.count('Sync'), f'sigrok reads {x[:8]}'); return own
    def own(s, w, c):
        T = 1e6 / c['baud']; out = []; k = [(t, l) for t, l in w.pulses('d', 0) if l > 11 * T]
        for i, (t, l) in enumerate(k):
            need(12.8 * T <= l <= 16.5 * T, f'break of {l / T:.1f} bits'); z = k[i + 1][0] if i + 1 < len(k) else 1e18; ch = w.cut(t + l + .01, z).chars('d', T, glitch=2.5); need(ch[0][0] - t - l >= .8 * T and ch[0][2] == 0x55, 'the sync byte'); out.append([x[2] for x in ch[1:]])
            for x, y in zip(ch, ch[1:]): need(y[0] - x[1] < 12 * T, 'a pause inside a frame')
        return out


@language
class Dmx(Lang):
    """One wire `d`, rests high. 250000 baud, 8 data bits (lowest first), no parity, 2 stop bits. A packet: break (low for 92 to 200 us), high for 12 to 50 us, then the start code and the slots, one character each, with pauses of at most 50 us.
    Settings: `slots`: characters in each packet, start code included. A frame of the controller is one packet: [start code, slots ...]. The target reports the same."""
    name = 'dmx512'; title = 'DMX512 stage light'; wires = {'d': 'up'}; cases = [dict(slots=9, clock=24)]
    def make(s, r, c): a = [[0, *rb(r, c['slots'] - 1)] for _ in range(3)]; return Talk(a, [], [], a, a, 3 * (200 + 44 * c['slots']), 100)
    def read(s, w, c):
        own = []; k = [(t, l) for t, l in w.pulses('d', 0) if l > 60]
        for i, (t, l) in enumerate(k):
            need(88 <= l <= 205, f'break of {l:.0f} us'); z = k[i + 1][0] if i + 1 < len(k) else 1e18; ch = w.cut(t + l + .01, z).chars('d', 4, stop=2)
            x = w.cut(t - 20, z).sigrok('dmx512:dmx={d}', 'dmx512=data'); need([int(q.split(' / ')[0]) for q in x] == [q[2] for q in ch], f'sigrok reads {x[:4]}')
            need(8 <= ch[0][0] - t - l <= 55, 'the high time after the break'); own.append([q[2] for q in ch])
            for p, q in zip(ch, ch[1:]): need(q[0] - p[1] < 55, 'a pause between two slots')
        return own


@language
class Ws2812(Lang):
    """One wire `d`, rests low. Every bit is a high pulse: 0 = 350 ns, 1 = 700 ns, one bit takes 1250 ns (all +- 80 ns). Highest bit first, three bytes for each lamp, no pause inside a frame. A frame ends when the wire is low for 280 us or more.
    A frame of the controller is a list of bytes (a multiple of 3). The target reports the same frames."""
    name = 'ws2812'; title = 'WS2812 lamps'; wires = {'d': 'down'}; cases = [dict()]
    def make(s, r, c): a = [rb(r, 3 * n) for n in (3, r.randint(1, 4))]; return Talk(a, [], [], a, a, sum(len(x) for x in a) * 10 + 700, 50)
    def read(s, w, c):
        x = w.sigrok('rgb_led_ws281x:din={d}', 'rgb_led_ws281x=rgb'); p = w.pulses('d', 1); own = [[]]
        for i, (t, l) in enumerate(p):
            one = l > .525; near(l, .7 if one else .35, .085, 'pulse')
            if i and t - p[i - 1][0] > 200: need(t - p[i - 1][0] >= 280, 'the pause between two frames'); own.append([])
            elif i: near(t - p[i - 1][0], 1.25, .085, 'time of a bit')
            own[-1].append(int(one))
        own = [bytes_msb(q) for q in own]; f = [f'#{y[i + 1]:02x}{y[i]:02x}{y[i + 2]:02x}' for y in own for i in range(0, len(y), 3)]; need(x[:len(f) - 1] == f[:len(f) - 1], f'sigrok reads {x[:4]}'); return own


@language
class Nec(Lang):
    """One wire `d` behind an infrared receiver: rests high, low while light is on. Start: low 9 ms, high 4.5 ms. Then 32 bits: each low 562 us, then high 562 us for a 0 or 1687 us for a 1. At the end low 562 us. All times +- 5 %.
    The four bytes, each lowest bit first: address, inverse of the address, command, inverse of the command. At least 1.5 ms high between two frames.
    A frame of the controller is [address, command]. The target reports the same."""
    name = 'ir-nec'; title = 'Infrared remote control, NEC'; wires = {'d': 'up'}; cases = [dict(clock=6)]
    def make(s, r, c): a = [[r.randrange(256), r.randrange(256)] for _ in range(2)]; return Talk(a, [], [], a, a, 2 * 70000, 80000)
    def read(s, w, c):
        x = w.sigrok('ir_nec:ir={d}', 'ir_nec=addr:cmd', step_ns=1000); L = w.levels('d'); own = []; i = 0
        while i < len(L):
            near(L[i][2], 9000, 450, 'start, low'); near(L[i + 1][2], 4500, 225, 'start, high'); b = []; i += 2
            for k in range(32): near(L[i][2], 562, 40, 'low part of a bit'); one = L[i + 1][2] > 1100; near(L[i + 1][2], 1687 if one else 562, 85 if one else 40, 'high part of a bit'); b.append(int(one)); i += 2
            near(L[i][2], 562, 40, 'end'); q = bytes_lsb(b); need(q[0] ^ q[1] == 255 == q[2] ^ q[3], 'the inverse bytes'); own.append([q[0], q[2]]); need(L[i + 1][2] > 1500, 'the pause between two frames'); i += 2
        need([int(q.split('0x')[1], 16) for q in x] == [q for p in own for q in p], f'sigrok reads {x[:4]}'); return own


@language
class Rc5(Lang):
    """One wire `d` behind an infrared receiver: rests high, low while light is on. 14 bits of 1778 us (+- 2 %), each in two halves: 1 = high, then low. 0 = low, then high.
    The bits: 1, 1, 0 (toggle bit, always 0 here), 5 bits address, 6 bits command, highest bit first. Because the wire rests high, a frame is seen from the middle of the first bit on. At least 5 ms high between two frames.
    A frame of the controller is [address, command]. The target reports the same."""
    name = 'ir-rc5'; title = 'Infrared remote control, RC5'; wires = {'d': 'up'}; cases = [dict(clock=6)]
    def make(s, r, c): a = [[r.randrange(32), r.randrange(64)] for _ in range(3)]; return Talk(a, [], [], a, a, 3 * 25000, 32000)
    def read(s, w, c):
        own = []; end = 0; H = 889; x = []
        for t in w.turns('d', 0):
            if t < end: continue
            h = [w.at('d', t + (k - .5) * H) for k in range(28)]; end = t + 27 * H; b = []
            for p, q in zip(h[::2], h[1::2]): need(p != q, 'no change in the middle of a bit'); b.append(p)
            for y in w.turns('d', None, t, end - H / 2): d = (y - t) / H; need(abs(d - round(d)) < .02 * d / 2 + .05, f'an edge after {d:.2f} half bits: wrong speed')
            need(b[:3] == [1, 1, 0], 'the first bits'); own.append([msb(b[3:8]), msb(b[8:])]); x += w.cut(t - 3000, end + 3000).sigrok('ir_rc5:ir={d}', 'ir_rc5=address:command', step_ns=1000)     # one frame at a time: the decoder misses a frame after one that ends with a 1
        need([int(re.search(r': (\d+)', q)[1]) for q in x] == [q for p in own for q in p], f'sigrok reads {x[:4]}'); return own


@language
class Ps2(Lang):
    """Wires `clk` and `dat`, open drain with resistors (1 us), both rest high. The controller is the keyboard: it always makes the clock (12.5 kHz, low and high for 40 us each, +- 10 us). The target is the computer.
    From keyboard to computer, 11 bits: 0, 8 data bits (lowest first), odd parity, 1. The data changes while the clock is high, at least 5 us before it falls, and is taken when the clock falls.
    From computer to keyboard: the computer pulls `clk` low for 100 to 200 us, pulls `dat` low, then lets go of `clk`. Within 1 ms the keyboard starts to make clocks. The computer changes `dat` while the clock is low: 8 data bits, odd parity, then 1 (lets go);
    the keyboard takes each bit while the clock is high or when it rises. With one more clock the keyboard pulls `dat` low (acknowledge), then lets go of both.
    Settings: `direction`: 'keys' or 'commands'. Keys: every frame of the controller is one byte, the target reports it. Commands: every frame of the target is one byte, the controller reports it."""
    name = 'ps2'; title = 'PS/2 keyboard'; wires = {'clk': 'od:1000', 'dat': 'od:1000'}; cases = [dict(direction='keys', clock=12), dict(direction='commands', clock=12)]
    def make(s, r, c):
        d = [[x] for x in rb(r, 3)]; k = c['direction'] == 'keys'; return Talk(d if k else [], [] if k else d, [] if k else d, d if k else [], [x[0] for x in d], 3 * 1400, 300 if k else 0)
    def read(s, w, c):
        p = w.pulses('clk', 0); out = []; i = 0; host = c['direction'] == 'commands'
        while i < len(p):
            if host: t, l = p[i]; need(95 <= l <= 230, f'the computer holds the clock low for {l:.0f} us'); need(w.at('dat', t + l + 2) == 0, 'no request to send'); i += 1
            q = p[i:i + 11]; i += 11; need(len(q) == 11, f'{len(q)} clocks'); b = [w.at('dat', t + l - .5 if host else t - .5) for t, l in q]
            for t, l in q: need(28 <= l <= 52, f'clock low for {l:.0f} us')
            for (x, l), (y, _) in zip(q, q[1:]): need(68 <= y - x <= 95, f'a clock of {y - x:.0f} us')
            if host: need(b[9] == 1 and w.at('dat', q[10][0] + q[10][1] - .5) == 0, 'stop bit or acknowledge'); b = b[:9]
            else:
                need(b[0] == 0 and b[10] == 1, 'start or stop bit'); b = b[1:10]
                for t, l in q: need(not w.turns('dat', None, t - 4, t + 4), 'data changes too close to the falling clock')
            need(sum(b) % 2 == 1, 'odd parity'); out.append(lsb(b[:8]))
        return out


@language
class Swd(Lang):
    """Wires `clk` (from the controller, the probe) and `dio` (both, rests high). Every bit is taken at the rising clock edge. The controller changes `dio` after the falling edge, the target after the rising edge. Lowest bit first everywhere.
    A transfer: 8 request bits from the controller: 1, port (0 = DP, 1 = AP), direction (1 = read), address bit 2, address bit 3, parity (even, over the four bits before), 0, 1. One clock without a driver. 3 bits from the target: 1, 0, 0 (= OK).
    Read: 32 data bits and even parity from the target, then one clock without a driver. Write: one clock without a driver, then 32 data bits and even parity from the controller.
    Settings: `speed`. No line reset is needed. Between two transfers `dio` is high and the clock may stop, or zeros are clocked (idle).
    Frames of the controller: read [1, port, address], write [0, port, address, value]; address = 0, 4, 8 or 12, value = 32 bits. The target always answers OK. It sends one frame for each transfer: [value] for a read, an empty frame for a write.
    The controller reports [value] for each read. The target reports all transfers in the form of the controller's frames."""
    name = 'swd'; title = 'ARM Serial Wire Debug'; wires = {'clk': 'down', 'dio': 'up'}; cases = [dict(speed=1000000)]
    def make(s, r, c):
        v = lambda: r.choice((r.getrandbits(32), r.getrandbits(32), 0, 0xFFFFFFFF, 1 << r.randrange(32))); a = []; b = []
        for k in range(4):
            rd = (1, 0, r.randrange(2), r.randrange(2))[k]; h = [rd, r.randrange(2), 4 * r.randrange(4)]; a.append(h if rd else h + [v()])
            b.append([v()] if rd else [])
        return Talk(a, b, [x for x in b if x], a, [x + y for x, y in zip(a, b)], 4 * 60e6 / c['speed'], 40)
    def read(s, w, c):
        b = [(w.at('dio', t - .004)) for t in w.turns('clk', 1)]; out = []; i = 0
        while i < len(b):
            if not b[i]: i += 1; continue
            if i + 45 > len(b): need(all(b[i:]), 'bits after the last transfer'); break
            q = b[i:i + 8]; need(sum(q[1:5]) % 2 == q[5] and q[6:] == [0, 1], f'request {q}'); need(b[i + 9:i + 12] == [1, 0, 0], 'the answer is not OK'); d = b[i + 12:i + 45] if q[2] else b[i + 13:i + 46]
            need(sum(d) % 2 == 0, 'parity of the data'); out.append([q[2], q[1], 4 * q[3] + 8 * q[4], lsb(d[:32])]); i += 46
        return out
    def hold(s, w, c):
        w.steady('clk', 1e6 / c['speed'], .03); x = w.sigrok('swd:swclk={clk}:swdio={dio}:strict_start=no', 'swd'); own = s.read(w, c); need([int(q, 16) for q in x if q.startswith('0x')] == [q[3] for q in own] and x.count('OK') == len(own), f'sigrok reads {x[:6]}')
        for t in w.turns('clk', 1): need(not w.turns('dio', None, t - .05, t), 'dio changes just before the clock rises')


@language
class Jtag(Lang):
    """Wires `tck`, `tms`, `tdi` (from the controller), `tdo` (from the target). `tms`, `tdi` and `tdo` change after the falling clock edge and are taken at the rising edge.
    First 5 clocks with tms = 1 and one with tms = 0. Then the scans, each from the rest state and back to it: tms = 1 (for the instruction register 1, 1), then 0, 0, then n clocks that shift n bits, lowest first (tms = 0, in the last one 1), then tms = 1, 0.
    Bit k of tdo is taken in the same clock as bit k of tdi. Outside of a shift tdi and tdo have no meaning.
    After every scan the controller adds clocks with tms = 0 until the number of clocks since the start is a multiple of 8. There are no other extra clocks.
    Settings: `speed`. A frame of the controller is one scan: [which, n, value]: which = 0 for the instruction register, 1 for the data register; value = the n bits for tdi (n up to 32).
    The target sends for every scan a frame with the same `which` and `n`: [which, n, value for tdo]. The controller reports [value] from tdo for each scan, the target reports [which, n, value] from tdi."""
    name = 'jtag'; title = 'JTAG'; wires = {'tck': 'down', 'tms': 'up', 'tdi': 'up', 'tdo': 'up'}; cases = [dict(speed=400000)]
    def make(s, r, c):
        k = [(0, r.randint(4, 8)), (1, 32), (1, r.randint(2, 31))]; a = [[w, n, r.getrandbits(n)] for w, n in k]; b = [[w, n, r.getrandbits(n)] for w, n in k]
        return Talk(a, b, [[x[2]] for x in b], a, [x + [y[2]] for x, y in zip(a, b)], sum(n + 14 for _, n in k) * 1.2e6 / c['speed'] + 20)
    def read(s, w, c):
        b = [(w.at('tms', t - .004), w.at('tdi', t - .004), w.at('tdo', t - .004)) for t in w.turns('tck', 1)]; st = 'x'; out = []; ones = 0; sh = None
        go = {'reset': ('idle', 'reset'), 'idle': ('idle', 'seldr'), 'seldr': ('capdr', 'selir'), 'selir': ('capir', 'reset'), 'capdr': ('shdr', 'exdr'), 'capir': ('shir', 'exir'), 'shdr': ('shdr', 'exdr'), 'shir': ('shir', 'exir'), 'exdr': ('pause', 'upd'), 'exir': ('pause', 'upd'), 'upd': ('idle', 'seldr')}
        need(len(b) % 8 == 0, f'{len(b)} clocks: no multiple of 8')
        for tms, tdi, tdo in b:
            ones = ones + 1 if tms else 0
            if st in ('shdr', 'shir'): sh.append((tdi, tdo))
            if ones >= 5: st = 'reset'; continue
            if st == 'x': continue
            old = st; need(st in go, 'a way through the states that the text does not have'); st = go[st][tms]
            if st in ('shdr', 'shir') and old[0] == 'c': sh = []
            if st == 'upd': out.append([int(old == 'exdr'), len(sh), lsb([x for x, _ in sh]), lsb([y for _, y in sh])])
        return out
    def hold(s, w, c):
        w.steady('tck', 1e6 / c['speed'], .03); x = w.sigrok('jtag:tck={tck}:tms={tms}:tdi={tdi}:tdo={tdo}', 'jtag=bitstring-tdi:bitstring-tdo'); own = s.read(w, c); f = sorted(('DR' if k else 'IR', n, v) for k, n, p, q in own for v in (p, q))
        g = sorted((q[:2], int(re.search(r'(\d+) bits', q)[1]), int(re.search(r'\(0x([0-9a-f]+)\)', q)[1], 16)) for q in x); need(f == g, f'sigrok reads {x[:3]}')
        for t in w.turns('tck', 1): need(not any(w.turns(n, None, t - .1, t + .02) for n in ('tms', 'tdi', 'tdo')), 'data changes too close to the rising clock')


@language
class Mdio(Lang):
    """Wires `mdc` (from the controller) and `mdio` (both, rests high), taken at the rising clock edge, highest bit first. A frame: 32 ones, 0, 1, operation (0, 1 = write; 1, 0 = read), 5 bits PHY, 5 bits register, two bits for the turn, 16 bits data.
    Write: the turn bits are 1, 0 and the data comes from the controller. Read: in the first turn bit nobody drives, in the second one the target drives 0, then 16 bits from the target. The controller changes `mdio` after the falling edge of the clock; the target too.
    Settings: `speed`. Frames of the controller: write [phy, register, value], read [phy, register]. The target sends one frame [value] for each read. The controller reports [value] for each read, the target reports the controller's frames."""
    name = 'mdio'; title = 'MDIO (Ethernet PHY registers)'; wires = {'mdc': 'down', 'mdio': 'up'}; cases = [dict(speed=1500000)]
    def make(s, r, c):
        a = []; b = []
        for k in range(4):
            h = [r.randrange(32), r.randrange(32)]; v = r.choice((r.getrandbits(16), 0, 0xFFFF, r.getrandbits(16)))
            if (0, 1, r.randrange(2), r.randrange(2))[k]: a.append(h); b.append([v])
            else: a.append(h + [v])
        n = iter(b); return Talk(a, b, b, a, [[1, *x, *next(n)] if len(x) == 2 else [0, *x] for x in a], 4 * 70e6 / c['speed'], 30)
    def read(s, w, c):
        b = [w.at('mdio', t - .004) for t in w.turns('mdc', 1)]; out = []; i = 0; one = 0
        while i < len(b):
            if b[i]: one += 1; i += 1; continue
            need(one >= 32, f'only {one} ones in front'); f = b[i:i + 32]; need(len(f) == 32 and f[1] == 1 and f[2] != f[3], 'start or operation'); need(f[15] == 0 and (f[2] or f[14]), 'the two turn bits'); out.append([f[2], msb(f[4:9]), msb(f[9:14]), msb(f[16:])]); i += 32; one = 0
        return out
    def hold(s, w, c):
        w.steady('mdc', 1e6 / c['speed'], .03); x = w.sigrok('mdio:mdc={mdc}:mdio={mdio}', 'mdio=decode'); f = [f'{"READ: " if k else "WRITE:"} {v:04X} PHYAD: {p:02d} REGAD: {q:02d}' for k, p, q, v in s.read(w, c)]; need(x == f, f'sigrok reads {x[:2]}')
        for t in w.turns('mdc', 1): need(not w.turns('mdio', None, t - .05, t + .01), 'mdio changes too close to the rising clock')


@language
class Microwire(Lang):
    """A small memory on the wires `cs` (rests low, high during a transfer), `sk` (clock, rests low), `di` (controller to target), `do` (target to controller). Bits are taken at the rising clock edge and change after the falling edge, highest bit first.
    A transfer: start bit 1, operation (0, 1 = write; 1, 0 = read), 6 bits address, 16 bits data. Write: the data is on `di`. Read: the data is on `do`; its first bit is taken at the first rising edge after the last address bit. `cs` is low for at least 1 us between two transfers.
    Settings: `speed`. Frames of the controller: write [address, value], read [address]. The target sends one frame [value] for each read. The controller reports [value] for each read, the target reports the controller's frames."""
    name = 'microwire'; title = 'Microwire (93C46 memory)'; wires = {'cs': 'down', 'sk': 'down', 'di': 'down', 'do': 'up'}; cases = [dict(speed=1000000)]
    def make(s, r, c):
        a = []; b = []
        for k in range(4):
            v = r.choice((r.getrandbits(16), 0, 0xFFFF, r.getrandbits(16)))
            if (0, 1, r.randrange(2), r.randrange(2))[k]: a.append([r.randrange(64)]); b.append([v])
            else: a.append([r.randrange(64), v])
        n = iter(b); return Talk(a, b, b, a, [[1, *x, *next(n)] if len(x) == 1 else [0, *x] for x in a], 4 * 30e6 / c['speed'], 40)
    def read(s, w, c):
        out = []
        for v, t, l in w.levels('cs'):
            if not v: need(l >= .95, 'cs is low for less than 1 us'); continue
            e = w.turns('sk', 1, t, t + l); di = [w.at('di', x - .004) for x in e]; do = [w.at('do', x - .004) for x in e]; i = di.index(1); need(i == 0 and len(e) == 25, f'{len(e)} clocks in a transfer'); need(di[1] != di[2], 'operation')
            out.append([di[1], msb(di[3:9]), msb((do if di[1] else di)[9:25])])
        return out
    def hold(s, w, c):
        w.steady('sk', 1e6 / c['speed'], .03); x = w.sigrok('microwire:cs={cs}:sk={sk}:si={di}:so={do},eeprom93xx:addresssize=6', 'eeprom93xx'); f = [q for k, a, v in s.read(w, c) for q in ('Read word' if k else 'Write word', f'Address: 0x{a:04x}', f'Data: 0x{v:04x}')]; need(x == f, f'sigrok reads {x[:3]}')


def crc16_modbus(b):
    c = 0xFFFF
    for v in b:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return [c & 255, c >> 8]
@language
class Modbus(Lang):
    """One wire `d`, rests high, characters as on a UART 8N1. Controller and target take turns. A message is a row of characters with pauses of at most 1.5 characters; its last two bytes are a CRC, low byte first: start 0xFFFF, for each byte: xor it to the low byte,
    then 8 times shift right and xor 0xA001 if a 1 fell out. A message ends with a silence of at least 3.5 characters. The target answers after this silence, at the latest 20 ms after the request. The controller waits 3.5 characters after an answer before it goes on.
    Settings: `baud`. A frame of the controller is a request without its CRC, frame k of the target is the answer to request k, also without CRC. Both sides report the messages of the other side without CRC (a message with a wrong CRC must not be reported)."""
    name = 'modbus'; title = 'Modbus RTU'; wires = {'d': 'up'}; cases = [dict(baud=19200, clock=48)]
    def make(s, r, c):
        a = []; b = []
        for _ in range(2): n = r.randint(1, 2); u = r.randrange(1, 248); a.append([u, 3, 0, r.randrange(256), 0, n]); b.append([u, 3, 2 * n, *rb(r, 2 * n)])
        return Talk(a, b, b, a, [x for p in zip(a, b) for x in p], sum(len(x) + 8 for x in a + b) * 10e6 / c['baud'], 4000)
    def read(s, w, c):
        T = 1e6 / c['baud']; ch = w.chars('d', T); m = []; end = -1e9
        for t, z, v in ch:
            g = (t - end) / T
            if g > 34.4: m.append([])
            else: need(g < 15.5, f'a silence of {g / 10:.1f} characters inside a message')
            m[-1].append(v); end = z
        x = w.sigrok('uart:rx={d}:baudrate=%d,modbus:scchannel=RX:cschannel=RX' % c['baud'], 'modbus'); need(not any('incorrect' in q for q in x), f'sigrok: {[q for q in x if "incorrect" in q][:2]}')
        for q in m: need(q[-2:] == crc16_modbus(q[:-2]), 'wrong CRC on the wire')
        return [q[:-2] for q in m]


def crc16_usb(b): c = crc16_modbus(b); return [c[0] ^ 255, c[1] ^ 255]
def token(p, addr, ep):
    v = addr | ep << 7; k = crc(to_lsb(v, 11), 5, 5, 31, 31); v |= int(f'{k:05b}'[::-1], 2) << 11; return [p, v & 255, v >> 8]
@language
class UsbLow(Lang):
    """Wires `dp` and `dm`, low speed: 1.5 Mbit/s, at rest dp = 0, dm = 1 (this level is called J, dp = 1, dm = 0 is K). Every packet: 8 bits 0,0,0,0,0,0,0,1 for the start, then the bytes, lowest bit first, then both wires low for 2 bits, then J for at least 1 bit.
    A 0 changes the level, a 1 keeps it. After six ones a 0 is put in. The controller is the computer, the target is the device. Speed +- 1.5 %.
    A frame of the controller is [answer, bytes ...]: one packet with all its bytes from the packet identifier to the CRC (the exam has made the CRC). answer = 1: the device answers this packet, 2 to 7 bits after its end. The controller sends its next packet at least 50 us after the end of the last one (or after the answer).
    The target sends one frame for every packet of the controller: its answer, or an empty frame = say nothing. Both sides report the packets of the other side (bytes from the packet identifier to the CRC)."""
    name = 'usb-low'; title = 'USB 1.1, low speed'; wires = {'dp': 'down', 'dm': 'up'}; cases = [dict(speed=1500000)]
    def make(s, r, c):
        ad = r.randrange(1, 128); q = rb(r, 8); d = rb(r, r.randint(1, 8)); out = [255, 255, *rb(r, 2)]
        a = [[0, *token(0x2D, ad, 0)], [1, 0xC3, *q, *crc16_usb(q)], [1, *token(0x69, ad, 0)], [0, 0xD2], [0, *token(0xE1, ad, 1)], [1, 0x4B, *out, *crc16_usb(out)]]; b = [[], [0xD2], [0x4B, *d, *crc16_usb(d)], [], [], [0x5A]]
        n = [x for p, y in zip(a, b) for x in ([p[1:], y] if y else [p[1:]])]; return Talk(a, b, [x for x in b if x], [x[1:] for x in a], n, 700, 240)
    def own(s, w, c):
        T = 1e6 / c['speed']; ev = sorted({t for n in ('dp', 'dm') for t in w.turns(n)}); lv = []; out = []
        for i, t in enumerate(ev):
            l = (ev[i + 1] if i + 1 < len(ev) else 1e18) - t; v = {(0, 1): 'J', (1, 0): 'K', (0, 0): '0', (1, 1): 'x'}[w.at('dp', t), w.at('dm', t)]
            if l > .05: lv.append([v, t, l])
        i = 0
        while i < len(lv):
            if lv[i][0] == 'J': i += 1; continue
            need(lv[i][0] == 'K', f'the packet begins with {lv[i][0]}'); s_ = ''
            while lv[i][0] in 'JK':
                l = (lv[i + 1][1] if i + 1 < len(lv) else 1e18) - lv[i][1]; need(l < 1e6, 'a packet without an end'); d = l / T; need(round(d) >= 1 and abs(d - round(d)) < .12 + .02 * d, f'a level of {d:.2f} bits: wrong speed'); s_ += lv[i][0] * round(d); i += 1
            need(lv[i][0] == '0' and 1.8 < lv[i][2] / T < 2.3, 'the end of the packet'); need(lv[i + 1][0] == 'J', 'after the end'); i += 1; b = [int(x == y) for x, y in zip('J' + s_, s_)]; d = []; one = 0
            for x in b:
                if one == 6: need(x == 0, 'the 0 after six ones is missing'); one = 0; continue
                d.append(x); one = one + 1 if x else 0
            q = bytes_lsb(d); need(q[0] == 0x80, 'the start'); out.append(q[1:])
        return out
    def read(s, w, c):
        own = s.own(w, c); x = w.sigrok('usb_signalling:dp={dp}:dm={dm}:signalling=low-speed,usb_packet:signalling=low-speed', 'usb_packet=packet-setup:packet-out:packet-data0:packet-data1:packet-ack:packet-in:packet-nak'); need(len(x) == len(own), f'sigrok reads {len(x)} packets: {x[:3]}')
        for q, p in zip(x, own):
            if 'DATA' in q: need([int(y, 16) for y in re.findall(r'\b[0-9A-F]{2}\b', q.split('[')[1])] == p[1:-2], f'sigrok reads {q}')
            elif 'ADDR' in q: need(int(re.search(r'ADDR (\d+)', q)[1]) == p[1] & 127, f'sigrok reads {q}')
        return own


@language
class Dali(Lang):
    """One wire `d`, open drain with a resistor (10 us), rests high. 1200 bit/s, each bit in two halves of 416.7 us (+- 5 %): 1 = low, then high. 0 = high, then low. The controller sends 17 bits: 1, 8 bits address, 8 bits command, highest bit first, then the wire is high for at least 4 half bits.
    The target may answer 2.9 to 9.2 ms after the last bit of a command: 9 bits: 1, 8 bits, then high for 4 half bits. At least 10 ms between a command without an answer, or an answer, and the next command.
    A frame of the controller is [address, command]. The target sends one frame for each command: [answer], or an empty frame for no answer. The target reports the commands, the controller reports the answers (one frame for each answer, nothing for no answer)."""
    name = 'dali'; title = 'DALI lamps'; wires = {'d': 'od:10000'}; cases = [dict(clock=6)]
    def make(s, r, c):
        a = [[r.randrange(256), r.randrange(256)] for _ in range(3)]; b = [[r.randrange(256)], [], [r.randrange(256)]]; return Talk(a, b, [x for x in b if x], a, [x for p, q in zip(a, b) for x in ([p, q] if q else [p])], 3 * 40000, 44000)
    def read(s, w, c):
        H = 1e6 / 2400; out = []; end = 0; e = w.edges('d')
        for t in w.turns('d', 0):
            if t < end: continue
            b = []; k = 0
            while True:
                h = w.at('d', t + (k + .5) * H), w.at('d', t + (k + 1.5) * H); k += 2
                if h == (1, 1): break
                need(h[0] != h[1], 'no change in the middle of a bit'); b.append(h[1])
            for x in w.turns('d', 0, t, t + k * H): d = (x - t) / H; need(abs(d - round(d)) < .05 + .02 * d, f'an edge after {d:.2f} half bits: wrong speed')
            need(b[0] == 1 and len(b) in (9, 17), f'{len(b)} bits'); gap = t - end
            if len(b) == 9: need(2900 - 2 * H <= t - last <= 9300, f'the answer comes after {t - last:.0f} us')
            last = t + (k - 2) * H; end = last + H; out.append(bytes_msb(b[1:]))
        x = w.sigrok('dali:dali={d}', 'dali=raw:reply'); g = [q for q in x if q != 'Startbit: 1']; need(g == [q for y in out for q in ([f'Raw data: {v:02X}' for v in y] if len(y) == 2 else [f'Reply: {y[0]:02X}', f'Reply: {y[0]}'])] and x.count('Startbit: 1') == len(out), f'sigrok reads {x[:8]}'); return out
