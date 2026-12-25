# Clocked languages, second group: displays, LEDs, converters, encoders, programming interfaces, audio, computer buses.
# Runs inside languages.py (uses L, D, par, hexes, crc8 from there).
class ClkWires:
    """An independent look at the wires: the level of `data` at each edge of `clk` (edge = 1: rising), as a string of 0 and 1.
    sel = (pin, level): only while that pin has that level. skip: edges before the first bit (the clock wire going to its rest level at the start).
    `want`: the bits computed by the test, not by the program. A dot stands for a bit that means nothing."""
    def __init__(s, clk, edge, data, want, sel=None, skip=0): s.a = clk, edge, data, want, sel, skip
    def __call__(s, b, net):
        import bisect, re
        clk, edge, data, want, sel, skip = s.a
        def level(n):
            e = b.edges(net[n]); t = [x[0] for x in e]; return lambda at: e[max(bisect.bisect_left(t, at) - 1, 0)][1]     # just before the time `at`
        d = level(data); g = level(sel[0]) if sel else None
        got = ''.join(str(d(t)) for t, v in b.edges(net[clk])[1:] if v == edge and (not sel or g(t) == sel[1]))[skip:]
        return None if re.fullmatch(want, got) else f'{data} at the edges of {clk}: {got}, expected {want}'
class ClkBoth:
    def __init__(s, *f): s.f = f
    def __call__(s, b, net): return next((e for e in (f(b, net) for f in s.f) if e), None)
def bits(l, n=8, lsb=0): return ''.join(f'{v:0{n}b}'[::-1 if lsb else 1] for v in l)

spx = ('spi:clk={sck}:mosi={mosi}:miso={miso}:cs={cs}', 'spi=mosi-data:miso-data', tuple(hexes(SA + SB)))
L('spi-mode2', 'spi_cpha0', 60, sp, list(SA) + [(2, 0)], SB, params=dict(HALF=16), title='SPI mode 2', sigrok=(spx[0] + ':cpol=1:cpha=0', *spx[1:]))
L('spi-lsb', 'spi_cpha0', 60, sp, list(SA) + [(2, 0)], SB, params=dict(HALF=16, CPOL=0, LSB=1), title='SPI, least significant bit first', sigrok=(spx[0] + ':bitorder=lsb-first', *spx[1:]))

L('spi-3wire', 'spi_3wire', 90, [('cmd', 0x31), ('wdata', 0x4B), ('end', 0), ('cmd', 0xF2), ('rdata', 0x12), ('rdata', 0xFE), ('rdata', 0x80), ('end', 0)],
  [0x31, 0x4B, (2, 0), 0xF2, 0, 0, 0, (2, 0)], [0x12, 0xFE, 0x80], title='SPI, 3-wire (one data wire)', params=dict(HALF=20),
  sigrok=('spi:clk={sck}:mosi={sdio}:cs={cs}:cpol=1:cpha=1', 'spi=mosi-data', hexes([0x31, 0x4B, 0xF2, 0x12, 0xFE, 0x80])))
dq = [0xBB, 0x01, 0x23, 0x45, 0xFF]; dr = [0xDE, 0xAD, 0x5C, 0x01]
L('spiflash-dual', 'spi_dual', 60, [('cmd', 0xBB)] + D(dq[1:4], 'addr') + [('mode', 0xFF)] + D(dr) + [('end', 0)], dq + [0, 0, 0, 0, (2, 0)], dr + [0x77], title='SPI flash, dual I/O read (0xBB)', params=dict(HALF=20),
  sigrok=('spi:clk={sck}:mosi={io0}:miso={io1}:cs={cs},spiflash:chip=winbond_w25q80dv', 'spiflash', ('Command: 2x I/O read (2READ)', 'Address: 0x012345', 'Dummy byte: 0xff', '2x I/O read (addr 0x012345, 4 bytes): de ad 5c 01')))
dc = [0xBB, 0x01, 0x23, 0x45, 0xAF]; dn = [0x7E, 0x00, 0x81, 0x50]
L('spiflash-dual-continuous', 'spi_dual', 120, [('cmd', 0xBB)] + D(dc[1:4], 'addr') + [('mode', 0xAF)] + D([0x12]) + [('end', 0)] + D(dn[:3], 'addr') + [('mode', 0x50)] + D([0x34]) + [('end', 0), ('cmd', 0xBB)],
  dc + [0, (2, 0)] + dn + [0, (2, 0), 0xBB], [0x12, 0xEE, 0x34, 0xEE], title='SPI flash, dual I/O, continuous read without a command', params=dict(HALF=20))
