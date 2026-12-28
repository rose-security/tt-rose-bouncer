"""Readers for the debug and keyboard group. Every reader sees only the edges on the wires and follows the published format only.
Sources (o = the owner's document, s = secondary):
 bdm        o  HCS08 Family Reference Manual HCS08RMv1/D, Rev. 1 and Rev. 2 (05/2007), chapter 7.3
 cjtag      s  SEGGER kb "J-Link cJTAG specifics"; OpenOCD ftdi.c; OpenOSC pull 675; kuopinghsu/cjtag PROTOCOL.md (IEEE 1149.7 itself is not free)
 tilink     s  TI Link Protocol Guide (merthsoft.com/linkguide: hardware, ti86, ti83+); ti86prot.txt (ticalc.org)
 sle4442    o  Siemens SLE 4432 / SLE 4442 data sheet 07.95
 updi       o  Microchip ATtiny417/814/816/817 data sheet DS40002288A, chapter 33; s pymcuprog constants.py (SIB of 32 bytes)
 tpi        o  Atmel ATtiny4/5/9/10 data sheet 8127H, chapter 15 and table 17-9; AVR918; s avrdude tpi.h (opcode 0x64)
 debugwire  s  RikusW, "The debugWire protocol" (copy at canonical.org/~kragen/debugwire); dwire-debug DwPort.c
 amiga-kbd  o  Amiga Hardware Reference Manual, appendix H
 mac-kbd    o  Apple 062-0161-B, Engineering Specification for Macintosh Keyboard (Oct/Nov 1983), 5.1-5.8 and timing sheet 13"""


class Bad(Exception): pass
def _need(c, m):
    if not c: raise Bad(m)
def _near(x, nom, tol, what): _need(abs(x - nom) <= tol, f'{what}: {x:.2f} us instead of {nom}')
def _by(bits, lsb=0): _need(len(bits) == 8, f'{len(bits)} bits in a byte'); return int(''.join(map(str, bits[::-1] if lsb else bits)), 2)
def _bytes(bits, lsb=0): _need(len(bits) % 8 == 0, f'{len(bits)} bits are no whole bytes'); return [_by(bits[i:i + 8], lsb) for i in range(0, len(bits), 8)]
def _e(b, w, n): return [(t / 1000, v) for t, v in b.edges(w[n])]                                    # (microseconds, new level); the first entry is the level at the start
def _p(b, w, n, lev): e = _e(b, w, n); return [(e[i][0], e[i + 1][0] - e[i][0]) for i in range(1, len(e) - 1) if e[i][1] == lev]   # (start, length) of all pulses with this level
def _at(e, t):
    v = e[0][1]
    for x, y in e:
        if x > t: break
        v = y
    return v


# ---- HCS08 BDM: one wire, every bit starts with a falling edge from the host, 16 BDC clocks per bit, most significant bit first
# command: (name, bytes from the host, delay 'd', bytes from the chip, ACK pulse when the handshake is on), table 7-1 and 7.3.6
BDM = {0xD5: ('ACK_ENABLE', 0, 1, 0, 1), 0xD6: ('ACK_DISABLE', 0, 1, 0, 0), 0x90: ('BACKGROUND', 0, 1, 0, 1), 0xE4: ('READ_STATUS', 0, 0, 1, 0),
       0xC4: ('WRITE_CONTROL', 1, 0, 0, 0), 0xE0: ('READ_BYTE', 2, 1, 1, 1), 0xE1: ('READ_BYTE_WS', 2, 1, 2, 0), 0xE8: ('READ_LAST', 0, 0, 2, 0),
       0xC0: ('WRITE_BYTE', 3, 1, 0, 1), 0xC1: ('WRITE_BYTE_WS', 3, 1, 1, 0), 0xE2: ('READ_BKPT', 0, 0, 2, 0), 0xC2: ('WRITE_BKPT', 2, 0, 0, 0),
       0x08: ('GO', 0, 1, 0, 1), 0x10: ('TRACE1', 0, 1, 0, 1), 0x18: ('TAGGO', 0, 1, 0, 0), 0x68: ('READ_A', 0, 1, 1, 1), 0x69: ('READ_CCR', 0, 1, 1, 1),
       0x6B: ('READ_PC', 0, 1, 2, 1), 0x6C: ('READ_HX', 0, 1, 2, 1), 0x6F: ('READ_SP', 0, 1, 2, 1), 0x70: ('READ_NEXT', 0, 1, 1, 1),
       0x71: ('READ_NEXT_WS', 0, 1, 2, 0), 0x48: ('WRITE_A', 1, 1, 0, 1), 0x49: ('WRITE_CCR', 1, 1, 0, 1), 0x4B: ('WRITE_PC', 2, 1, 0, 1),
       0x4C: ('WRITE_HX', 2, 1, 0, 1), 0x4F: ('WRITE_SP', 2, 1, 0, 1), 0x50: ('WRITE_NEXT', 1, 1, 0, 1), 0x51: ('WRITE_NEXT_WS', 1, 1, 1, 0)}
