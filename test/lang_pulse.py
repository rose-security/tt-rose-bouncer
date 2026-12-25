"""Pulse languages: infrared, 433 MHz remotes, RFID, time codes, sensors. Executed inside languages.py (L, D, par, crc8, crc16, hexes are there).
Expected values are worked out here from the published frame formats, not with the programs."""
def bits_msb(v, n): return [v >> n - 1 - i & 1 for i in range(n)]
def bits_lsb(v, n): return [v >> i & 1 for i in range(n)]
def pack(b): b = list(b) + [0] * (-len(b) % 8); return [int(''.join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8)]       # first bit = bit 7
rev8 = lambda v: int(f'{v:08b}'[::-1], 2)

# ---- infrared
L('ir-rc6', 'rc6', 65000, [('mode', 0b0001), ('addr', 0x04), ('cmd', 0x5C), ('mode', 0b0000), ('addr', 0xA7), ('cmd', 0x35)], [0b00010000, 0x04, 0x5C, 0, 0xA7, 0x35], step=500, params=dict(GAP=5000), title='RC6 infrared remote (mode 0)',
  sigrok=('ir_rc6:ir={d}', 'ir_rc6=field:togglebit:address:command', ['Field: 0', 'Toggle: 1', 'Address: 04', 'Data: 5C', 'Field: 0', 'Toggle: 0', 'Address: A7', 'Data: 35']))   # the decoder ends a frame after 6 t of silence (12 t if the last bit is a 1), so the gap must be longer
sm = [0x07, 0x07, 0x02, 0xFD]
L('ir-samsung', 'ir_space', 90000, D(sm) + [('ok', 1)], sm, step=500, title='Samsung infrared remote (32 bits)')
L('ir-jvc', 'ir_space', 105000, [('lead', 1)] + D([0x59, 0x35]) + [('lead', 0)] + D([0x59, 0x35]), [0x59, 0x35, (1, 0x59), 0x35], step=500, title='JVC infrared remote, repeat without leading burst',
  params=dict(HM=8400, HS=4200, MARK=526, ZERO=524, ONE=1574, BYTES=2, WIDTH=0, SHORT=1))
def kaseikyo(vendor, addr, cmd):
    v0, v1 = vendor & 255, vendor >> 8; p = v0 ^ v1; w = addr << 4 | (p ^ p >> 4) & 15; b = [w & 255, w >> 8, cmd]
    return [v0, v1] + b + [b[0] ^ b[1] ^ b[2]]
kp = kaseikyo(0x2002, 0x008, 0x3D); bad = kp[:5] + [kp[5] ^ 4]
L('ir-kaseikyo', 'ir_space', 160000, D(kp) + [('ok', 1)] + D(bad) + [('ok', 0)], kp + bad, step=500, title='Kaseikyo infrared remote (Panasonic, 48 bits)',
  params=dict(HM=3456, HS=1728, MARK=432, ZERO=432, ONE=1296, BYTES=6, INIT=rev8(0x20 ^ 0x02)))
rc = pack(bits_msb(0xF, 4) + bits_msb(0x9A, 8) + bits_msb(0x0, 4) + bits_msb(0x65, 8))
L('ir-rca', 'ir_space', 85000, D(rc) + [('ok', 1)], rc, step=500, title='RCA infrared remote (12 bits and their inverse)', params=dict(HM=4000, HS=4000, MARK=500, ZERO=1000, ONE=2000, BYTES=3, LSB=0, WIDTH=12, INIT=0xFFF))
def lego(ch, mode, dat): return [ch << 4 | mode, dat << 4 | 0xF ^ ch ^ mode ^ dat]
lg = lego(0x9, 0x4, 0xB) + lego(0x1, 0x5, 0x7); lg[3] ^= 1
L('ir-lego', 'ir_space', 60000, D(lg[:2]) + [('ok', 1)] + D(lg[2:]) + [('ok', 0)], lg, step=500, title='LEGO Power Functions infrared remote', params=dict(HM=158, HS=1026, MARK=158, ZERO=263, ONE=553, BYTES=2, LSB=0, WIDTH=4, INIT=0xF, GAP=10000))
def sharp(adr, cmd, ext): v = adr | cmd << 5 | ext << 13; w = v ^ 0x7FE0; return [v & 255, v >> 8, w & 255, w >> 8]
sh = sharp(0x03, 0x11, 0b01)
L('ir-sharp', 'sharp', 150000, [x for i in (0, 2) for x in (('low', sh[i]), ('high', sh[i + 1] << 1))] + [('ok', 1)], sh, step=500, title='Sharp / Denon infrared remote (frame and inverted frame)')