lc = [(0, 0x2A), (1, 0x00), (1, 0x12), (0, 0x2C), (1, 0xF8), (1, 0x1F)]
L('lcd-9bit', 'lcd_9bit', 60, [(('command', 'data')[s], v) for s, v in lc] + [('end', 0)] + [('command', 0x29), ('end', 0)], lc + [(2, 0), 0x29, (2, 0)], title='9-bit SPI display (ILI9341, ST7735)', params=dict(HALF=15),
  sigrok=('spi:clk={scl}:mosi={sda}:cs={cs}:wordsize=9', 'spi=mosi-data', [f'{s << 8 | v:02X}' for s, v in lc] + ['29']))
ap = [[0xFF, 0x10, 0x20, 0x30], [0xE1, 0x00, 0xFF, 0x80], [0xF0, 0xE5, 0x00, 0x01]]
def apw(l): return [(('bright', 'colour')[i > 0], v) for led in l for i, v in enumerate(led)] + [('end', 0)]
L('apa102', 'apa102', 130, apw(ap) + apw(ap[:1]), sum(ap, []) + [0] + ap[0] + [0], down=['ci', 'di'], title='APA102 / DotStar LED strip', params=dict(HALF=12),
  sigrok=('spi:clk={ci}:mosi={di}', 'spi=mosi-data', hexes([0] * 4 + sum(ap, []) + [0] * 8 + ap[0] + [0] * 4)))
L('ws2801', 'ws2801', 2200, D(rgb) + [('show', 0)] + D(rgb[:3]) + [('show', 0)], rgb[:4] + [700.0] + rgb[4:] + [(1, 0)] + rgb[:3] + [(1, 0)], down=['ck', 'sd'], title='WS2801 LED chain', params=dict(HALF=12),
  sigrok=('spi:clk={ck}:mosi={sd},rgb_led_spi', 'rgb_led_spi', ['#1280ff', '#0055aa', '#1280ff']))
L('shift595', 'shift595', 80, [('latch', 0), ('out', 0xA1), ('in', 0x3C), ('out', 0x0F), ('in', 0xF1), ('latch', 0), ('out', 0x00), ('in', 0x80), ('out', 0xFF), ('in', 0x01), ('latch', 0)],
  [(3, 0), 0xA1, 0x0F, (3, 0), 0x00, 0xFF, (3, 0)], [0x3C, 0xF1, 0x80, 0x01], title='74HC595 / 74HC165 shift register chain', params=dict(HALF=20),
  sigrok=('spi:clk={clk}:mosi={ser}:miso={q}:cs={latch}:cs_polarity=active-high', 'spi=mosi-data:miso-data', hexes([0x3C, 0xA1, 0xF1, 0x0F, 0x80, 0x00, 0x01, 0xFF])))
mx = [(0x0C, 1), (0x0A, 15), (0x0B, 7), (0x09, 0), (0x0F, 0), (1, 0x7E), (8, 0x3B)]
L('max7219', 'max7219', 160, [r for a, v in mx for r in (('addr', a), ('data', v), ('load', 0))], [x for a, v in mx for x in (a, v, (2, 0))], title='MAX7219 LED display driver', params=dict(HALF=15),
  sigrok=('spi:clk={clk}:mosi={din}:cs={load},max7219', 'max7219', ['Shutdown: off', 'Intensity: max', 'Scan limit: 8', 'Decode: 0b00000000', 'Display test: off', 'Digit 1: 7E', 'Digit 8: 3B']))
L('tlc5620', 'tlc5620', 90, [('head', 0b001), ('value', 0xA5), ('head', 0b110), ('value', 0x40), ('update', 0)], [0b00100000, 0xA5, 0b11000000, 0x40, (3, 0)], title='TLC5620 four-channel DAC',
  sigrok=('tlc5620:clk={clk}:data={data}:load={load}:ldac={ldac}', 'tlc5620', ('DAC select: DACA', 'Gain: x2', 'DAC value: 165', 'DAC select: DACD', 'Gain: x1', 'DAC value: 64', 'Falling edge on LDAC', 'Updating voltages: DACA=4.25V DACB=? DACC=? DACD=0.82V')))