def rd_bdm(b, w, ws_ack=False):                                                                      # ws_ack=True is NOT the published format, only to look behind the first fault
    lo = _p(b, w, 'bkgd', 0); C = lo[1][1] / 128                                                     # the answer to SYNC is 128 clocks long: that is how the host learns the clock
    _need(lo[0][1] >= 128 * C, f'SYNC from the host is only {lo[0][1] / C:.1f} clocks')
    gap = (lo[1][0] - lo[0][0] - lo[0][1]) / C; _need(15.2 <= gap <= 17.8, f'SYNC answer after {gap:.1f} clocks instead of 16 (+0..1)')
    i, out, hand, end = 2, ['SYNC'], False, lo[1][0] + lo[1][1]
    def byte(chip):                                                                                  # one byte, or None if the host let more than 512 clocks pass
        nonlocal i, end; bits = []
        for k in range(8):
            _need(i < len(lo), 'recording ends inside a byte'); t, n = lo[i]; n /= C
            if (t - lo[i - 1][0]) / C > 512 and (k or out[-1] == 'open'): return None
            _need(not 14.8 <= n, f'{t:.1f} us: a low pulse of {n:.1f} clocks where a bit is due (an ACK pulse?)')
            _need(i == 2 or (t - lo[i - 1][0]) / C >= 16 * .95, f'{t:.1f} us: bit time shorter than 16 clocks')
            v = int(n < 10)
            if v: _need(2 <= n <= 7, f'{t:.1f} us: a one is {n:.1f} clocks low')
            else: _need(13 * .95 <= n <= 14 * 1.05 if chip else 11 <= n < 16, f'{t:.1f} us: a zero is {n:.1f} clocks low')   # the chip drives 13 clocks from a start seen 0..1 clock late; it samples after 10 (+1)
            bits.append(v); i += 1; end = t + 16 * C                                                 # the command ends with the 16th clock of the last bit
        return _by(bits)
    while i < len(lo):
        c = byte(0); _need(c in BDM, f'unknown command {c}'); name, nh, d, nc, ack = BDM[c]; host = []; out.append('open')
        for _ in range(nh): host.append(byte(0))
        out.pop()
        if None in host: out.append([name, 'timeout']); continue                                     # over 512 clocks without an edge: the command is dropped (7.3.2)
        if c == 0xD5: hand = True
        if c == 0xD6: hand = False
        if d and i < len(lo):
            t, n = lo[i]; g = (t - end) / C; n /= C; pulse = 14.8 <= n <= 17.2; _need(g >= 16 * .95, f'{t:.1f} us: only {g:.1f} clocks of delay after {name}')
            if hand and ack or (pulse and ws_ack and name.endswith('_WS')):
                _need(pulse, f'{t:.1f} us: ACK pulse of {n:.1f} clocks after {name}'); _need(g >= 32 * .99, f'{t:.1f} us: ACK only {g:.1f} clocks after {name}'); i += 1
            else: _need(not pulse, f'{t:.1f} us: ACK pulse of {n:.1f} clocks after {name}, but the manual (7.3.6) says this command never gets one')
        chip = [byte(1) for _ in range(nc)]; _need(None not in chip, 'timeout while reading'); out.append([name, host, chip])
    return out
WANT_BDM = ['SYNC', ['READ_STATUS', [], [200]], ['WRITE_CONTROL', [178], []], ['BACKGROUND', [], []], ['ACK_ENABLE', [], []], ['WRITE_BYTE', [24, 6, 58], []],
    ['READ_BYTE', [24, 2], [44]], ['READ_BYTE_WS', [0, 177], [138, 1]], ['WRITE_BYTE_WS', [254, 112, 13], [137]], ['WRITE_A', [93], []], ['WRITE_HX', [18, 52], []],
    ['WRITE_PC', [240, 30], []], ['WRITE_NEXT_WS', [127], [216]], ['READ_NEXT_WS', [], [140, 71]], ['TRACE1', [], []], ['TAGGO', [], []], ['READ_PC', [], [193, 78]], ['READ_HX', [], [0, 128]], ['WRITE_BKPT', [240, 166], []],
    ['READ_BKPT', [], [240, 166]], ['READ_LAST', [], [136, 53]], ['WRITE_CONTROL', 'timeout'],
    ['ACK_DISABLE', [], []], ['READ_A', [], [151]], ['READ_NEXT', [], [11]], ['GO', [], []]]          # this last line is not in the lists a and b, only in what the chips reported


