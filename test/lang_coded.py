# Group "coded": line codes with a clock inside, bit stuffing, check sequences.
from functools import partial                                                                        # checks with arguments, in a form that run.py can send to its worker processes
def crc_msb(bits, width, poly, init):
    """CRC over a list of bits, highest bit first"""
    c = init
    for b in bits:
        f = c >> width - 1 & 1 ^ b; c = c << 1 & (1 << width) - 1
        if f: c ^= poly
    return c
def lsb_bits(by): return [v >> i & 1 for v in by for i in range(8)]
def msb_bits(by): return [v >> i & 1 for v in by for i in range(7, -1, -1)]
def fcs(by):
    """HDLC check sequence (CRC-16/X-25) as the two bytes that follow on the wire. zlib-style, bit-reversed: not how the program does it"""
    c = 0xFFFF
    for v in by:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0x8408 if c & 1 else 0)
    c ^= 0xFFFF; return [c & 255, c >> 8]
def call(s, ssid, last): return [ord(c) << 1 for c in f'{s:6s}'] + [0x60 | ssid << 1 | last]

ax = call('CQ', 0, 0) + call('N0CALL', 7, 1) + [0x03, 0xF0] + list(b'Hi') + [0xFF, 0xFF, 0x7E]
ax2 = [0x01, 0x7F, 0xFC]
L('ax25', 'ax25', 42000, D(ax + fcs(ax)) + [('end', 0)] + D(ax2 + fcs(ax2)) + [('end', 0)], ax + [(1, 0)] + ax2 + [(1, 0)], step=100, title='AX.25 / HDLC with NRZI')

rts, cts, ddp = [0x42, 0x17, 0x84], [0x17, 0x42, 0x85], [0x42, 0x17, 0x01, 0x00, 0x09, 0x04, 0xFE, 0x04, 0x7E, 0xFF, 0x00, 0x1F]
L('localtalk', 'localtalk', 3600, D(rts + fcs(rts), 'adata') + [('end', 0)] + D(cts + fcs(cts), 'bdata') + [('end', 0)] + D(ddp + fcs(ddp), 'adata') + [('end', 0)],
  rts + [(1, 0x80)] + ddp + [(1, 0)], [0] + cts + [(1, 0), (1, 0)], alias=dict(bdata='adata'), title='LocalTalk (AppleTalk)')

def crc_ccitt(by): c = crc_msb(msb_bits(by), 16, 0x1021, 0xFFFF) ^ 0xFFFF; return [c >> 8, c & 255]
ln = [0x01, 0x31, 0x01, 0x85, 0x02, 0x4C, 0x80, 0x12, 0x00, 0xFF]; ln2 = [0x81, 0x38, 0x01]
L('lonworks', 'lon', 3800, D(ln + crc_ccitt(ln)) + [('end', 0)] + D(ln2 + crc_ccitt(ln2)) + [('end', 0)], ln + [(1, 0)] + ln2 + [(1, 0)], step=20, title='LonWorks TP/FT-10')

sm = [(0x1234, 0), (0x8001, 0), (0xFFFF, 1), (0x00A5, 1), (0x7FFE, 0), (0x5555, 0)]                 # left, right, left ... : sample, channel status
def spdif(t):
    r = [('block', 0)]
    for i, (v, c) in enumerate(t): n = ('left', 'right')[i & 1]; r += [(n, v & 255), (n, v >> 8), ('stat', c << 1 | par(v) ^ c)]
    return r
CLK48 = (61.44, 61.7, 61.2, 61.5, 61.44)                                                             # the audio clock, 1280 x 48 kHz
# quiet: A's half of the program only sends, it has no push instruction. B, the listeners and sigrok check what is on the wire.
L('aes3', 'aes3', 95, spdif(sm), [x for i, (v, c) in enumerate(sm) for x in ((int(i == 0), v & 255), (c, v >> 8))], quiet=[0], down=['d'], mhz=CLK48, params=dict(CLK=61440000), title='AES3 / S/PDIF digital audio, 48 kHz',
  sigrok=('spdif:data={d}', 'spdif=preamble:samples:chan_stat', [x for i, (v, c) in enumerate(sm) for x in ('Preamble ' + 'BWMWMW'[i], f'Audio {v << 8:#x}', f'C: {c}')][3:-2]))   # it finds the speed in the first subframe, and reads a subframe when the next one begins