rt = [0x59, 0x34, 0x12]
L('ds1302', 'ds1302', 200, [('cmd', 0x8E), ('wdata', 0x00), ('end', 0), ('cmd', 0xBF)] + D(rt, 'rdata') + [('end', 0), ('cmd', 0xC0), ('wdata', 0xA5), ('end', 0)],
  [0x8E, 0x00, (3, 0), 0xBF, 0, 0, 0, (3, 0), 0xC0, 0xA5, (3, 0)], rt, down=['ce', 'sclk', 'io'], title='DS1302 clock chip',
  check=ClkWires('sclk', 1, 'io', bits([0x8E, 0x00, 0xBF] + rt, lsb=1)[:-1] + bits([0xC0, 0xA5], lsb=1), sel=('ce', 1)))    # reading: 8 falling edges per byte, the first one ends the command. So the last bit has no rising edge after it
lj = [0x12, 0x34, 0x56, 0x80, 0x00, 0x01, 0xAB, 0xCD, 0xEF, 0x7F, 0xFF, 0xFE]
L('left-justified', 'left_justified', 110, D(lj[:3], 'left') + D(lj[3:6], 'right') + D(lj[6:9], 'left') + D(lj[9:], 'right'), lj, title='Left-justified audio, 24 bits', params=dict(HALF=12),
  sigrok=('spi:clk={bck}:mosi={sd}:cs={lr}:cs_polarity=active-high:wordsize=32', 'spi=mosi-data', ['12345600', 'ABCDEF00']), check=ClkWires('bck', 1, 'sd', bits(lj[3:6] + [0] + lj[9:] + [0]), sel=('lr', 0)))
to = [0x12, 0x34, 0x80, 0x01, 0x00, 0xFF, 0x7F, 0xFE, 0xCA, 0xFE, 0x55, 0xAA, 0x01, 0x02, 0x03, 0x84]; ti = [v ^ 0x5A for v in to]
L('tdm', 'tdm', 170, [r for f in range(2) for r in [('frame', 0)] + [x for i in range(8 * f, 8 * f + 8) for x in (('out', to[i]), ('in', ti[i]))]] + [('frame', 0)], to, ti, title='TDM audio, 4 channels, both directions', params=dict(HALF=30), step=2,
  sigrok=('tdm_audio:clock={bclk}:frame={fs}:data={out}:bps=16:channels=4:edge=rising', 'tdm_audio', [f'Channel {i % 4 + 1}: {to[2 * i]:02x}{to[2 * i + 1]:02x}' for i in range(8)]))
po = [0x12, 0x34, 0x80, 0x01, 0xFF, 0x7E]; pi = [0xCA, 0xFE, 0x00, 0x01, 0x81, 0x18]
L('pcm-short', 'pcm_short', 450, [x for a, b_ in zip(po, pi) for x in (('out', a), ('in', b_))], po, pi, title='PCM telephone audio, short frame sync', down=['in'],
  sigrok=('tdm_audio:clock={clk}:frame={sync}:data={in}:bps=16:channels=1:edge=falling', 'tdm_audio', ['Channel 1: cafe', 'Channel 2: 0000', 'Channel 1: 0001', 'Channel 2: 0000', 'Channel 1: 8118']), check=ClkWires('clk', 0, 'out', ''.join('.' + bits(po[i:i + 2]) + '.' * 15 for i in (0, 2, 4)), skip=1))
pm = [0x2D, 0xF0, 0x55, 0x81]; pl, pr_ = bits(pm)[::2], '1' + bits(pm)[1::2]     # the very first rising edge comes before the first bit
L('pdm', 'pdm', 60, D(pm, 'lr'), [4], pm, title='PDM microphones, left and right on one wire', params=dict(HALF=25), sigrok=('spi:clk={clk}:miso={dat}', 'spi=miso-data', [f'{int(pr_[:8], 2):02X}', f'{int(pr_[8:16], 2):02X}']), check=ClkWires('clk', 0, 'dat', pl, skip=1))
gm, gs = [0x01, 0xFE, 0x80], [0xC5, 0x7A]
L('gameboy', 'gameboy_link', 3300, [('master', gm[0]), ('slave', gs[0]), ('master', gm[1]), ('slave', gs[1]), ('master', gm[2]), ('slave', 0xFF)], gm, gs, step=20, title='Game Boy link cable',
  sigrok=('spi:clk={sc}:mosi={so}:miso={si}:cpol=1:cpha=1', 'spi=mosi-data:miso-data', hexes([gs[0], gm[0], gs[1], gm[1], 0xFF, gm[2]])))