# ---- cJTAG: TMSC is read at the rising edge of TCKC; TMSC edges while TCKC is high are an escape; OScan1 = nTDI, TMS, TDO
def rd_cjtag(b, w):
    c, m = _e(b, w, 'tckc'), _e(b, w, 'tmsc'); out, state, bits = [], 'offline', []
    rises = [(c[i][0], c[i + 1][0] if i + 1 < len(c) else 1e18) for i in range(1, len(c)) if c[i][1] == 1]
    if c[0][1] == 1: rises.insert(0, (c[0][0], c[1][0]))
    def flush():
        if state == 'online' and bits:
            _need(len(bits) % 3 == 0, f'{len(bits)} clocks are no whole OScan1 packets')
            out.append({'tdi': [1 - x for x in bits[0::3]], 'tms': bits[1::3], 'tdo': bits[2::3]})
        if state == 'select': out.append(['activation cut off after', bits[:]])
    for r, f in rises:
        n = sum(r <= t <= f for t, _ in m[1:])
        if r != c[0][0]: bits.append(_at(m, r - 1e-6))
        if state == 'select' and len(bits) == 12:
            oac, ec, cp = [sum(x << k for k, x in enumerate(bits[j:j + 4])) for j in (0, 4, 8)]
            if (oac, ec) != (0, 0):                                                                  # 0, 0 is the long form: 24 register bits and the check packet would follow
                _need((oac, ec) == (12, 8), f'activation code {oac:X} {ec:X} is not OScan1'); _need(cp in (0, oac ^ ec), f'check packet {cp:X}')   # SEGGER, OpenOCD: 0; kuopinghsu: OAC xor EC
                out.append(['OScan1', cp]); state, bits = 'online', []
        if n:
            _need(n >= 4, f'{r:.1f} us: {n} TMSC edges while TCKC is high')
            flush(); kind = 'reset' if n >= 8 else 'select' if n >= 6 else 'deselect'; out.append(kind); state, bits = 'select' if kind == 'select' else 'offline', []
    flush(); return out
def _jt(i, o): x = [int(v) for y in i for v in f'{y:08b}']; return {'tdi': x[0::2], 'tms': x[1::2], 'tdo': [int(v) for v in f'{o:08b}']}   # the host packs TDI, TMS, TDI, TMS ... from the top bit down: its own choice, not published, found by comparing
WANT_CJTAG = ['reset', 'select', ['OScan1', 4], _jt((95, 145), 177), _jt((12, 232), 44), 'deselect', 'select', ['OScan1', 0], _jt((68, 27), 1)]
def rd_cjtag8(b, w):                                                                                 # the same, long scans cut into pieces of 8 TCK
    out = []
    for x in rd_cjtag(b, w): out += [{k: v[j:j + 8] for k, v in x.items()} for j in range(0, len(x['tms']), 8)] if isinstance(x, dict) else [x]
    return out


# ---- TI link: a zero pulls red first, a one pulls white first, the other side answers on the other wire, both let go in the same order
TI_DATA, TI_PLAIN = {0x06, 0x15, 0x36, 0xA2, 0xC9}, {0x09, 0x56, 0x5A, 0x68, 0x6D, 0x92}              # commands with data and checksum, commands without; 0x68 is in the TI-83+ guide only
def rd_tilink(b, w):
    ev = sorted([(t, 0, v) for t, v in _e(b, w, 'red')[1:]] + [(t, 1, v) for t, v in _e(b, w, 'white')[1:]]); bits, out = [], []
    _need(len(ev) % 4 == 0, 'unfinished bit')
    for i in range(0, len(ev), 4):
        q = ev[i:i + 4]; x = q[0][1]
        _need([(n, v) for _, n, v in q] == [(x, 0), (1 - x, 0), (x, 1), (1 - x, 1)], f'{q[0][0]:.1f} us: wrong order of the four steps of a bit'); _need(q[3][0] - q[0][0] < 2e6, 'a bit longer than 2 s'); bits.append(x)
    by = _bytes(bits, lsb=1)
    while by:
        _need(len(by) >= 4 and by[0] in (0x06, 0x86), 'no TI-86 packet'); m, c, n = by[0], by[1], by[2] + 256 * by[3]; by = by[4:]; data = []
        _need(c in TI_DATA | TI_PLAIN, f'unknown command {c:02X}')
        if c in TI_DATA: data, s, by = by[:n], by[n:n + 2], by[n + 2:]; _need(len(s) == 2 and s[0] + 256 * s[1] == sum(data) % 65536, 'checksum')
        out.append((m, c, data))
    return out