# ---- 433 MHz remotes (demodulated)
ev = [0xA5, 0x3C, 0x14]
L('ev1527', 'ev1527', 75000, D(ev + ev), ev + ev, step=500, down=['d'], params=dict(LCK=250), pparams=dict(LCK=350), title='EV1527 433 MHz remote, receivers learn the clock')
def pt(s): return pack([b for c in s for b in {'0': (0, 0), '1': (1, 1), 'f': (0, 1)}[c]])
p1, p2 = '01f0f110ff10', 'f0011fff0100'
L('pt2262', 'pt2262', 116000, D(pt(p1), 'digits') + [('sync', 0)] + D(pt(p2), 'digits') + [('sync', 0)], pt(p1) + pt(p2), step=500, down=['d'], title='PT2262 433 MHz remote (tri-state digits)',
  sigrok=('rc_encode:data={d}', 'rc_encode=bit-0:bit-1:bit-f:bit-U:bit-sync', list(p1) + ['Sync'] + list(p2) + ['Sync']))
nx = 0x2C5A9E3 << 6 | 0b01 << 4 | 0b0110                          # sender (26 bits), group 0, on, unit 6
nx = [nx >> s & 255 for s in (24, 16, 8, 0)]
L('nexa', 'nexa', 85000, D(nx), nx, step=500, down=['d'], title='Nexa / Proove 433 MHz socket')
def somfy(key, cmd, roll, addr):
    f = [key, cmd << 4, roll >> 8, roll & 255, addr & 255, addr >> 8 & 255, addr >> 16]; c = 0
    for v in f: c ^= v ^ v >> 4
    f[1] |= c & 15
    for i in range(1, 7): f[i] ^= f[i - 1]
    return f
sf = somfy(0xA7, 0x2, 0x1234, 0x5A7E31); assert sf[6] >> 4 == sf[6] & 15
L('somfy', 'somfy', 118000, D(sf) + [('ok', 1)], sf, step=500, down=['d'], title='Somfy RTS blinds')