sf = [0x81, 0x20, 0x00, 0xFF]
L('s88', 's88', 2300, [('start', 0)] + D(sf[:2], 'contacts') + [('start', 0)] + D(sf[2:], 'contacts'), [(2, 0), 0, (2, 0), 0], sf, step=20, title='S88 model railway feedback', check=ClkWires('clk', 0, 'data', bits(sf), skip=1))
xk = [0x1E, 0x9E, 0xE0]
def xt_busy(b, net):
    import bisect
    c = b.edges(net['clk']); e = b.edges(net['dat']); t = [x[0] for x in e]
    ends = [c[i][0] for i in range(1, len(c)) if c[i][1] == 1 and (i + 1 == len(c) or c[i + 1][0] - c[i][0] > 60000)]      # the last rising clock of each byte
    low = [e[bisect.bisect_left(t, x + 30000) - 1][1] == 0 for x in ends]
    return None if len(low) == len(xk) and all(low) else f'the computer does not hold the data wire low after a byte: {low}'
def xt(name, ibm, title): L(name, 'xt_keyboard', 3500, D(xk, 'key'), xk[:2], [0], params=dict(IBM=ibm), step=20, rise=dict(clk=1000, dat=1000), bdelay=(2, [0, 0], [xk[2]]), title=title,
    check=ClkBoth(ClkWires('clk', 0, 'dat', ''.join('01'[1 - ibm:] + bits([v], lsb=1) for v in xk)), xt_busy))
xt('xt-keyboard', 1, 'IBM PC/XT keyboard'); xt('xt-keyboard-9', 0, 'XT keyboard, copies with 9 clocks')
tc = [0xB, 1, 2, 3, 4, 5, 6, 7, 8, 0xD, 9, 9, 0xF]; lr = 0
for v in tc: lr ^= v
tc.append(lr); tw = '0' * 20 + ''.join(bits([v], 4, 1) + str(par(v, 1)) for v in tc) + '0' * 22
L('track2', 'track2', 13000, D([v << 4 for v in tc[:-1]], 'char') + [('check', lr << 4), ('end', 0)], tc, step=100, params=dict(RATE=10000), title='Magnetic card reader, track 2', check=ClkWires('strobe', 0, 'data', ''.join('10'[int(c)] for c in tw)))

def crcbits(b, poly, n, init=0):
    """remainder of the bit string b, polynomial without its highest term, as a string of n bits, inverted"""
    c = init
    for x in b: c = (c << 1 & (1 << n) - 1) ^ (poly if (c >> n - 1 & 1) != int(x) else 0)
    return f'{c ^ (1 << n) - 1:0{n}b}'
def biss(pos, ne, nw, cds, cdm):
    """19-bit position -> records, B's queue, bits on SLO at the falling edges of MA, after the start bit"""
    p = f'{pos:019b}{ne}{nw}'; c = crcbits(p, 0x03, 6)
    return ([('cds', cds), ('data', int(p[:8], 2)), ('data', int(p[8:16], 2)), ('rest', int(p[16:], 2)), ('crc', 1), ('cdm', cdm)], [cds << 7, int(p[:8], 2), int(p[8:16], 2), int(p[16:], 2) << 3], str(cds) + p + c)
b1, b2 = biss(0x5A3C1, 1, 1, 0, 0), biss(0x00001, 0, 1, 1, 1)
# the second position comes late on purpose: the encoder is still busy and the master has to go on with the clock
L('biss-c', 'biss_c', 180, b1[0] + b2[0], [(0, 0), (1, 0)], b1[1], bdelay=(6, b2[1], []), title='BiSS-C position encoder', check=ClkWires('ma', 0, 'slo', '110*1' + b1[2] + '110*1' + b2[2] + '0'))
def endat(mode, fl, pos, n=25):
    """fl: string of error bits. -> records, B's queue, the bits after the start bit"""
    p = f'{pos:0{n}b}'[::-1]; c = crcbits(fl + p, 0x0B, 5, 31); by = [int(p[i:i + 8][::-1], 2) for i in range(0, 24, 8)]
    return [('mode', mode), ('flags', int(fl, 2))] + D(by, 'pos') + [('rest', int(p[24]) << 7), ('crc', 1)], [int(fl, 2) << 8 - len(fl)] + by + [int(p[24])], fl + p + c