# ---- SLE 4442: reset with answer, then start, 3 bytes (least significant bit first), stop, then data out or processing
def rd_sle4442(b, w, compare=3):                                                                     # compare=2 is NOT the published format, only to look behind the first fault
    r, c, io = _e(b, w, 'rst'), _e(b, w, 'clk'), _e(b, w, 'io'); hi = [(c[i][0], c[i + 1][0]) for i in range(1, len(c) - 1) if c[i][1] == 1]; T = .001
    for (a, f), (a2, _) in zip(hi, hi[1:]): _need(f - a >= 9 - T and a2 - f >= 9 - T and 20 - T <= a2 - a <= 143, f'{a:.1f} us: clock outside 7..50 kHz or 9 us')
    _need([v for _, v in r] == [0, 1, 0] and 20 <= r[2][0] - r[1][0], 'reset pulse'); _need(hi[0][0] - r[1][0] >= 4 and r[2][0] - hi[0][1] >= 4 and hi[1][0] - r[2][0] >= 4, 'clock pulse inside the reset pulse')
    falls = [f for _, f in hi]
    def settle(f, chip):                                                                             # after a falling clock edge: the chip is ready within 2.5 us; the reader device holds for 1 us
        d = [t - f for t, _ in io if f < t < f + 9]; _need(all(x <= 2.5 for x in d) if chip else all(x >= 1 for x in d), f'{f:.1f} us: I/O changes {d} us after the clock')
    def take(k, n, chip=1):                                                                          # n bits read at the clocks k, k+1, ...
        for f in falls[max(k - 1, 1):k + n - 1]: settle(f, chip)                                     # (the clock inside the reset pulse does not count)
        return [_at(io, hi[j][0]) for j in range(k, k + n)]
    settle(r[2][0], 1); out = [('ATR', _bytes(take(1, 32), lsb=1))]; _need(_at(io, falls[32] + 2.5) == 1, 'I/O not free after the ATR'); k = 33
    while k < len(hi):
        a, f = hi[k]; s = [t for t, v in io[1:] if a < t < f and v == 0]; _need(len(s) == 1 and s[0] - a >= 4 and f - s[0] >= 4, f'{a:.1f} us: no start condition')
        cmd = _bytes(take(k + 1, 24, 0), lsb=1); k += 25; a, f = hi[k]; _need(_at(io, a) == 0, 'I/O not low before the stop')
        s = [t for t, v in io[1:] if a < t < f and v == 1]; _need(len(s) == 1 and s[0] - a >= 4, f'{a:.1f} us: no stop condition'); n = {0x30: (256 - cmd[1]) * 8, 0x31: 32, 0x34: 32}.get(cmd[0])
        if n: out.append((*cmd, _bytes(take(k + 1, n), lsb=1))); k += n; settle(falls[k], 1)         # m = n + 1 clocks, counted from the clock of the stop condition
        else:
            _need(cmd[0] in (0x38, 0x39, 0x3C, 0x33), f'unknown command {cmd[0]:02X}'); settle(falls[k], 1); _need(_at(io, falls[k] + 2.5) == 0, 'I/O not low while processing'); m = 1
            while _at(io, falls[k] + 2.5) == 0: k += 1; m += 1
            settle(falls[k], 1); _need(cmd[0] != 0x33 or m == compare, f'{falls[k]:.1f} us: the compare is ready at the end of clock {m - 1}, in figure 10 at the end of clock 2'); _need(cmd[0] == 0x33 or m in (124, 255), f'{falls[k]:.1f} us: ready after {m} clocks, not 124 or 255'); out.append((*cmd, f'{m} clocks'))
            while k + 1 < len(hi) and not [t for t, v in io[1:] if hi[k + 1][0] < t < hi[k + 1][1]]: k += 1   # figures 7, 8, 10 allow further clocks here
        _need(_at(io, falls[k] + 2.5) == 1, 'I/O not free at the end'); k += 1
    return out


