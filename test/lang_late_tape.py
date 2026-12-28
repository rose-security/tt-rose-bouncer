"""Tapes, disks, time codes and dialling. Executed inside languages.py (L, D, par ... are there).
Expected values are worked out here from the published formats, not with the programs."""
# ---- audio cassettes. The leaders are shorter than on a real tape (5 s): they carry no data
L('kansas', 'kansas', 150000, D([0x35, 0xE2]) + [('end', 0)] + D([0x0B]) + [('end', 0)], [0x35, 55000.0, 0xE2, (1, 0), 0x0B, (1, 0)], step=500, params=dict(LEADER=1, CYC=32), title='Kansas City Standard cassette, 300 baud (short leader)')
def msx(*blocks): return [x for b in blocks for x in [(2, 1)] + b + [(1, 0)]], [x for b in blocks for x in [('header', 0)] + D([v for v in b if not isinstance(v, float)]) + [('end', 0)]]
mxa, mxw = msx([0xD3, 0x4A], [0x1A, 0xE4])
L('msx-tape', 'msx_tape', 90000, mxw, mxa, step=500, params=dict(UNIT=40), title='MSX cassette, 1200 baud (short header)')
mxa, mxw = msx([0xD0, 0x35, 0x8E], [0x07, 0xF2]); mxa.insert(1, 13000.0)      # the first byte is late: the header lasts longer
L('msx-tape-2400', 'msx_tape', 60000, mxw, mxa, step=500, params=dict(BAUD=2400, UNIT=40), pparams=dict(BAUD=1200, UNIT=40), title='MSX cassette, 2400 baud, receivers learn the speed (short header)')
def zxt(*blocks):
    w = []
    for b in blocks:
        x = 0
        for v in b: x ^= v
        w += [('start', 0)] + D(b + [x]) + [('end', 1)]
    return [y for i, b in enumerate(blocks) for y in [(int(b[0] < 128), b[0])] + b[1:] + [(1, 0)]], w
zxa, zxw = zxt([0x00, 0x03, 0x4A], [0xFF, 0xA1, 0x34])
L('zx-tape', 'zx_tape', 100000, zxw, zxa, step=500, down=['d'], params=dict(LONG=20, SHORT=10, PAUSE=4), title='ZX Spectrum cassette (short pilot)')
L('zx-tape-copy', 'zx_tape', 90000, [('start', 0)] + D([0x00, 0x03, 0x4A, 0x49]) + [('end', 1), ('start', 0)] + D([0xFF, 0xA1, 0x5A]) + [('end', 0)], [(1, 0x00), 0x03, 0x4A, 0x49, (1, 0), 0xFF, 0xA1, 0x5A, (1, 0)], step=500, down=['d'],
  params=dict(LONG=20, SHORT=10, PAUSE=4, SUM=0), title='ZX Spectrum cassette, checksums from the host, one wrong (short pilot)')
def c64(b):                                                        # a block as the Kernal writes it: count down, bytes, XOR, and all that once more
    x = 0
    for v in b: x ^= v
    c = [[k | v for v in range(9, 0, -1)] + b + [x] for k in (0x80, 0)]
    return [x for b in c for x in [1] + b + [(1, 0)]], [x for b in c for x in D(b) + [('end', 0)]]
c6a, c6w = c64([0xA9, 0x07, 0x60])                                 # a very short program: LDA #7, RTS
L('c64-tape', 'c64_tape', 295000, c6w, c6a, step=500, params=dict(UNIT=30), title='Commodore Datasette, a block and its copy (short leader)')

# ---- floppy disks
sec = [(i * 73 + (i >> 3) * 5 + 0x21) & 255 for i in range(256)]; sec[:6] = [0x00, 0x00, 0xFF, 0xFF, 0xA1, 0x01]
idf = [0xFE, 0x27, 0x01, 0x05, 0x01]                                 # track 39, side 1, sector 5, 256 bytes
L('mfm', 'mfm', 12200, [('mark', 0xFE)] + D(idf[1:]) + [('end', 1), ('mark', 0xFB)] + D(sec) + [('end', 1)], idf + [(1, 22), 0xFB] + sec + [(1, 54)], step=20, title='MFM floppy disk, one sector, 250 kbit/s')
L('mfm-hd', 'mfm', 6300, [('mark', 0xFE)] + D(idf[1:]) + [('end', 1), ('mark', 0xF8)] + D(sec[::-1]) + [('end', 1)], idf + [(1, 22), 0xF8] + sec[::-1] + [(1, 54)], step=20, params=dict(RATE=500000), title='MFM high density floppy disk, one sector, 500 kbit/s')
def four4(v): return [v >> 1 | 0xAA, v | 0xAA]
def zeros(v): return f'{v:08b}'.count('00')
gcr = [v for v in range(0x80, 0x100) if '11' in f'{v:08b}'[1:] and '000' not in f'{v:08b}' and zeros(v) < 2]                            # the bytes of the 6-and-2 code: two ones side by side behind bit 7, one pair of zeros at most
assert len(gcr) == 64 and (gcr[0], gcr[-1]) == (0x96, 0xFF)
def six2(b):                                                       # 256 bytes -> 343 bytes on the disk: the low two bits of all bytes first, then the high six, a chain of XORs
    r = lambda v: (v & 1) << 1 | v >> 1 & 1; b = b + [0, 0]; low = [r(b[j]) | r(b[j + 86]) << 2 | r(b[j + 172]) << 4 for j in range(86)]
    v = low[::-1] + [x >> 2 for x in b[:256]]; return [gcr[x ^ y] for x, y in zip([0] + v, v + [0])]