e1, e2 = endat(0x07, '0', 0x1234567), endat(0x38, '01', 0x0ABCDEF)
L('endat', 'endat', 190, e1[0] + e2[0], [0x07 << 2, 0x38 << 2], e1[1], bdelay=(7, e2[1], []), down=['dat'], title='EnDat 2.1 / 2.2 position encoder', check=ClkWires('clk', 0, 'dat', f'..{0x07:06b}..0*1' + e1[2] + f'..{0x38:06b}..0*1' + e2[2]))

L('c2', 'c2', 200, [('reset', 0), ('address', 0x02), ('wdata', 0x04), ('address', 0x00), ('rdata', 0x28), ('status', 0x85)], [(1, 0), 3, 0x02, 1, 0x04, 3, 0x00, 0, 2], [0, 0x28, 0x85], title='Silicon Labs C2 programming port',
  check=ClkWires('ck', 1, 'd', '.' + '.11' + bits([2], lsb=1) + '..1000' + bits([4], lsb=1) + '0*1.' + '.11' + bits([0], lsb=1) + '..00000*1' + bits([0x28], lsb=1) + '..01' + bits([0x85], lsb=1) + '.'))
def ic(c): return bits([c], 6, 1)
def iw(v): return '0' + bits([v], 14, 1) + '0'
L('pic-icsp', 'pic_icsp', 160, [('cmd', 0), ('wlow', 0xFF), ('whigh', 0x3F << 2), ('cmd', 6 << 2), ('cmd', 2 << 2), ('wlow', 0xA5), ('whigh', 0x21 << 2), ('cmd', 8 << 2), ('cmd', 4 << 2), ('rlow', 0xA5), ('rhigh', 0x21 << 2)],
  [0, 0xFF, 0x3F, 6, 2, 0xA5, 0x21, 8, 30.0, 4], [0xA5, 0x21], down=['pgc', 'pgd'], title='PIC in-circuit programming (ICSP)', check=ClkWires('pgc', 0, 'pgd', ic(0) + iw(0x3FFF) + ic(6) + ic(2) + iw(0x21A5) + ic(8) + ic(4) + iw(0x21A5)))
av = [[0xAC, 0x53, 0, 0], [0x30, 0, 0, 0], [0x30, 0, 1, 0], [0x30, 0, 2, 0]]; ag = [0, 0x1E, 0x94, 0x06]      # the signature of an ATmega168
ar_ = [x for i, (c, g) in enumerate(zip(av, ag)) for x in (av[i - 1][3] if i else 0xFF, c[0], c[1], g if i else c[2])]
L('avr-isp', 'avr_isp', 420, [('start', 0)] + [r for i, c in enumerate(av) for r in D(c[:3], 'cmd') + [('echo', c[1]), ('cmd', c[3]), ('answer', ar_[4 * i + 3])]] + [('end', 0)], [0, 20.0] + sum(av, []) + [(2, 0)], ar_, title='AVR in-system programming (ISP)',
  sigrok=('spi:clk={sck}:mosi={mosi}:miso={miso}:cs={reset},avr_isp', 'avr_isp', ['Programming enable', 'Vendor code: 0x1e (Atmel)', 'Part family / memory size: 0x94', 'Part number: 0x06', 'Device: Atmel ATmega168']))
sb = [0xAF, 0x05, 0x5A, 0xC3]; so = [0x96, 0x3C]; sq = [int('0' + '0'.join(f'{v >> s & 15:04b}'), 2) for v in so for s in (4, 0)]
L('spy-bi-wire', 'sbw', 60, [('in', sb[0]), ('in', sb[1]), ('tdo', so[0]), ('in', sb[2]), ('in', sb[3]), ('tdo', so[1])], sb, sq, title='Spy-Bi-Wire (MSP430)', params=dict(HALF=24),
  check=ClkWires('tck', 0, 'tdio', '1' + ''.join(bits(sb)[2 * i:2 * i + 2] + '.' for i in range(16))))