# ---- UPDI: start, 8 bits (least significant first), even parity, 2 stop bits; a SYNCH (0x55) before every instruction sets the speed
def rd_updi(b, w, guard=True, faulty=False, exact=False, brk_bits=12, reserved=False):
    # faulty: hand out a wrong parity instead of raising; exact: the pause may not be longer than the setting either (+1.5 % and 1 bit, my own limit, the data sheet only gives the minimum)
    # guard=False, reserved=True or other brk_bits are NOT the published format, only to look behind the first fault
    e = _e(b, w, 'd'); fall = [t for t, v in e[1:] if v == 0]; t = fin = 0; T = gt = None; out, rep = [], 1
    def nxt(): return next((x for x in fall if x >= t - .1), None)
    def byte(chip=0, first=0):
        nonlocal t, fin; s = nxt(); _need(s is not None, 'recording ends inside an instruction'); idle = (s - fin) / T
        if first and guard: _need(idle >= (gt or 2) * .985 or reserved and gt is None, f'{s:.1f} us: the chip answers after {idle:.1f} idle bits, the guard time is {gt or 2}'); _need(not (exact and gt) or idle <= gt * 1.015 + 1, f'{s:.1f} us: the chip answers after {idle:.1f} idle bits, the guard time is {gt}')
        v = [_at(e, s + (k + .5) * T) for k in range(12)]; fin = s + 12 * T; t = s + 12 * T * .985
        for x, y in e[1:]:                                                                           # speed within 1.5 % of the SYNCH (table 33-2), judged at the falling edges; a slow rise may cost a quarter of a bit
            k = (x - s) / T
            if .5 < k < 10.5: _need(abs(k - round(k)) <= (.015 * k + .02 if y == 0 else .25), f'{x:.1f} us: edge {k - round(k):.2f} bit off')
        _need(v[0] == 0 and v[10:] == [1, 1], f'{s:.1f} us: start or stop bits'); d = _by(v[1:9], lsb=1)
        if sum(v[1:10]) % 2: _need(faulty, f'{s:.1f} us: parity of {d}'); return ('wrong parity', d)
        return d
    while nxt() is not None:
        s = nxt(); i = fall.index(s); brk = []
        def low(j): return next(x for x, v in e if x > fall[j] and v == 1) - fall[j]
        while i + len(brk) + 1 < len(fall) and low(i + len(brk)) > 5 * min(low(j) for j in range(i + len(brk) + 1, min(i + len(brk) + 4, len(fall)))): brk.append(low(i + len(brk)))   # very long low levels: one BREAK, or two in a row (33.3.1.2: "must send two consecutive BREAK characters"), then the SYNCH
        i += len(brk); s = fall[i]; f = fall[i:i + 5]; _need(len(f) == 5, 'no SYNCH'); T = (f[4] - f[0]) / 8; _need(all(abs(y - x - 2 * T) < .05 * 2 * T for x, y in zip(f, f[1:])), f'{s:.1f} us: no SYNCH')
        for n in brk: _need(n >= brk_bits * T, f'before {s:.1f} us: BREAK of {n / T:.2f} bits, at least 12'); out.append('BREAK'); gt, rep = 128, 1   # BREAK sets everything to the default: guard time 128 bits
        t = s; _need(byte() == 0x55, f'{s:.1f} us: SYNCH'); op = byte()
        if isinstance(op, tuple): out.append(op); return out                                         # the chip is now in the error state until a BREAK
        k, A, B = op >> 5, (op >> 2 & 3) + 1, (op & 3) + 1; host, chip, r = [], [], rep; rep = 1
        def ack(): _need(byte(1, 1) == 0x40, 'no ACK 0x40')
        if k == 4: chip = [byte(1, 1)]                                                               # LDCS
        elif k == 6:                                                                                 # STCS, no answer
            host = [byte()]
            if op & 15 == 2: _need(reserved or host[0] & 7 < 7, f'before {t:.1f} us: guard time setting 7 is reserved (33.5.3)'); gt = 128 >> (host[0] & 7) if host[0] & 7 < 7 else None
        elif k == 5: _need(op == 0xA0, 'REPEAT size'); host = [byte()]; rep = host[0] + 1
        elif k == 7:                                                                                 # KEY, or the information block with 8, 16 or (pymcuprog) 32 bytes
            n = 8 << (op & 3); _need(op & 3 < 3 and not op & 0x18, 'KEY size')
            if op & 4: chip = [byte(1, j == 0) for j in range(n)]
            else: _need(n == 8, 'KEY size'); host = [byte() for _ in range(8)]
        else:
            _need(B <= 2 or k == 3 and op >> 2 & 3 == 2, 'data size'); _need(not op & 0x10, 'reserved bit')
            for j in range(r):
                if k in (0, 2): _need(A <= 3, 'address size'); host += [byte() for _ in range(A)]
                if k == 0: chip += [byte(1, x == 0) for x in range(B)]
                if k == 1: chip += [byte(1, j == x == 0) for x in range(B)]                          # repeated LD: the data comes without gaps
                if k == 2: ack()
                if k in (2, 3): host += [byte() for _ in range(B)]; ack()
        out.append((op, host, chip))
    return out
SIB = b'tinyAVR P:0D:1-3/25"\x1a\r\t{\x0bak\x1fajvh'
def _u(op, host=(), chip=()): return (op, list(host), list(chip))
WANT_UPDI = ['BREAK', 'BREAK', _u(0x80, (), [48]), _u(0xC3, [8]), _u(0xC2, [3]), _u(0xE0, 0x4E564D50726F6720.to_bytes(8, 'little')), _u(0xE5, (), SIB[:16]), _u(0xE4, (), SIB[:8]), _u(0xE6, (), SIB),
    _u(0x04, [0, 17], [30]), _u(0x05, [1, 17], [146, 33]), _u(0x00, [58], [85]), _u(0x44, [0, 16, 29]), _u(0x49, [6, 64, 129, 196, 1]), _u(0x68, [177]), _u(0x6A, [2, 193, 128]),
    _u(0x69, [0, 140]), _u(0xA0, [3]), _u(0x64, [85, 0, 254, 44]), _u(0x65, [12, 148]), _u(0xA0, [1]), _u(0x25, (), [52, 0, 12, 255]), _u(0x20, (), [122])]
WANT_BLOCK = [_u(0xC2, [6]), _u(0xA0, [6]), _u(0x24, (), [64, 7, 129, 213, 0, 255, 19]), _u(0x81, (), [11]), _u(0xA0, [0]), _u(0x64, [79]), _u(0xA0, [25]), _u(0x65, [x for k in range(26) for x in (7 * k, 255 - k)]),
    _u(0xA0, [255]), _u(0x24, (), [(7 + 29 * k) % 256 for k in range(256)]), _u(0x80, (), [16])]