# a mouse at address 5: start of frame, IN, 3 bytes, ACK; IN, nothing to report (NAK)
def crc5usb(v): c = crc_msb([v >> i & 1 for i in range(11)], 5, 0x05, 0x1F) ^ 0x1F; return v | int(f'{c:05b}'[::-1], 2) << 11
def tok(pid, v): v = crc5usb(v); return [pid, v & 255, v >> 8]
sof, ins = tok(0xA5, 0x3FF), tok(0x69, 5 | 1 << 7); rep = [0xC3, 0x01, 0xFF, 0xFC]; rep += crc16usb(rep[1:])
last = lambda b: b[:-1] + [(1, b[-1])]
def fs_gap(b, w):
    """the device must answer between 2 and 6.5 bit times after the end of a packet, the host within 7.5 (seen at B's pins)"""
    dp, dm = b.edges(w['dp']), b.edges(w['dm']); ev = sorted([(t, 'p', v) for t, v in dp] + [(t, 'm', v) for t, v in dm]); s = {'p': 1, 'm': 0}; low = end = None; g = []
    for t, k, v in ev:
        if end and k == 'p' and v == 0 and s['m'] == 0 or end and k == 'm' and v == 1: g.append((t - end) / 83.33); end = None
        s[k] = v
        if s['p'] == 0 and s['m'] == 0: low = t
        elif low is not None:
            if t - low > 120: end = t
            low = None
    a = [x for x in g if x < 20]
    return None if len(a) >= 3 and min(a) >= 2 and max(a) <= 7.5 else f'time between packets in bits: {g}'
out, six, si2 = tok(0xE1, 5 | 1 << 7), [0xC3, 0x01, 0x7b], [0x4B, 0x03, 0xfa]; six += crc16usb(six[1:]); si2 += crc16usb(si2[1:]); assert six[-1] in (0xFC, 0xFD) and si2[-1] in (0xFC, 0xFD)      # the packets end with six ones: a stuff bit right before the end
L('usb-fs-stuff', 'usb_fs', 220, [r for p, t in ((out, 'adata'), (six, 'adata'), ([0xD2], 'bdata'), (ins, 'adata'), (si2, 'bdata'), ([0xD2], 'adata')) for r in D(p, t) + [('end', 0)]],
  last(out) + [0, 20.0] + last(six) + [0x80, 70.0] + last(ins) + [0x80] + last([0xD2]) + [0], [(1, 0), (0, 0)] + last([0xD2]) + [(0, 0)] + last(si2) + [(1, 0)],
  mute={0: ['adata'], 1: ['bdata']}, alias=dict(bdata='adata'), down=['dm'], title='USB full speed, packets that end with a stuff bit')
L('usb-fs', 'usb_fs', 130, [r for p, t in ((sof, 'adata'), (ins, 'adata'), (rep, 'bdata'), ([0xD2], 'adata'), (ins, 'adata'), ([0x5A], 'bdata')) for r in D(p, t) + [('end', 0)]],
  last(sof) + [0] + last(ins) + [0x80] + last([0xD2]) + [0, 20.0] + last(ins) + [0x80], [(1, 0), (0, 0)] + last(rep) + [(1, 0), (0, 0)] + last([0x5A]),
  mute={0: ['adata'], 1: ['bdata']}, alias=dict(bdata='adata'), down=['dm'], title='USB 1.1 full speed (12 Mbit/s)', check=fs_gap,
  sigrok=('usb_signalling:dp={dp}:dm={dm}:signalling=full-speed,usb_packet:signalling=full-speed', 'usb_packet=packet-sof:packet-in:packet-data0:packet-ack:packet-nak:packet-invalid:crc5-err:crc16-err', ['SOF 1023', 'IN ADDR 5 EP 1', 'DATA0 [ 01 FF FC ]', 'ACK', 'IN ADDR 5 EP 1', 'NAK']))