L('avr-pdi', 'avr_pdi', 200, [('host', 0xC2), ('host', 0x02), ('host', 0x80), ('target', 0x04), ('host', 0xC1), ('host', 0x59)], [0xC2, 0x02, 0x80], [], bdelay=(3, [0x04], [30.0, 0xC1, 0x59]), alias=dict(target='host'),
  title='AVR PDI (XMEGA programming)', sigrok=('avr_pdi:reset={clk}:data={dat}', 'avr_pdi=cmd-data:parity-err:stop-err', ['STCS ctrl 0x02', 'LDCS status 0x04', 'STCS reset 0x59']))
L('avr-pdi-break', 'avr_pdi', 120, [('host', 0), ('break', 0), ('host', 0xE0), ('host', 0xFF)], [(1, 0), 0xE0, 0xFF], title='AVR PDI with a BREAK',       # sigrok's decoder stops with an error at every BREAK (it compares a number with the text '0')
  check=ClkWires('clk', 1, 'dat', '1*0{12}1+0' + bits([0xE0], lsb=1) + '11' + '1+0' + bits([0xFF], lsb=1) + '01+'))
def crc31(b, status=0):
    c = int(f'{status & 15:08b}'[::-1], 2)                     # starts with the low half of the status byte, reversed
    for v in b:
        c ^= v
        for _ in range(8): c = (c << 1 ^ (0x31 if c & 0x80 else 0)) & 255
    return int(f'{c:08b}'[::-1], 2)
assert crc31([0x05, 0x09, 0x31]) == 0x1A and crc31([0x07, 0x01], 1) == 0x3D        # the two examples in Sensirion's note about the check byte
s1 = [0x09, 0x31, 0x1A]; s2_ = [0x01, 0x3D]
L('sht1x', 'sht1x', 420, [('cmd', 0x05), ('ready', 0)] + D(s1) + [('cmd', 0x06), ('wdata', 0x01), ('cmd', 0x07)] + D(s2_) + [('cmd', 0x1E)], [0x05, 0, 0, 0xFF, 0x06, 0x01, 0x07, 0, 0xFF, 0x1E], [],
  bdelay=(1, s1 + s2_, []), rise=dict(data=200), title='Sensirion SHT1x humidity sensor',
  check=ClkWires('sck', 1, 'data', '10' + bits([5]) + '0' + ''.join(bits([v]) + a for v, a in zip(s1, '001')) + '10' + bits([6]) + '0' + bits([1]) + '0' + '10' + bits([7]) + '0' + ''.join(bits([v]) + a for v, a in zip(s2_, '01')) + '10' + bits([0x1E]) + '0'))
IA = 'i2c=start:repeat-start:stop:ack:nack:address-read:address-write:data-read:data-write'
# 10-bit addresses: 11110xx + read/write, then the low 8 bits; a read repeats the start and the first byte. https://www.nxp.com/docs/en/user-guide/UM10204.pdf (3.1.11)
# the pauses: i2c.bn leaves only half a clock between a stop and the next start, and a chip in the middle is slower than that: it loses the stop
L('i2c-10bit', 'i2c', 1100, [('addr', 0xF4), ('reg', 0xA5), ('data', 0x11), ('data', 0x22), ('end', 0), ('addr', 0xF4), ('reg', 0xA5), ('addr', 0xF5), ('rdata', 0x77), ('rdata', 0x3C), ('end', 0),
   ('addr', 0xF4), ('reg', 0xA6), ('nack', 1), ('end', 0)],
  [0xF4, 0xA5, 0x11, 0x22, (2, 0), 250.0, 0xF4, 0xA5, (3, 0xFF), 0xF5, 0, 0xFF, (2, 0), 250.0, 0xF4, 0xA6, (2, 0)], [0x77, 0x3C], rules={1: [('allow', 'addr', 0xF4, 0xFE), ('allow', 'reg', 0xA5)]}, rise=dict(sda=300, scl=300), title='I2C with 10-bit addresses',
  sigrok=('i2c:scl={scl}:sda={sda}', IA, ['Start', 'Write', 'Address write: 7A', 'ACK', 'Data write: A5', 'ACK', 'Data write: 11', 'ACK', 'Data write: 22', 'ACK', 'Stop',
    'Start', 'Write', 'Address write: 7A', 'ACK', 'Data write: A5', 'ACK', 'Start repeat', 'Read', 'Address read: 7A', 'ACK', 'Data read: 77', 'ACK', 'Data read: 3C', 'NACK', 'Stop', 'Start', 'Write', 'Address write: 7A', 'ACK', 'Data write: A6', 'NACK', 'Stop']))