WANT_GUARD = [_u(0x80, (), [48]), _u(0x68, [177])]
for _g, _r, _w in ((1, 131, (59, 148)), (2, 128, (60, 151)), (3, 129, (61, 150)), (4, 134, (62, 145)), (5, 135, (63, 144)), (6, 132, (64, 147))): WANT_GUARD += [_u(0xC2, [_g]), _u(0x8B, (), [_r]), _u(0x40, _w)]
WANT_GUARD += ['BREAK', _u(0x80, (), [50]), _u(0xC2, [0]), _u(0x80, (), [52])]


# ---- TPI: the same frame as UPDI but with a clock: data changes at the falling edge, is read at the rising edge
def rd_tpi(b, w, guard=True, faulty=False):                                                          # guard=False is NOT the published format, only to look behind the first fault
    c, m = _e(b, w, 'clk'), _e(b, w, 'dat'); up = [t for t, v in c[1:] if v == 1]; dn = [t for t, v in c[1:] if v == 0]; bits = [_at(m, t) for t in up]; T = 1e-4
    for x, y in zip(c[1:], c[2:]): _need(y[0] - x[0] >= .2 - T, f'{x[0]:.2f} us: clock level under 200 ns')
    _need(all(y - x >= .5 - T for x, y in zip(up, up[1:])), 'clock faster than 2 MHz')
    for t, _ in m[1:]: _need(_at(c, t) == 0 and min([u - t for u in up if u > t] + [9]) >= .05, f'{t:.2f} us: data changes while the clock is high or under 50 ns before it rises')
    _need(bits[:16] == [1] * 16, 'no 16 clocks with data high to enable the interface'); i, gt, out = 16, 128, []
    def byte(chip=0, first=0):
        nonlocal i; n = 0
        while i < len(bits) and bits[i]: i += 1; n += 1
        _need(i + 12 <= len(bits), 'recording ends inside a frame'); v = bits[i:i + 12]; at = up[i]
        if first and guard: _need(n == gt + 2, f'{at:.1f} us: the chip answers after {n} idle bits, not after {gt} + 2')
        if chip:
            for t, _ in m[1:]:
                if up[i - 1] < t < up[i + 9]: _need(t - max(x for x in dn if x <= t) <= .2, f'{t:.2f} us: chip data later than 200 ns after the falling edge')
        i += 12
        if not any(v): return 'BREAK'                                                                # 12 zeros; figure 15-5 lets the next start bit follow at once
        _need(v[0] == 0 and v[10:] == [1, 1], f'{at:.1f} us: stop bits'); d = _by(v[1:9], lsb=1)
        if sum(v[1:10]) % 2: _need(faulty, f'{at:.1f} us: parity of {d}'); return ('wrong parity', d)
        return d
    turn = 0                                                                                         # the programmer leaves at least one idle bit after an answer
    while 0 in bits[i:]:
        _need(not turn or bits[i] == 1, 'no idle bit after the answer'); turn = 0; op = byte()
        if op == 'BREAK' or isinstance(op, tuple): out.append(op); continue
        rd = op in (0x20, 0x24) or op & 0x90 == 0x10 or op & 0xF0 == 0x80; _need(rd or op in (0x60, 0x64, 0x68, 0x69, 0xE0) or op & 0x90 == 0x90 or op & 0xF0 == 0xC0, f'unknown instruction {op:02X}'); host, chip = [], []
        if rd: chip.append(byte(1, 1)); turn = 1
        else:
            for _ in range(8 if op == 0xE0 else 1):
                host.append(byte())
                if host[-1] == 'BREAK': break
        if op == 0xC2 and isinstance(host[0], int): gt = 128 >> (host[0] & 7) if host[0] & 7 < 7 else 0
        out.append((op, host, chip))
    return out