# ---- pulses that are a time
def halves(us): return [('hi', us >> 8), ('lo', (us & 255) // 4)]
XT = (60, 60.003, 59.997, 60.001, 60)                              # crystal clocks: the length of a pulse is the message
pc = [[10, 125, 240, 60, 200, 33, 90, 171], [11, 124, 239, 61, 201, 34, 91, 170]]
L('ppm', 'ppm', 47000, [x for f in pc for x in [('frame', 0)] + [y for v in f for y in halves(1000 + 4 * v)]], [(i == 7, v + 1) for f in pc for i, v in enumerate(f)], step=200, mhz=XT, norm=dict(lo=(4, 0)),
  quiet=[0], title='RC PPM sum signal (8 channels)')               # quiet: the sender makes the times, it measures nothing
L('hcsr04', 'hcsr04', 14000, halves(58 * 10) + halves(58 * 44) + halves(2000), [0, 0, 0], [10, 44, (1, 0)], params=dict(REST=1000, NONE=2000), step=100, mhz=XT, norm=dict(lo=(4, 0)), down=['trig', 'echo'],
  quiet=[1], title='HC-SR04 ultrasonic distance sensor')           # quiet: B is the sensor and makes the time
zw = [0x03, 0x5B, 0x02, 0x9C]
L('zacwire', 'zacwire', 9000, D(zw), zw, step=50, params=dict(WINDOW=100), pparams=dict(WINDOW=125), title='ZACwire (TSic temperature sensors)')

# ---- slow codes
MORSE = {'S': '...', 'O': '---', 'P': '.--.', 'A': '.-', 'R': '.-.', 'I': '..', '5': '.....', '?': '..--..'}
def morse_q(t): return [x for w in t.split() for i, c in enumerate(w) for x in (len(MORSE[c]), (int(i == len(w) - 1), int(MORSE[c].replace('.', '0').replace('-', '1').ljust(8, '0'), 2)))]
def morse_w(t): return [x for w in t.split() for x in [('letter', int('1' + MORSE[c].replace('.', '0').replace('-', '1'), 2)) for c in w] + [('word', 0)]]
def pulse_morse_ok(o): return o[1:] == list('osparis5?')
L('morse', 'morse', 55000, morse_w('SOS PARIS 5?'), morse_q('SOS PARIS 5?'), step=500, down=['key'], params=dict(DOT=400), title='Morse code',
  sigrok=('morse:data={key}:timeunit=0.0004', 'morse=letter', pulse_morse_ok))   # the decoder needs one edge to start: it can miss the first dot
def bcd(v): return v // 10 << 4 | v % 10
def dcf(mi, h, d, wd, mo, y, weather=0b01011001110101, flags=0b100100):
    b = [0] + bits_lsb(weather, 14) + bits_lsb(flags, 6)             # bits 15-20: call, A1, Z1 (summer), Z2 (winter), A2, 1
    m = bits_lsb(bcd(mi), 7); hh = bits_lsb(bcd(h), 6); dd = bits_lsb(bcd(d), 6) + bits_lsb(wd, 3) + bits_lsb(bcd(mo), 5) + bits_lsb(bcd(y), 8)
    for f in (m, hh, dd): b += f + [sum(f) & 1]
    assert len(b) == 59 and b[20] == 1 and b[17] != b[18]; return b
def groups(b, lens):
    out = []; i = 0
    for n in lens: out.append(sum(x << k for k, x in enumerate(b[i:i + n]))); i += n
    return out
DL = (5, 8, 8, 8, 8, 8, 8, 6); db = dcf(42, 17, 25, 5, 12, 26); dq = groups(db, DL)
def pulse_dcf_sigrok(b, right):                                         # sigrok's decoder wants real seconds: stretch the time by 1000
    import subprocess, tempfile, os
    e = b.edges(right['d']); path = tempfile.mktemp('.vcd')
    with open(path, 'w') as f:
        f.write('$timescale 1 us $end\n$scope module bus $end\n$var wire 1 ! d $end\n$upscope $end\n$enddefinitions $end\n' + ''.join(f'#{round(t - e[0][0])}\n{v}!\n' for t, v in e) + f'#{round(e[-1][0] - e[0][0]) + 2500000}\n')
    r = subprocess.run(['sigrok-cli', '-i', path, '-I', 'vcd:downsample=1000', '-P', 'dcf77:data=d'], capture_output=True, text=True, timeout=120); os.unlink(path)
    miss = [x for x in ('Minutes: 42', 'Hours: 17', 'Day: 25', 'Month: 12 (December)', 'Year: 26') if x not in r.stdout]
    return f'sigrok (dcf77, stretched) did not read {miss}: {r.stdout[-300:]} {r.stderr[-200:]}' if miss else None
L('dcf77', 'dcf77', 64500, [('minute', 0)] + D([v << 8 - n for v, n in zip(dq, DL)]) + [('parity', 1), ('minute', 0)], dq + [0], step=500, down=['d'], params=dict(MS=1, PRE=5), title='DCF77 time signal (1000 times faster)', check=pulse_dcf_sigrok)
def irig(s, m, h, d, sbs):                                         # element 0 .. 99, None = mark
    e = [0] * 100
    for at, v, n in ((1, s % 10, 4), (6, s // 10, 3), (10, m % 10, 4), (15, m // 10, 3), (20, h % 10, 4), (25, h // 10, 2), (30, d % 10, 4), (35, d // 10 % 10, 4), (40, d // 100, 2), (80, sbs & 511, 9), (90, sbs >> 9, 8)): e[at:at + n] = bits_lsb(v, n)
    for i in [0] + list(range(9, 100, 10)): assert e[i] == 0; e[i] = None
    return e
def irig_q(e): return [groups(e[1:9], [8])[0]] + [(e[i + 8], groups(e[i:i + 8], [8])[0]) for i in range(10, 100, 10)]
def irig_w(e): return [('second', 0), ('data', irig_q(e)[0])] + [x for s, v in irig_q(e)[1:] for x in [('data', v)] + [('extra', 1)] * s]
irig1 = irig(47, 58, 23, 359, 23 * 3600 + 58 * 60 + 47); irig2 = irig(48, 58, 23, 359, 23 * 3600 + 58 * 60 + 48)
L('irig-b', 'irigb', 22500, irig_w(irig1) + irig_w(irig2), irig_q(irig1) + irig_q(irig2), step=100, down=['d'], params=dict(MS=10, PRE=1), title='IRIG-B time code (100 times faster)')

# ---- radio pager, wireless charging
def bch(info21):                                                   # 21 bits -> 32 bits: division by the generator, then even parity
    r = info21 << 10
    for i in range(30, 9, -1):
        if r >> i & 1: r ^= 0b11101101001 << i - 10
    w = (info21 << 10 | r) << 1; return w | bin(w).count('1') & 1
IDLE = 0x7A89C197; assert bch(IDLE >> 11) == IDLE                  # a known word of the standard proves the function
def page(words): return [x for w in words for x in (w >> 24, w >> 16 & 255, w >> 8 & 0xF8 | (w & 1) << 2)]
def pw(words): return [x for i, w in enumerate(words) for x in [('sync', 0)] * (i % 16 == 0) + D(w.to_bytes(4, 'big'))]
ps = [IDLE] * 6 + [bch(0x12345 << 2 | 3), bch(1 << 20 | 0x5A5A5), bch(1 << 20 | 0xC0FFE)] + [IDLE] * 7 + [bch(0x0F1E2 << 2)] + [IDLE] * 15
L('pocsag', 'pocsag', 33000, pw(ps) + [('end', 0)], page(ps), step=50, down=['d'], params=dict(BAUD=38400, PREAMBLE=4), title='POCSAG radio pager (38400 baud, real ones have up to 2400)')
def qi_pkt(b): x = 0; [x := x ^ v for v in b]; return b + [x]
q1, q2 = qi_pkt([0x01, 0xA7]), qi_pkt([0x03, 0xFE])
L('qi', 'qi', 72000, D(q1) + [('end', 0)] + D(q2) + [('end', 0)], [(i == 2, v) for q in (q1, q2) for i, v in enumerate(q)], step=500, down=['d'], title='Qi wireless charging messages',
  sigrok=('qi:qi={d}', 'qi=packets-data:packets-checksum-ok:bytes-errors:packets-checksum-err', ['Signal Strength: 167', 'Checksum OK', 'Control Error: -2', 'Checksum OK']))

# ---- cards and tags
t2 = [int(c, 16) for c in 'B4917D2812F']; x = 0
for v in t2: x ^= v
t2 += [x]
L('magstripe', 'magstripe', 45000, (D([v << 4 for v in t2], 'digit') + [('end', 0)]) * 2, t2 * 2, step=100, down=['d'], params=dict(BT=100), pparams=dict(BT=1333), title='Magnetic stripe card (track 2), receivers learn the speed')
def em(tag):
    n = [int(c, 16) for c in f'{tag:010X}']; c = 0
    for v in n: c ^= v
    return [v << 4 for v in n + [c]], [('start', 0)] + D(n, 'nibble') + [('column', c << 1)]
e1, w1 = em(0x1E00A5C37F); e2, w2 = em(0x010F9B0246)
L('em4100', 'em4100', 23000, w1 + w1 + w2, e1 + e1 + e2, step=50, down=['d'], params=dict(BT=64), title='EM4100 RFID tag (8 times faster)',
  sigrok=('em4100:data={d}:datarate=64:coilfreq=1000000:polarity=active-low', 'em4100=tag:rowparity-err:colparity-err', ['Tag: 1E00A5C37F'] * 2))   # it prints a tag when the next one begins
def fdx(ident, country, animal):
    v = ident | country << 38 | animal << 63; b = [v >> 8 * i & 255 for i in range(8)]; c = 0
    for x in b:
        for k in range(8): c = (c << 1 ^ (0x1021 if (c >> 15 ^ x >> k) & 1 else 0)) & 0xFFFF
    return b, c
f1, fdx_crc = fdx(123456789012, 528, 1); app = [0x00, 0xA5, 0x3C]
def pulse_fdx_wire(b, right, body=f1 + [int(f'{fdx_crc:016b}'[8 * k:8 * k + 8][::-1], 2) for k in (0, 1)] + app):      # no sigrok decoder: read the wire here, with the frame of the standard
    e = b.edges(right['d']); T = 1e9 * 32 / 536800; d = [t for t, v in e]; bits = []; i = 1
    while i < len(d) - 1:
        if d[i + 1] - d[i] > 0.75 * T: bits.append(1); i += 1
        else: bits.append(0); i += 2
    s = ''.join(map(str, bits))
    exp = '0' * 10 + '1' + ''.join(f'{x:08b}'[::-1] + '1' for x in body)
    return None if len(exp) == 128 and s.startswith(exp + exp[:-1]) else f'the wire does not carry the FDX-B frame twice: {s}'
L('fdx-b', 'fdxb', 17500, ([('start', 0)] + D(f1) + [('ok', 1)] + D(app)) * 2, (f1 + app) * 2, step=20, down=['d'], params=dict(CARRIER=536800), title='FDX-B animal tag, ISO 11784 (4 times faster)', check=pulse_fdx_wire)
def crc_x25(b):                                                    # reflected, start FFFF, inverted
    c = 0xFFFF
    for v in b:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0x8408 if c & 1 else 0)
    c ^= 0xFFFF; return [c & 255, c >> 8]
assert crc_x25(b'123456789') == [0x6E, 0x90]                       # the published check value of CRC-16/X-25 is 906E
inv = [0x26, 0x01, 0x00]; inv += crc_x25(inv); bad15 = inv[:4] + [inv[4] ^ 0x10]       # inventory request
def ppm4(b): return [(v >> s & 3) + 1 for v in b for s in (0, 2, 4, 6)] + [5]
L('iso15693', 'iso15693', 4200, [('start', 0)] + D(inv) + [('ok', 1), ('start', 0)] + D(bad15) + [('ok', 0)], ppm4(inv) + ppm4(bad15), title='ISO 15693 reader (1 out of 4)')
def crc_a(b):
    c = 0x6363
    for v in b:
        c ^= v
        for _ in range(8): c = c >> 1 ^ (0x8408 if c & 1 else 0)
    return [c & 255, c >> 8]
ac = [0x93, 0x20]; rd = [0x30, 0x04]; rd += crc_a(rd)              # REQA, anticollision, READ block 4
m = '0' + f'{0x26:08b}'[::-1]                                      # start bit, 7 bits, the 0 at the end
def miller_bits(b): return '0' + ''.join(f'{v:08b}'[::-1] + str(1 ^ bin(v).count('1') & 1) for v in b)
def pulse_miller_ok(o, want=[m, miller_bits(ac) + '0', miller_bits(rd) + '0']): return [''.join(x.split()) for x in o] == want
L('iso14443a', 'iso14443a', 1100, [('data', 0x26), ('short', 0)] + D(ac) + [('end', 0)] + D(rd) + [('end', 0)], [(1, 0x26)] + ac + [(1, 0)] + rd + [(1, 0)], title='ISO 14443A reader (modified Miller)',
  sigrok=('miller:data={d}:baudrate=106000:edge=falling', 'miller=bitstring', pulse_miller_ok))   # start bit, bytes with parity, the 0 at the end

# ---- questions and answers on one wire
wr = [0x40, 3, 0x00, 0x7F, 0x80, 0xA0, 0x5B, 0x01]; swim_rd = [0x20, 2, 0x00, 0x50, 0x0E]; an = [0xC5, 0x1A]
def pulse_swim_sigrok(b, right):                                        # sigrok's decoder wants the sample rate at the start, a VCD file cannot give it: convert first
    import subprocess, tempfile, os
    p = tempfile.mktemp(); b.vcd(p + '.vcd', [right['d']])
    subprocess.run(['sigrok-cli', '-i', p + '.vcd', '-I', 'vcd:downsample=10', '-o', p + '.sr'], capture_output=True, timeout=120)
    r = subprocess.run(['sigrok-cli', '-i', p + '.sr', '-P', 'swim:swim=' + right['d'], '-A', 'swim=cmd:bytes:address:byte-write:byte-read:nack'], capture_output=True, text=True, timeout=120)
    os.unlink(p + '.vcd'); os.unlink(p + '.sr'); o = [l.split(': ', 1)[-1] for l in r.stdout.splitlines()]
    return None if o == PULSE_SWIM_READS else f'sigrok (swim) read {o} {r.stderr[-300:]}'
PULSE_SWIM_READS = ['0x02', 'write on-the-fly', '0x03', 'byte count 0x03', '0x00', '0x7f', '0x80', 'address 0x007f80', '0xa0', '0x5b', '0x01', '0x01', 'read on-the-fly', '0x02', 'byte count 0x02',
  '0x00', '0x50', '0x0e', 'address 0x00500e', '0xc5', '0x1a', '0x00', 'system reset']
L('swim', 'swim', 1000, [('cmd', 2)] + D(wr[1:]) + [('cmd', 1)] + D(swim_rd[1:]) + D(an, 'read') + [('cmd', 0)], wr + swim_rd + [0x00], an, title='STM8 SWIM debug port',
  check=pulse_swim_sigrok)
L('adb', 'adb', 36000, [('cmd', 0x2C)] + D([0x91, 0x7A], 'talk') + [('end', 0), ('cmd', 0x3C), ('silence', 0), ('cmd', 0x2B)] + D([0x02, 0x03, 0xFD], 'listen') + [('end', 0), ('cmd', 0x3C)] + D([0x4A, 0xB5, 0x00], 'talk') + [('end', 0)],
  [0x2C, 6000.0, 0x3C, 7000.0, 0x2B, 0x02, 0x03, (1, 0xFD), 0x3C], [0x91, (1, 0x7A)], bdelay=(7, [0x4A, 0xB5, (1, 0x00)], []),
  step=50, title='Apple Desktop Bus')
GCR = [0x19, 0x1B, 0x12, 0x13, 0x1D, 0x15, 0x16, 0x17, 0x1A, 0x09, 0x0A, 0x0B, 0x1E, 0x0D, 0x0E, 0x0F]
def dshot_cmd(thr, tel): v = thr << 1 | tel; return [v >> 4, (v & 15) << 4], [('cmd', v >> 4), ('cmd2', (v & 15) << 4 | ~(v ^ v >> 4 ^ v >> 8) & 15)]
def erpm(e, m):
    v = e << 9 | m; v = v << 4 | (v ^ v >> 4 ^ v >> 8) & 15; g = 0
    for s in (12, 8, 4, 0): g = g << 5 | GCR[v >> s & 15]
    return [g >> 12, g >> 4 & 255, (g & 15) << 4], [('answer', g >> 12), ('answer', g >> 4 & 255), ('answer', g & 15)]
d1, x1 = dshot_cmd(1046, 0); d2, x2 = dshot_cmd(47, 1); d3, x3 = dshot_cmd(2047, 0); r1, y1 = erpm(3, 0x155); r2, y2 = erpm(7, 0x1FF)
L('dshot-bidir', 'bdshot', 420, x1 + y1 + x2 + y2 + x3 + [('silence', 0)], d1 + d2 + d3, r1 + r2, title='Bidirectional DShot600')

# ---- audio. A does not report what it sends: the host port is busy with the data (mute)
sa = [(0, 0x123456, 1, 0, 0), (2, 0xFEDCBA, 0, 0, 1), (1, 0x000001, 0, 1, 0), (2, 0x800000, 0, 0, 0), (1, 0x7FFFFF, 0, 0, 1), (2, 0xA5A5A5, 1, 1, 1)]      # preamble (B M W), audio, V, U, C
def spdif_q(l): return [x for p, v, V, U, C in l for x in ((int(p == 0), v & 255), v >> 8 & 255, v >> 16, V | U << 1 | C << 2)]
def spdif_w(l): return [x for p, v, V, U, C in l for x in D(v.to_bytes(3, 'little')) + [(('block', 'left', 'right')[p], V << 3 | U << 2 | C << 1 | (bin(v).count('1') + V + U + C) & 1)]]
L('spdif', 'spdif', 170, spdif_w(sa), spdif_q(sa), params=dict(CLK=61440000, FS=32000), mute={0: ['data', 'left', 'right', 'block']}, mhz=(61.44, 61.7, 61.2, 61.55, 61.4), down=['d'], step=1, title='S/PDIF / AES3 digital audio, 32 kHz',
  sigrok=('spdif:data={d}', 'spdif=preamble:samples', ['Preamble W', 'Audio 0xfedcba', 'Preamble M', 'Audio 0x1', 'Preamble W', 'Audio 0x800000', 'Preamble M', 'Audio 0x7fffff', 'Preamble W']))   # it needs a subframe to learn the speed and an edge after the last one
L('spdif-48k', 'spdif', 55, spdif_w(sa[:2]), spdif_q(sa[:2]), params=dict(CLK=61440000), mhz=(61.44, 61.7, 61.2, 61.55, 61.4), mute={0: ['data', 'left', 'right', 'block']}, down=['d'], step=1, title='S/PDIF, 48 kHz (one block of 8 bytes from the queue)')