ee = [0x55, 0xAA, 0x0F]
L('eeprom-24xx', 'eeprom_i2c', 700, [('control', 0xA0), ('addr', 0x12), ('addr', 0x34)] + D(ee) + [('end', 0)] + [('control', 0xA0), ('busy', 0), ('end', 0)] * 2 + [('control', 0xA0), ('addr', 0x12), ('addr', 0x34), ('control', 0xA1)] + D(ee, 'rdata') + [('end', 0)],
  [0xA0, 0x12, 0x34] + ee + [(2, 0)] + [0xA0, (2, 0)] * 2 + [0xA0, 0x12, 0x34, (3, 0xFF), 0xA1, 0, 0, 0xFF, (2, 0)], [0, 0xFF, 0xFF, 0, 0] + ee, rise=dict(sda=300, scl=300), title='I2C memory with 16-bit address (24C32 to 24C512)',
  sigrok=('i2c:scl={scl}:sda={sda},eeprom24xx:chip=onsemi_cat24c256', 'eeprom24xx', ('Page write (addr=1234, 3 bytes): 55 AA 0F', 'Warning: No reply from slave!', 'Sequential random read (addr=1234, 3 bytes): 55 AA 0F')))
cw = [('device', 0x42), ('register', 0x12), ('value', 0x80), ('end', 0), ('device', 0x42), ('register', 0x0A), ('end', 0), ('device', 0x43), ('rvalue', 0x76), ('end', 0)]
def sccb(name, ninth, title): L(name, 'sccb', 1400, cw, [0x42, 0x12, 0x80, (2, 0), 0x42, 0x0A, (2, 0), 0x43, (2, 0)], [0x76], params=dict(NINTH=ninth), rise=dict(siod=1000), step=20, title=title,
  sigrok=('i2c:scl={sioc}:sda={siod}', IA, [x.replace('?', 'N' * ninth + 'ACK') for x in ('Start', 'Write', 'Address write: 21', '?', 'Data write: 12', '?', 'Data write: 80', '?', 'Stop',
    'Start', 'Write', 'Address write: 21', '?', 'Data write: 0A', '?', 'Stop', 'Start', 'Read', 'Address read: 21', '?', 'Data read: 76', 'NACK', 'Stop')]))
sccb('sccb', 0, 'SCCB camera control'); sccb('sccb-no-ack', 1, 'SCCB, a camera that never pulls the 9th bit low')
L('iec', 'iec', 21000, D([0x28, 0xF0], 'command') + D([0x24, 0x80], 'data') + [('eoi', 0), ('data', 0x01)] + D([0x3F, 0x48, 0x60], 'command') + D([0x41, 0xFE], 'tdata') + [('eoi', 0), ('tdata', 0x0D)] + D([0x5F], 'command'),
  [(3, 0), 0x28, 0xF0, (2, 0), 0x24, 0x80, (1, 0x01), (3, 0), 0x3F, 0x48, 0x60, (2, 0), (3, 0), 0x5F, (2, 0)], [0x41, 0xFE, (1, 0x0D)], step=100, rise=dict(atn=1000, clk=1000, data=1000), title='Commodore serial bus (C64, 1541)',
  sigrok=('iec:data={data}:clk={clk}:atn={atn}', 'iec', '28|L8| |F0|O0| |24|$| |80| | |01| |EOI|3F|UNL| |48|T8| |60|R0| |41|A| |FE| | |0D|CR|EOI|5F|UNT| '.split('|')))
pq, pa = [0x01, 0x42, 0, 0, 0], [0xFF, 0x41, 0x5A, 0xF7, 0xBF]
L('playstation', 'playstation', 700, [x for a, b_ in zip(pq, pa) for x in (('cmd', a), ('dat', b_))] + [('end', 0), ('cmd', 0x01), ('dat', 0xFF), ('end', 0)], pq + [250.0, 0x01], pa[:-1] + [(1, pa[-1]), (1, 0xFF)], step=10, rise=dict(dat=200, ack=200), title='PlayStation controller',
  sigrok=('spi:clk={clk}:mosi={cmd}:miso={dat}:cpol=1:cpha=1:bitorder=lsb-first', 'spi=mosi-data:miso-data', hexes([v for a, b_ in zip(pq + [1], pa + [0xFF]) for v in (b_, a)])))