# ---- debugWIRE at 9.6 MHz: like RS232 with clock / 128, 8 bits, least significant first; after every break the chip sends 0x55
def rd_debugwire(b, w):
    e = _e(b, w, 'd'); T = 128 / 9.6; fall = [t for t, v in e[1:] if v == 0]; t = 0; out = []; reg = {}
    def nxt(): return next((x for x in fall if x >= t - .1), None)
    def brk():
        nonlocal t; s = nxt(); _need(s is not None, 'no break'); u = next(x for x, v in e if x > s and v == 1); _need(u - s >= 10 * T, f'{s:.1f} us: break of {(u - s) / T:.1f} bits'); t = u; _need(byte() == 0x55, 'no 0x55 after the break')
    def byte():
        nonlocal t; s = nxt(); _need(s is not None, 'recording ends inside a command'); v = [_at(e, s + (k + .5) * T) for k in range(10)]
        for x, y in e[1:]:
            k = (x - s) / T
            if .5 < k < 9.5: _need(abs(k - round(k)) <= .05 * max(1, round(k)), f'{x:.1f} us: edge {k - round(k):.2f} bit off')
        _need(v[0] == 0 and v[9] == 1, f'{s:.1f} us: start or stop bit'); t = s + 9.6 * T; return _by(v[1:9], lsb=1)
    def word(): return byte() * 256 + byte()                                                         # high byte first
    brk(); out.append('BREAK, 55')
    while nxt() is not None:
        c = byte()
        if c in (0xF0, 0xF3): out.append((c, word()))                                                # program counter, signature
        elif c in (0xD0, 0xD1): reg[c] = word(); out.append((c, reg[c]))                             # program counter or start address, breakpoint or end address + 1
        elif c == 0xC2: reg[c] = byte(); out.append((c, reg[c]))                                     # what a memory GO does: 1 = read registers
        elif c in (0x60, 0x66): out.append(c)                                                        # context flags
        elif c == 0x20: _need(reg.get(0xC2) == 1, 'only register reads are known here'); out.append((c, [byte() for _ in range(reg[0xD1] - reg[0xD0])]))
        elif c == 0x30: out.append(c); brk(); out.append('chip BREAK, 55')                           # GO, until the chip stops at a breakpoint
        elif c == 0x07:                                                                              # reset: break and 55 must follow
            if nxt() is None: out.append((c, 'recording ends')); break
            brk(); out.append((c, 'BREAK, 55'))
        else: raise Bad(f'unknown command {c:02X}')
    return out


# ---- Amiga keyboard: a low KDAT is a one, order 6-5-4-3-2-1-0-7; 20 us setup, 20 us clock low, 20 us hold (all "about": 10 %)
def rd_amiga(b, w, wait=143000):
    c, d = _p(b, w, 'kclk', 0), _e(b, w, 'kdat'); kc = _e(b, w, 'kclk'); out, i = [], 0
    if kc[-1][1] == 1 and len(kc) > 2 and kc[-2][0] not in [x for x, _ in c]: c.append((kc[-2][0], kc[-1][0] - kc[-2][0]))
    def bit(): nonlocal i; t, n = c[i]; _near(n, 20, 2, 'KCLK low'); s = max([x for x, _ in d if x < t]); _need(t - s >= 18, f'{t:.1f} us: KDAT set {t - s:.1f} us before KCLK'); x = [y for y, _ in d if y > t]; _need(not x or x[0] - t - n >= 18, f'{t:.1f} us: KDAT held too short'); i += 1; return 1 - _at(d, t)
    def shake():                                                                                     # the computer pulls KDAT low for at least 85 us
        t = c[i - 1][0] + c[i - 1][1]; end = c[i][0] if i < len(c) else 1e18
        h = [(x, y - x) for (x, v), (y, _) in zip(d[1:], d[2:]) if v == 0 and t < x and y < end]
        if not h: return False
        _need(len(h) == 1 and h[0][1] >= 85 and h[0][0] - t <= wait, f'handshake {h}'); return True
    while i < len(c):
        v = []
        for k in range(8):
            v.append(bit()); _need(k == 7 or i < len(c), 'recording ends inside a code')
            if k: _near(c[i - 1][0] - c[i - 2][0], 60, 6, 'bit time')
        code = _by([v[7]] + v[:7]); out.append(('up' if code >> 7 else 'down', code & 127)); ok = shake()
        while not ok:                                                                                # no answer: clock out single ones until the computer answers
            t = c[i - 1][0] + c[i - 1][1]; _need(i < len(c), 'no handshake'); s = max(x for x, _ in d if x < c[i][0]); _near(s - t, wait, .05 * wait, 'wait for the handshake'); _need(bit() == 1, 'resync bit is not a one'); out.append('resync 1'); ok = shake()
    return out