adr = [y for v in (254, 0x11, 0x0B) for y in four4(v)]; chk = four4(254 ^ 0x11 ^ 0x0B); d62 = six2(sec); end = [0xDE, 0xAA, 0xEB]
L('disk2', 'disk2', 13700, [('field', 0x96)] + D(adr + chk) + [('sum', 1)] + D(end) + [('field', 0xAD)] + D(d62 + end), [(1, 14), 0x96] + adr + [(1, 6), 0xAD] + d62 + [(1, 16)], step=20, title='Apple Disk II, one sector')

# ---- time codes and dialling
def ltc(h, m, s, f, user, drop=0):                                 # -> the 8 bytes in front of the sync word, 30 pictures per second
    b = [0] * 64
    for at, v, n in ((0, f % 10, 4), (8, f // 10, 2), (10, drop, 1), (16, s % 10, 4), (24, s // 10, 3), (32, m % 10, 4), (40, m // 10, 3), (48, h % 10, 4), (56, h // 10, 2)): b[at:at + n] = [v >> i & 1 for i in range(n)]
    for k in range(8): b[4 + 8 * k:8 + 8 * k] = [user >> 4 * k + i & 1 for i in range(4)]
    if (b.count(0) + 3) % 2: b[27] = 1                             # polarity correction: an even number of zeros in all 80 bits (the sync word has three)
    return [sum(x << i for i, x in enumerate(b[k:k + 8])) for k in range(0, 64, 8)]
t1, t2 = ltc(17, 42, 36, 28, 0x2612289A), ltc(17, 42, 36, 29, 0x2612289A)
fw = [('forwards', 0)] + D(t2) + [('forwards', 0)]                  # forwards nobody can read the first picture, there is no sync word in front of it
L('ltc', 'ltc', 222000, fw + [('backwards', 0)] + D(t2[::-1]) + [('backwards', 0)] + D(t1[::-1]) + fw,                    # two pictures forwards, a stop, the same two backwards, and forwards again
  t1 + t2 + [72000.0, (1, 0)] + t2[::-1] + t1[::-1] + [(1, 0)] + t1 + t2, step=200, down=['d'], title='SMPTE linear time code, 30 pictures per second')
call1, call2 = [3, 10, 7, 1, 9, 2, 8, 5, 4, 6], [2, 11, 10]           # 11 is no digit
L('pulse-dial', 'pulse_dial', 47000, [('lifted', 1)] + D(call1, 'digit') + [('hungup', 0), ('lifted', 1), ('digit', 2), ('bad', 0), ('digit', 10), ('hungup', 0)], call1 + [(1, 0)] + call2 + [(1, 0)],
  step=100, down=['loop'], params=dict(MS=2, PRE=0), title='Pulse dialling, rotary telephone (500 times faster)')
def secs(*f):                                                      # (second, value, bits): highest bit first -> the 60 bits of a minute
    b = [0] * 60
    for at, v, n in f: b[at:at + n] = [v >> n - 1 - i & 1 for i in range(n)]
    return b
def bcd(v): return v // 100 << 8 | v // 10 % 10 << 4 | v % 10
def tens(b, w=None):                                               # -> A's queue and the reports of one minute
    n = lambda i: sum(x << 7 - k for k, x in enumerate(b[i:i + 8])); at = [1, 10, 20, 30, 40, 50]
    assert not any(b[i] for i in (0, 9, 19, 29, 39, 49, 59))
    return [(i > 1 and b[i + 8], n(i)) for i in at], [('minute', 0)] + [y for i in at for y in [('data', n(i))] + ([w] if w and i == 30 else []) + [('extra', 1)] * (i > 1 and b[i + 8])]
def day(v): return [(22, v // 100, 2), (25, v // 10 % 10, 4), (30, v % 10, 4)]
def wwvb(mi, h, d, y, ut1, dst): return secs((1, mi // 10, 3), (5, mi % 10, 4), (12, h // 10, 2), (15, h % 10, 4), *day(d), (36, 2 if ut1 < 0 else 5, 3), (40, abs(ut1), 4), (45, y // 10, 4), (50, y % 10, 4), (55, y % 4 == 0, 1), (57, 3 * dst, 2))
def jjy(mi, h, d, y, wd): return secs((1, mi // 10, 3), (5, mi % 10, 4), (12, h // 10, 2), (15, h % 10, 4), *day(d), (36, par(bcd(h)), 1), (37, par(bcd(mi)), 1), (41, bcd(y), 8), (50, wd, 3))
ww = [tens(wwvb(mi, 23, 189, 28, -3, 1)) for mi in (57, 58)]        # 7 July 2028, a leap year, summer time
L('wwvb', 'wwvb', 124000, ww[0][1] + ww[1][1], ww[0][0] + ww[1][0], step=500, params=dict(MS=1, PRE=5), title='WWVB time signal (1000 times faster)')
jx = [jjy(mi, 16, 362, 26, 1) for mi in (18, 19, 20)]; assert [b[36:38] for b in jx] == [[1, 0], [1, 1], [1, 1]]       # Monday, 28 December 2026
jx[2][17] ^= 1; jj = [tens(b, ('parity', int(i < 2))) for i, b in enumerate(jx)]
L('jjy', 'wwvb', 186500, [y for j in jj for y in j[1]], [y for j in jj for y in j[0]], step=500, params=dict(MS=1, PRE=5, S=1), title='JJY time signal, the last minute with a wrong bit (1000 times faster)')
def msf(y, mo, d, wd, h, mi, ut1, st, wrong=None):
    a = [0] * 60; b = [0] * 60
    for at, v, n in ((17, bcd(y), 8), (25, bcd(mo), 5), (30, bcd(d), 6), (36, wd, 3), (39, bcd(h), 6), (45, bcd(mi), 7), (52, 0b01111110, 8)): a[at:at + n] = [v >> n - 1 - i & 1 for i in range(n)]
    for i in range(abs(ut1)): b[(9 if ut1 < 0 else 1) + i] = 1
    for i, (lo, hi) in enumerate(((17, 24), (25, 35), (36, 38), (39, 51))): b[54 + i] = 1 ^ sum(a[lo:hi + 1]) & 1
    b[53], b[58] = st
    if wrong: a[wrong] ^= 1
    s = [x for i in range(1, 60) for x in (a[i], b[i])]; w = [sum(x << 7 - k for k, x in enumerate(s[i:i + 8])) for i in range(0, 118, 8)]
    return w, [('minute', 0)] + D(w[:-1] + [w[-1] >> 2]) + [('parity', int(not wrong))]
mm = [msf(26, 10, 25, 0, 1, 59, 2, (1, 1)), msf(26, 10, 25, 0, 1, 0, 2, (1, 0)), msf(26, 10, 25, 0, 1, 1, 2, (0, 0), 33)]     # Sunday, 25 October 2026: the last hour of summer time ends
L('msf', 'msf', 186500, [y for m in mm for y in m[1]], mm[0][0] + mm[1][0] + mm[2][0], step=500, params=dict(MS=1, PRE=5), title='MSF time signal, the last minute with a wrong bit (1000 times faster)')

# ---- tones on the telephone line
cid = [0x04, 0x09] + [ord(c) for c in '12281705P']; cid.append(-sum(cid) & 255)      # 28 December, 17:05, "private"
L('caller-id', 'caller_id', 139000, [('start', 0)] + D(cid) + [('end', 0)], cid[:4] + [62000.0] + cid[4:] + [(1, 0)], step=500, down=['d'], params=dict(SEIZE=2, MARK=18), title='Caller ID, Bell 202 tones, 1200 bit/s (short preamble)')
mwi = [0x82, 6, 0x0B, 1, 0xFF, 0x13, 1, 98]; mwi.append(-sum(mwi) & 255)              # message waiting: lamp on, 98 messages. This message is from ETS 300 778-1, which uses 1300 and 2100 Hz. Its bytes end with a 1 in all three phases
L('caller-id-mwi', 'caller_id', 110000, [('start', 0)] + D(mwi) + [('end', 0)], mwi + [(1, 0)], step=500, down=['d'], params=dict(SEIZE=2, MARK=18), title='Message waiting, a European (ETSI) message sent with Bell 202 tones (short preamble)')