def fr(fid, cyc, data, start=0):
    """FlexRay data frame (null frame bit = 1); start = sync and startup frame. Header CRC over sync, startup, number, length"""
    ind = [0, 0, 1, start, start]; n = [fid >> i & 1 for i in range(10, -1, -1)] + [len(data) // 2 >> i & 1 for i in range(6, -1, -1)]
    h = crc_msb(ind[3:] + n, 11, 0x385, 0x01A); b = ind + n + [h >> i & 1 for i in range(10, -1, -1)] + [cyc >> i & 1 for i in range(5, -1, -1)]
    head = [int(''.join(map(str, b[i:i + 8])), 2) for i in range(0, 40, 8)]; c = crc_msb(msb_bits(head + data), 24, 0x5D6DCB, 0xFEDCBA)
    return head, data, [c >> 16, c >> 8 & 255, c & 255]
def flex(name, baud, us, title, *fs):
    """fs: number, cycle, data, startup"""
    w, q, x = [], [], []
    for n, cy, data, st in fs:
        h, d, c = fr(n, cy, data, st); w += D(h, 'head') + D(d) + D(c, 'crc') + [('end', 0)]; q += h + d
        x += [f'Startup frame indicator: {st}', f'Frame ID: {n}', f'Payload length: {len(d) // 2}', f'Header CRC: 0x{(h[2] & 1) << 10 | h[3] << 2 | h[4] >> 6:X} (OK)', f'Cycle: {cy}'] + [f'Data byte {i}: 0x{v:02x}' for i, v in enumerate(d)] + [f'Frame CRC: 0x{c[0] << 16 | c[1] << 8 | c[2]:X} (OK)']
    k = 5 + len(fs[0][2]); q = q[:k] + [us / 3] + q[k:]
    L(name, 'flexray', us, w, q, params=dict(BAUD=baud), title=title, sigrok=(f'flexray:channel={{d}}:channel_type=A:bitrate={baud}', 'flexray=id:length:header-crc:cycle:data-byte:frame-crc:startup-frame:warnings', x))
flex('flexray', 10000000, 240, 'FlexRay, 10 Mbit/s', (0x2A5, 33, [0x00, 0xFF], 0), (1, 7, [], 1))
flex('flexray-2M5', 2500000, 420, 'FlexRay, 2.5 Mbit/s, longer frames', (0x55A, 63, [0x80, 0x01, 0x7F, 0xFE, 0xAA, 0x55], 0), (0x7FF, 0, [0xFF] * 4, 0))

def ds_check(chars, b, w):
    """read the two wires as the standard does: every edge on d or s is one bit, its value is d. Count the NULLs away, check parity and speed"""
    ev = sorted([(t, 'd', v) for t, v in b.edges(w['d'])] + [(t, 's', v) for t, v in b.edges(w['s'])]); s = dict(d=0, s=0); bits = []; T = []
    for t, k, v in ev:
        if s[k] == v: continue
        if T and t - T[-1] < 64: return f'edges only {t - T[-1]} ns apart'
        s[k] = v; bits.append(s['d']); T.append(t)
    gaps = [y - x for x, y in zip(T, T[1:])]
    # the rate must be 10 +-1 Mbit/s. A single edge may be 1 clock (17 ns) off in the program and 1 more behind a chip in the middle
    if max(gaps) > 136 or not 90 < (T[-1] - T[0]) / len(gaps) < 110: return f'bit length: longest {max(gaps)} ns'
    if bits[:8] != [0, 1, 1, 1, 0, 1, 0, 0]: return f'no NULL at the start: {bits[:8]}'
    i = 0; prev = []; out = []; esc = nulls = 0
    while i + 10 <= len(bits):
        p, c = bits[i], bits[i + 1]; body = bits[i + 2:i + (4 if c else 10)]
        if (sum(prev) + p + c) % 2 == 0: return f'parity wrong at bit {i}'
        v = sum(x << k for k, x in enumerate(body)); i += 2 + len(body); prev = body
        if esc and c: nulls += 1; esc = 0
        elif c and body == [1, 1]: esc = 1
        else: out.append(('t' if esc else 'c' if c else 'd', v)); esc = 0
    return None if out == chars and nulls > 5 else f'on the wire: {out}, {nulls} NULLs'
L('spacewire', 'spacewire', 65, [('ctl', 4)] + D([0x00, 0xFF, 0xA5]) + [('ctl', 6), ('time', 0x2A), ('data', 0x01), ('data', 0x80), ('ctl', 5), ('ctl', 4)],
  [(1, 0x80), 0x00, 0xFF, 0xA5, (1, 0x81), (1, 0x83), 0x2A, 0x01, 0x80, (1, 0x82), 5.0, (1, 0x80)], quiet=[0], down=['d', 's'], title='SpaceWire, 10 Mbit/s',       # A only sends: this chip side has no time for a report
  check=partial(ds_check, [('c', 0), ('d', 0), ('d', 0xFF), ('d', 0xA5), ('c', 1), ('t', 0x2A), ('d', 1), ('d', 0x80), ('c', 2), ('c', 0)]))

def asi_check(tele, lo, hi, b, w):
    """read the pulses as a slave chip does: an edge = a pulse, on a grid of 3 us from the first one, which is negative. tele: the bits of every telegram"""
    ev = [(t / 1000, v) for t, v in b.edges(w['d'])]; ev = [e for i, e in enumerate(ev) if i or e[1] == 0]; i = 0; out = []; end = None
    while i < len(ev):
        t0 = ev[i][0]; p = {}; first = ev[i][1]
        if end is not None and out[-1:] and len(out) in lo and not lo[len(out)] <= t0 - end - 6 <= hi[len(out)]: return f'pause {len(out)} is {t0 - end - 6:.1f} us'
        while i < len(ev) and ev[i][0] - t0 < 81:
            if i and ev[i][0] - ev[i - 1][0] > 8 and ev[i][0] != t0: break
            k = (ev[i][0] - t0) / 3
            if abs(k - round(k)) > 0.15: return f'pulse at {ev[i][0] - t0:.2f} us'
            p[round(k)] = ev[i][1]; end = ev[i][0]; i += 1
        if first or any(k not in p for k in range(0, max(p) + 1, 2)): return f'pulse missing: {p}'
        out.append([p[k] for k in range(0, max(p) + 1, 2)])
    return None if out == tele else f'telegrams {out}'
def asc(cb, a, i): v = cb << 10 | a << 5 | i; return [0] + [v >> k & 1 for k in range(10, -1, -1)] + [par(v), 1]
def asa(i): return [0] + [i >> k & 1 for k in range(3, -1, -1)] + [par(i), 1]
ac = [(0, 5, 0b01101, 0b1001), (0, 9, 0b00000, None), (1, 5, 0b11110, 0b0011), (0, 5, 0b10111, None)]            # data exchange, another slave, read status, write parameter without an answer
L('as-interface', 'asi', 800, [r for cb, a, i, s in ac for r in [('call', cb << 6 | a << 1 | i >> 4), ('info', i & 15), ('none', 0) if s is None else ('answer', s)]],
  [x for cb, a, i, s in ac for x in (cb << 7 | a << 2 | i >> 4 << 1, (i & 15) << 4)], [0x90, 0x30], rules={1: [('allow', 'call', 5 << 1, 0x3E)]}, title='AS-Interface', rise=dict(d=200),
  check=partial(asi_check, [t for cb, a, i, s in ac for t in [asc(cb, a, i)] + ([] if s is None else [asa(s)])], {1: 15, 4: 15, 2: 9, 5: 9}, {1: 18, 4: 18, 2: 13, 5: 13}))

SPCLOW = {10.5: (9, 12), 21: (19, 23), 38: (35.5, 40.5), 64.5: (61.5, 67.5)}       # table 27 of the datasheet
def spc_check(exp, b, w):
    """times between falling edges in UT of 3 us, and how long the wire is low. exp: per frame low time of the call, then the list of values or None"""
    ev = [(t / 3000, v) for t, v in b.edges(w['d'])]; ev = ev[next(i for i, e in enumerate(ev) if e[1] == 0):]; fall = [t for t, v in ev if v == 0]; rise = [t for t, v in ev if v == 1]; i = 0
    near = lambda x, y, tol=0.45: abs(x - y) < tol             # the 1 us rise time is 0.33 UT
    for n, (low, vals) in enumerate(exp):
        if not SPCLOW[low][0] < rise[i] - fall[i] < SPCLOW[low][1]: return f'call {n}: low for {rise[i] - fall[i]:.2f} UT'
        if vals is not None:
            d = [y - x for x, y in zip(fall[i:], fall[i + 1:i + len(vals) + 3])]
            if not near(d[0], 90, 1) or not near(d[1], 56) or any(not near(x, 12 + v) for x, v in zip(d[2:], vals)): return f'answer {n}: {d}'
            if any(r - x < 4.9 for x, r in zip(fall[i + 1:], rise[i + 1:i + len(vals) + 3])): return 'low pulse too short'
            i += len(vals) + 2
        i += 1
        if n + 1 < len(exp) and fall[i] - fall[i - 1] < 30: return 'no rest before the next call'
    return None if i == len(fall) else f'{len(fall)} pulses, expected {i}'
def spc(st, da): n = [st] + da; c = crc_msb([v >> i & 1 for v in n for i in (3, 2, 1, 0)], 4, 0xD, 5); return n + [c]    # the host computer's business: the chip only carries the nibbles
s1, s2 = spc(0b1001, [0x3, 0xF, 0xD]), spc(0b1000, [0x0, 0x8, 0x1])
L('sent-spc', 'spc', 4300, [('trigger', 2), ('sync', 28)] + D(s1, 'nibble') + [('trigger', 1), ('none', 0), ('trigger', 2), ('sync', 28)] + D(s2, 'nibble') + [('trigger', 0), ('none', 0), ('trigger', 3), ('none', 0)],
  [76, 42, 76, 21, 129], [x for s in (s1, s2) for x in [45] + [v + 1 for v in s] + [(1, 0)]], rules={1: [('allow', 'trigger', 2, 0xFF)]}, step=20,
  mute={0: ['trigger'], 1: ['sync', 'nibble']}, norm=dict(sync=(8, 0)), rise=dict(d=1000), title='SENT SPC car sensors',      # sync: 56 UT, read in quarters. The clocks of the test chips differ by up to 1 %, so it is compared in steps of 2 UT
  check=partial(spc_check, [(38, s1), (21, None), (38, s2), (10.5, None), (64.5, None)]))

def mm(trits): return [int(b) for t in trits for b in {'L': '00', 'H': '11', 'O': '10'}[t]]
def mm_check(packets, b, w):
    """measure every pulse and pause in us, read the bits from the pulse lengths"""
    ev = [(t / 1000, v) for t, v in b.edges(w['d'])]; ev = ev[next(i for i, e in enumerate(ev) if e[1]):]; bits = [[]]; r0 = None
    for (r, _), (d, _) in zip(ev[::2], ev[1::2]):
        hi = d - r; v = int(hi > 104)
        if abs(hi - (182 if v else 26)) > 3: return f'pulse of {hi:.1f} us'
        if r0 is not None and abs(r - r0 - 208) > 3:
            p = r - r0 - 208
            if len(bits) % 2 and abs(p - 1250) > 20 or len(bits) % 2 == 0 and p < 1690: return f'pause {len(bits)}: {p:.0f} us'
            bits.append([])
        bits[-1].append(v); r0 = r
    return None if bits == [p for p in packets for _ in (0, 1)] else f'on the wire: {bits}'
m1, m2 = mm('LOOO' 'H' 'HLHL'), mm('HOLH' 'L' 'LLLL')                                             # loco 78, light on, speed 5; another one, stop
mq = lambda m: [int(''.join(map(str, m[i:i + 8])).ljust(8, '0'), 2) for i in (0, 8, 16)]
L('motorola', 'motorola', 24500, [r for m in (m1, m2) for r in (('address', mq(m)[0]), ('data', mq(m)[1]), ('last', mq(m)[2] >> 6), ('end', 0))], mq(m1) + mq(m2), down=['d'], step=100, title='Maerklin-Motorola model trains',
  check=partial(mm_check, [m1, m2]))

def canfd(cid, dlc, data):
    """-> (stuff count nibble, the bits on the wire up to the CRC delimiter as (value, fast) pairs)"""
    assert len(data) == [0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16][dlc]
    b = [0] + [cid >> k & 1 for k in range(10, -1, -1)] + [0, 0, 1, 0, 1, 0] + [dlc >> k & 1 for k in (3, 2, 1, 0)] + msb_bits(data); w = []; n = 0
    for i, v in enumerate(b):
        w.append(v)
        if i < len(b) - 1 and len(w) >= 5 and len(set(w[-5:])) == 1: w.append(1 - v); n += 1       # a stuff bit takes part in the next run of 5
    g = n % 8 ^ n % 8 >> 1; sc = [g >> 2, g >> 1 & 1, g & 1, par(g)]
    c = crc_msb(w + sc, 17, 0x1685B, 0x10000); t = sc + [c >> k & 1 for k in range(16, -1, -1)]
    for i in range(0, 21, 4): w += [1 - w[-1]] + t[i:i + 4]
    return int(''.join(map(str, sc)), 2), w
def canfd_check(frames, nom, fast, sf, b, w):
    """every edge must lie where the independently built bit stream has it (rising edges are up to 50 ns late on each half of the board); the frame is
    acknowledged (these two edges come from B, which follows the wire with a delay: up to a quarter of a bit). Times in ns, sf = sample point of a fast bit"""
    ev = b.edges(w['c']); ev = ev[next(i for i, e in enumerate(ev) if e[1] == 0):]; i = 0
    for k, bits in enumerate(frames):
        t0 = ev[i][0]; t = brs = 0; run = 0; exp = []; last = 1; j = 0; seen = 0; bits = bits + ['d', 0, 1]
        # position of the bit rate switch bit: the 17th bit without stuff bits
        for n, v in enumerate(bits):
            d = v == 'd'; v = 1 if d else v
            if v != last: exp.append((t, v))
            stuff = n >= 5 and len(set(bits[n - 5:n])) == 1 and not brs; last = v
            if not stuff: seen += 1
            if not brs and seen == 17: t += .7 * nom + (1 - sf) * fast; brs = 1
            elif d: t += sf * fast + .3 * nom; brs = 2
            else: t += fast if brs == 1 else nom
        if len(ev) - i < len(exp): return f'frame {k}: {len(ev) - i} edges, expected {len(exp)}'
        n = max(n for n, e in enumerate(exp[:-2]) if e[1] == 0); r = (ev[i + n][0] - t0) / exp[n][0]                                           # the sender's clock: 0.5 % off at most
        if abs(r - 1) > 0.0055: return f'frame {k}: {r:.4f} of its length'
        for t, v in exp:
            t *= r
            if ev[i][1] != v or not -45 < ev[i][0] - t0 - t < (45 + 100 * v if t < exp[-2][0] * r else 500): return f'frame {k}: edge {i} at {ev[i][0] - t0:.0f}, expected {t:.0f} -> {v}'
            i += 1
    return None if i == len(ev) else f'{len(ev) - i} edges too many'
def cfd(name, fast, title, cf, ack=1):
    cw = [canfd(*x) for x in cf]; e = []
    for i, d, da in cf: e += [f'Identifier: {i} ({i:#x})', 'Flexible data format: 1', 'Reserved: 0', 'Bit rate switch: 1', 'Error state indicator: 0', f'Data length code: {d}'] + [f'Data byte {k}: 0x{v:02x}' for k, v in enumerate(da)] + ['ACK slot: ACK'] * ack
    L(name, 'can_fd', 350 * len(cf), [r for (i, d, da), (sc, w) in zip(cf, cw) for r in [('id', i >> 3), ('flags', (i & 7) << 5 | 5), ('len', d)] + D(da) + [('count', sc), ('ok', 0)]],
      [x for (i, d, da), (sc, w) in zip(cf, cw) for x in [i >> 3, (i & 7) << 5 | 5, d << 3] + da + [sc << 4, 250.0]], params=dict(DATA=fast), rise=dict(c=50), title=title,
      sigrok=(f'can:can_rx={{c}}:nominal_bitrate=500000:fast_bitrate={fast}', 'can=id:reserved-bit:dlc:data' + ':ack-slot:warnings' * ack, e), check=partial(canfd_check, [w for _, w in cw], 2000, 1e9 / fast, 0.6))
cfd('can-fd', 2000000, 'CAN FD, 500 kbit/s and 2 Mbit/s', [(0x5A5, 3, [0x00, 0xFF, 0x3C]), (0x7E1, 0, []), (0x123, 9, [0x00, 0x00, 0x01, 0x02, 0x7F, 0xFF, 0xFF, 0x80, 0xAA, 0x55, 0x12, 0xE0])])
cfd('can-fd-1M', 1000000, 'CAN FD, 500 kbit/s and 1 Mbit/s, 16 bytes', [(0x010, 10, [0x00, 0x00, 0x01, 0x02, 0x7F, 0xFF, 0xFF, 0x80, 0xAA, 0x55, 0x12, 0x34, 0x56, 0x78, 0x9A, 0xE0]), (0x400, 8, [0xF8, 0x3E, 0x0F, 0x83, 0xE0, 0xF8, 0x3E, 0x00])], 0)      # sigrok takes a frame of 16 bytes for one with CRC-21 and looks for the delimiter and the acknowledge in the wrong place