# ---- Macintosh keyboard: the keyboard makes both clocks; most significant bit first
def rd_mac(b, w):
    c, d = _p(b, w, 'clk', 0), _e(b, w, 'dat'); kc = _e(b, w, 'clk')
    if len(c) % 16 == 15: c.append((kc[-2][0], kc[-1][0] - kc[-2][0]))
    out = []; _need(len(c) % 16 == 0, f'{len(c)} clocks'); chg = [t for t, _ in d[1:]]
    for i in range(0, len(c), 16):
        q, a = c[i:i + 8], c[i + 8:i + 16]; _need(_at(d, q[0][0] - .1) == 0, 'the computer does not pull data low before the command'); v = []
        for k, (t, n) in enumerate(q):                                                               # 180 us low, 220 us high; data changes at the falling edge, the keyboard reads 80 us after the rising edge
            _near(n, 180, 9, 'command clock low')
            if k < 7: _near(q[k + 1][0] - t, 400, 20, 'command clock'); _need(all(x - t < 20 for x in chg if t < x < q[k + 1][0]), f'{t:.1f} us: data changes away from the falling edge')
            v.append(_at(d, t + n + 80))
        cmd = _by(v); _need(cmd in (0x10, 0x14, 0x16, 0x36), f'unknown command {cmd:02X}'); turn = [x for x in chg if q[7][0] + 20 < x < a[0][0]]; _need(turn and turn[0] > q[7][0] + q[7][1] + 80 and _at(d, turn[0]) == 1, 'the computer does not let data go high'); v = []
        _need(a[0][0] - turn[0] <= 250000 * 1.05, 'answer later than 1/4 s')
        for k, (t, n) in enumerate(a):                                                               # 160 us low, 170 us high; data is set 40 us before the falling edge and stays for 330 us
            _near(n, 160, 8, 'answer clock low'); x = [y for y in chg if t - 170 < y < t]
            if k < 7: _near(a[k + 1][0] - t, 330, 16.5, 'answer clock')
            if x and (k or _at(d, x[-1]) == 0): _near(t - x[-1], 40, 2, 'data before the clock')
            _need(not [y for y in chg if t <= y <= t + n], f'{t:.1f} us: data changes while the clock is low'); v.append(_at(d, t + n))
        ans = _by(v); _need(ans & 1, 'bit 0 of the answer is not one'); _need(cmd != 0x36 or ans in (0x7D, 0x77), 'answer to the test'); out.append((cmd, ans))
    return out


READERS = {
    'bdm': (rd_bdm, WANT_BDM),
    'cjtag': (rd_cjtag8, WANT_CJTAG),
    'tilink': (rd_tilink, [(6, 0x68, []), (0x86, 0x56, []), (0x86, 9, []), (6, 0x15, [247, 44, 225]), (0x86, 0x56, []), (6, 0x36, [1]), (0x86, 0x56, [])]),
    'sle4442': (rd_sle4442, [('ATR', [162, 19, 16, 145]), (48, 250, 0, [129, 21, 255, 44, 0, 62]), (49, 0, 0, [7, 0, 0, 0]), (57, 0, 3, '124 clocks'), (51, 1, 197, '3 clocks'),
                             (52, 0, 0, [240, 255, 254, 125]), (48, 255, 0, [154])]),                 # error counter 7 -> 3 only turns ones into zeros: write without erase, 124 clocks
    'updi': (rd_updi, WANT_UPDI),
    'updi-block': (rd_updi, WANT_BLOCK),
    'updi-guard': (lambda b, w: rd_updi(b, w, exact=True), WANT_GUARD),
    'tpi': (rd_tpi, [(0x8F, [], [128]), (0xC2, [3], []), (0xE0, list(0x1289AB45CDD888FF.to_bytes(8, 'little')), []), (0x80, [], [2]), (0x68, [192], []), (0x69, [63], []), (0x24, [], [30]), (0x24, [], [144]), (0x24, [], [3]),
                     (0xF3, [29], []), (0x64, [169], []), (0x72, [], [128])]),
    'tpi-guard': (rd_tpi, [(0x24, [], [30])] + [x for g in (1, 2, 3, 4, 5, 6, 7, 0) for x in ((0xC2, [g], []), (0x82, [], [g]))]),   # rd_tpi wants exactly guard time + 2 idle bits: 130, 66, 34, 18, 10, 6, 4, 2, 130
    'tpi-break': (rd_tpi, [(0xE0, [255, 'BREAK'], []), (0xC2, [7], [])]),
    'tpi-parity': (lambda b, w: rd_tpi(b, w, faulty=True), [('wrong parity', 194)]),
    'tpi-parity-chip': (lambda b, w: rd_tpi(b, w, faulty=True), [(0xC2, [7], []), (0x80, [], [('wrong parity', 194)]), (0xC2, [6], [])]),
    'updi-parity': (lambda b, w: rd_updi(b, w, faulty=True), [('wrong parity', 128)]),
    'updi-parity-chip': (lambda b, w: rd_updi(b, w, faulty=True), [_u(0x80, (), [('wrong parity', 194)]), _u(0xC3, [7])]),
    'debugwire': (rd_debugwire, ['BREAK, 55', (0xF3, 0x950F), (0xF0, 0x1235), 0x66, (0xD0, 0), (0xD1, 8), (0xC2, 1), (0x20, [62, 0, 255, 129, 85, 12, 148, 1]), 0x60, (0xD0, 0x347), 0x30, 'chip BREAK, 55', (7, 'BREAK, 55')]),
    'amiga-kbd': (rd_amiga, [('down', 53), ('up', 53), ('down', 0), ('up', 125), ('down', 70)]),
    'amiga-kbd-lost': (lambda b, w: rd_amiga(b, w, wait=1000), [('down', 53), 'resync 1', 'resync 1', ('up', 121), ('down', 53)]),   # 0xF9 = "last code was lost", then the code again; the title says 1 ms
    'mac-kbd': (rd_mac, [(0x16, 11), (0x10, 0x7B), (0x14, 229), (0x36, 0x7D)]),
}
