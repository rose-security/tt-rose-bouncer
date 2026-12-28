# Debug and programming ports, old keyboards, and other links where two sides share a wire or take turns as clock.
# Runs inside languages.py (uses L, D, par, hexes from there).
bc = lambda c, w=(), ack=0, r=(): [('cmd', c)] + D(w, 'wdata') + [('ack', 1)] * ack + D(r, 'rdata')
L('bdm', 'bdm', 3000, [('sync', 7), ('synclow', 2)] + bc(0xE4, (), 0, [0xC8]) + bc(0xC4, [0xB2]) + bc(0x90) + bc(0xD5, (), 1) + bc(0xC0, [0x18, 0x06, 0x3A], 1) + bc(0xE0, [0x18, 0x02], 1, [0x2C]) + bc(0xE1, [0x00, 0xB1], 0, [0x8A, 0x01])
    + bc(0xC1, [0xFE, 0x70, 0x0D], 0, [0x89]) + bc(0x48, [0x5D], 1) + bc(0x4C, [0x12, 0x34], 1) + bc(0x4B, [0xF0, 0x1E], 1) + bc(0x51, [0x7F], 0, [0xD8]) + bc(0x71, (), 0, [0x8C, 0x47]) + bc(0x10, (), 1) + bc(0x18) + bc(0x6B, (), 1, [0xC1, 0x4E]) + bc(0x6C, (), 1, [0x00, 0x80])
    + bc(0xC2, [0xF0, 0xA6]) + bc(0xE2, (), 0, [0xF0, 0xA6]) + bc(0xE8, (), 0, [0x88, 0x35]) + bc(0xC4) + [('abort', 0)] + bc(0xD6) + bc(0x68, (), 0, [0x97]) + bc(0x70, (), 0, [0x0B]) + bc(0x08),
  [(1, 0), 0xE4, 0xC4, 0xB2, 0x90, 0xD5, 0xC0, 0x18, 0x06, 0x3A, 0xE0, 0x18, 0x02, 0xE1, 0x00, 0xB1, 0xC1, 0xFE, 0x70, 0x0D, 0x48, 0x5D, 0x4C, 0x12, 0x34, 0x4B, 0xF0, 0x1E, 0x51, 0x7F, 0x71, 0x10, 0x18, 0x6B, 0x6C, 0xC2, 0xF0, 0xA6, 0xE2, 0xE8, 0xC4],
  [0xC8, 0x2C, 0x8A, 0x01, 0x89, 0xD8, 0x8C, 0x47, 0xC1, 0x4E, 0x00, 0x80, 0xF0, 0xA6, 0x88, 0x35], bdelay=(68, [0x97, 0x0B], [200.0, 0xD6, 0x68, 0x70, 0x08]), norm=dict(synclow=(64, 0)), rise=dict(bkgd=100), title='HCS08 background debug mode (BDM)')

tk = [0xFF, 0x88, 0xD8, 0xCD, 0x45, 0xAB, 0x89, 0x12]           # the key that opens the memory for programming
def tpi(*m): return [x for i, w, r in m for x in [('instr', i)] + D(w, 'wdata') + D(r, 'rdata')]
def tpi_chars(l, bad=()):
    """sigrok knows the big brother, PDI. The characters are the same. A BREAK stops that decoder with an error, so it has its own setup"""
    return ('avr_pdi:reset={clk}:data={dat}', 'avr_pdi=start-bit:data-bit:parity-ok:parity-err:stop-ok:stop-err', [x for k, v in enumerate(l) for x in ('Start bit', f'Data: {v:02x}', 'Parity error' if k in bad else 'Parity OK', 'Stop bit')])
tm = tpi((0x8F, [], [0x80]), (0xC2, [0x03], []), (0xE0, tk, []), (0x80, [], [0x02]), (0x68, [0xC0], []), (0x69, [0x3F], []), (0x24, [], [0x1E]), (0x24, [], [0x90]), (0x24, [], [0x03]), (0xF3, [0x1D], []), (0x64, [0xA9], []), (0x72, [], [0x80]))
L('tpi', 'tpi', 1700, tm, [v for t, v in tm if t != 'rdata'], [v for t, v in tm if t == 'rdata'], rise=dict(dat=300), title='AVR Tiny Programming Interface (TPI)', sigrok=tpi_chars([v for _, v in tm]))
tg = tpi((0x24, [], [0x1E]), *[y for n in (1, 2, 3, 4, 5, 6, 7, 0) for y in ((0xC2, [n], []), (0x82, [], [n]))])
L('tpi-guard', 'tpi', 1500, tg, [v for t, v in tg if t != 'rdata'], [v for t, v in tg if t == 'rdata'], rise=dict(dat=300), title='AVR TPI, every guard time that the programmer can set', sigrok=tpi_chars([v for _, v in tg]))
L('tpi-break', 'tpi', 90, tpi((0xE0, [0xFF], [])) + [('wdata', 0), ('break', 0)] + tpi((0xC2, [0x07], [])), [0xE0, 0xFF, (1, 0), 0xC2, 0x07], rise=dict(dat=300), title='AVR TPI, a BREAK ends a message')
L('tpi-parity', 'tpi', 40, [('instr', 0xC2), ('parity', 0)], [0xC2], params=dict(ODD=1), pparams=dict(ODD=0), mute={0: ['parity']}, rise=dict(dat=300), title='AVR TPI, wrong parity from the programmer', sigrok=tpi_chars([0xC2], [0]))          # A has a different program, so only the others see the mistake
L('tpi-parity-chip', 'tpi', 110, tpi((0xC2, [0x07], []), (0x80, [], [0xC2])) + [('parity', 1)] + tpi((0xC2, [0x06], [])), [0xC2, 0x07, 0x80, 0xC2, 0x06], [0xC2], pparams=dict(ODD=2), mute={1: ['parity'], 2: ['parity'], 3: ['parity']}, rise=dict(dat=300), title='AVR TPI, guard time set to 0, wrong parity from the chip', sigrok=tpi_chars([0xC2, 0x07, 0x80, 0xC2, 0xC2, 0x06], [3]))

def updi(*m):
    """messages as lists: instruction, then ('a', bytes) address, ('w', bytes) data from A, ('r', bytes) data from the chip, 'k' = ACK -> records, A's queue, B's queue"""
    t = dict(a='addr', w='wdata', r='rdata'); w, a, b = [], [], []
    for x in m:
        if x == 'BREAK': w.append(('break', 0)); a.append((1, 0)); continue
        w.append(('instr', x[0])); a.append(x[0])
        for y in x[1:]:
            if y == 'k': w.append(('ack', 0x40)); continue
            w += D(y[1], t[y[0]]); (b if y[0] == 'r' else a).extend(y[1])
    return w, a, b
def updi_uart(w, baud, par='even'):
    """every character on the wire: a SYNCH (55) before each instruction. A BREAK is a character 00"""
    return (f'uart:rx={{d}}:baudrate={baud}:parity={par}:stop_bits=2.0', 'uart=rx-data', hexes([y for t, v in w for y in ([0x55, v] if t == 'instr' else [v])]))
nk = list(b'NVMProg '[::-1]); si = list(b'tinyAVR P:0D:1-3')
u1 = updi('BREAK', 'BREAK', [0x80, ('r', [0x30])], [0xC3, ('w', [0x08])], [0xC2, ('w', [0x03])], [0xE0, ('w', nk)], [0xE5, ('r', si)], [0xE4, ('r', si[:8])], [0xE6, ('r', si + [v ^ 0x5B for v in si])], [0x04, ('a', [0x00, 0x11]), ('r', [0x1E])],
  [0x05, ('a', [0x01, 0x11]), ('r', [0x92, 0x21])], [0x00, ('a', [0x3A]), ('r', [0x55])], [0x44, ('a', [0x00, 0x10]), 'k', ('w', [0x1D]), 'k'], [0x49, ('a', [0x06, 0x40, 0x81]), 'k', ('w', [0xC4, 0x01]), 'k'], [0x68, ('a', [0xB1]), 'k'], [0x6A, ('a', [0x02, 0xC1, 0x80]), 'k'],
  [0x69, ('a', [0x00, 0x8C]), 'k'], [0xA0, ('w', [0x03])], [0x64, ('w', [0x55]), 'k', ('w', [0x00]), 'k', ('w', [0xFE]), 'k', ('w', [0x2C]), 'k'], [0x65, ('w', [0x0C, 0x94]), 'k'], [0xA0, ('w', [0x01])], [0x25, ('r', [0x34, 0x00, 0x0C, 0xFF])], [0x20, ('r', [0x7A])])
L('updi', 'updi', 22000, *u1, step=20, rise=dict(d=300), title='UPDI (AVR programming and debug port)', sigrok=updi_uart(u1[0], 115200))
u2 = updi([0xC2, ('w', [0x06])], [0xA0, ('w', [0x06])], [0x24, ('r', [0x40, 0x07, 0x81, 0xD5, 0x00, 0xFF, 0x13])], [0x81, ('r', [0x0B])], [0xA0, ('w', [0x00])], [0x64, ('w', [0x4F]), 'k'], [0xA0, ('w', [0x19])], [0x65, *[y for i in range(26) for y in (('w', [i * 7, 255 - i]), 'k')]],
  [0xA0, ('w', [0xFF])], [0x24, ('r', [(i * 29 + 7) & 255 for i in range(256)])], [0x80, ('r', [0x10])])
L('updi-block', 'updi', 6800, *u2, params=dict(BAUD=900000), pparams=dict(BAUD=700000), rise=dict(d=100), title='UPDI at 900 kbaud, blocks, the other chips measure the speed (a real chip needs its UPDI clock set to 16 MHz before, at a lower speed)', sigrok=updi_uart(u2[0], 900000))
u3 = updi([0x80, ('r', [0x30])], [0x68, ('a', [0xB1]), 'k'], *[y for n in (1, 2, 3, 4, 5, 6) for y in ([0xC2, ('w', [n])], [0x8B, ('r', [n ^ 0x82])], [0x40, ('a', [0x3A + n]), 'k', ('w', [0x95 ^ n]), 'k'])], 'BREAK', [0x80, ('r', [0x32])], [0xC2, ('w', [0])], [0x80, ('r', [0x34])])
L('updi-guard', 'updi', 11500, *u3, params=dict(BAUD=225000), step=10, rise=dict(d=100), title='UPDI at 225 kbaud, every guard time that the programmer can set', sigrok=updi_uart(u3[0], 225000))
L('updi-parity', 'updi', 600, [('instr', 0x80), ('error', 0)], [0x80], params=dict(ODD=1), pparams=dict(ODD=0), mute={0: ['error']}, rise=dict(d=300), title='UPDI, wrong parity from the programmer', sigrok=('uart:rx={d}:baudrate=115200:parity=even:stop_bits=2.0', 'uart=rx-data:rx-parity-err', ['55', '80', 'Parity error']))        # A has a different program, so only the others see the mistake
L('updi-parity-chip', 'updi', 3000, [('instr', 0x80), ('rdata', 0xC2), ('error', 0), ('instr', 0xC3), ('wdata', 0x07)], [0x80, 0xC3, 0x07], [0xC2], pparams=dict(ODD=2), mute={1: ['error'], 2: ['error'], 3: ['error']}, rise=dict(d=300), title='UPDI, wrong parity from the chip', sigrok=('uart:rx={d}:baudrate=115200:parity=even:stop_bits=2.0', 'uart=rx-data:rx-parity-err', ['55', '80', 'C2', 'Parity error', '55', 'C3', '07']))

dg = [0x3E, 0x00, 0xFF, 0x81, 0x55, 0x0C, 0x94, 0x01]; dbt = round(int(_o.environ.get('MHZ', 60)) * 2e6 / 75000); dbk = [('break', 0), ('speed', dbt >> 8), ('speedlow', round((dbt & 255) / 64))]      # two bits, measured with the clock of our chip
L('debugwire', 'debugwire', 9800, [('host', 0)] + dbk + D([0xF3], 'host') + D([0x95, 0x0F], 'chip') + D([0xF0], 'host') + D([0x12, 0x35], 'chip') + D([0x66, 0xD0, 0x00, 0x00, 0xD1, 0x00, 0x08, 0xC2, 0x01, 0x20], 'host') + D(dg, 'chip')
    + D([0x60, 0xD0, 0x03, 0x47, 0x30], 'host') + [('chip', 0)] + dbk + D([0x07], 'host') + [('chip', 0)] + dbk,
  [(1, 0), 900.0, 0xF3, 700.0, 0xF0, 700.0, 0x66, 0xD0, 0x00, 0x00, 0xD1, 0x00, 0x08, 0xC2, 0x01, 0x20, 2900.0, 0x60, 0xD0, 0x03, 0x47, 0x30, 1700.0, 0x07], [2, 0x95, 0x0F, 2, 0x12, 0x35, 8] + dg + [(1, 0), (1, 0)],
  params=dict(BAUD=60000), pparams=dict(BAUD=75000), alias=dict(chip='host'), norm=dict(speedlow=(64, 0)), rise=dict(d=300), title='debugWIRE (AVR at 9.6 MHz), the debugger measures the speed',
  sigrok=('uart:rx={d}:baudrate=75000', 'uart=rx-data', hexes([0x00, 0x55, 0xF3, 0x95, 0x0F, 0xF0, 0x12, 0x35, 0x66, 0xD0, 0x00, 0x00, 0xD1, 0x00, 0x08, 0xC2, 0x01, 0x20] + dg + [0x60, 0xD0, 0x03, 0x47, 0x30, 0x00, 0x55, 0x07, 0x00, 0x55])))

kc = [(0, 0x35), (1, 0x35), (0, 0x00), (1, 0x7D), (0, 0x46)]
def keys(l): return [(('down', 'up')[s], v) for s, v in l]
L('amiga-kbd', 'amiga_kbd', 4500, keys(kc), kc, [0] * 5, step=50, rise=dict(kclk=500, kdat=500), title='Amiga keyboard',
  sigrok=('spi:clk={kclk}:mosi={kdat}:cpol=1:cpha=1', 'spi=mosi-data', hexes([(v << 1 | s) ^ 0xFF for s, v in kc])))      # turned round by one bit and inverted
L('amiga-kbd-lost', 'amiga_kbd', 6500, keys(kc[:1]) + [('lost', 0)] * 2 + keys([(1, 0x79)] + kc[:1]), kc[:1] + [2900.0, (1, 0x79)] + kc[:1], [], bdelay=(3, [0, 0, 0], []), params=dict(WAIT=1000), step=50, rise=dict(kclk=500, kdat=500),
  title='Amiga keyboard, the computer does not answer (it waits 1 ms, not 143 ms)')      # no sigrok: the single bits in between shift its bytes

L('mac-kbd', 'mac_kbd', 29500, [r for c, v in ((0x16, 0x0B), (0x10, 0x7B), (0x14, 0xE5), (0x36, 0x7D)) for r in (('command', c), ('answer', v))], [0x16, 0x10, 0x14, 0x36], [0x0B, 0x7B, 0xE5, 0x7D], step=100, rise=dict(clk=1000, dat=1000), title='Macintosh keyboard M0110', sigrok=('spi:clk={clk}:mosi={dat}:cpol=1:cpha=1', 'spi=mosi-data', hexes([0x16, 0x0B, 0x10, 0x7B, 0x14, 0xE5, 0x36, 0x7D])))

def tisum(m, c, d): return [m, c, len(d), 0] + d + ([sum(d) & 255, sum(d) >> 8] if d else [])
t1, t2, t3 = tisum(0x06, 0x68, []), tisum(0x06, 0x36, [0x01]), tisum(0x06, 0x15, [0xF7, 0x2C, 0xE1]); assert t2 == [0x06, 0x36, 1, 0, 1, 1, 0]      # the example in ti86prot.txt
tk1, tk2 = tisum(0x86, 0x56, []), tisum(0x86, 0x09, [])
def end1(l): return l[:-1] + [(1, l[-1])]
L('tilink', 'tilink', 27000, D(t1, 'left') + D(tk1 + tk2, 'right') + D(t3, 'left') + D(tk1, 'right') + D(t2, 'left') + D(tk1, 'right'), t1 + [8000.0] + t3 + [8500.0] + t2, end1(tk1 + tk2) + end1(tk1) + end1(tk1),
  alias=dict(right='left'), step=50, rise=dict(red=1000, white=1000), title='TI calculator link')

def maple(f, p=''): return [(p + t, v) for t, v in zip(('size', 'from', 'to', 'cmd'), f)] + D(f[4:], p + 'data')
def maple_ann(f):
    x = 0
    for v in f: x ^= v
    return ['Start pattern'] + [f'{n}: {v:02X}' for n, v in zip(['Size', 'SrcAP', 'DstAP', 'Cmd'] + ['Data'] * 99, f)] + [f'Cksum: {x:02X}', 'End pattern']
mq1, mr1 = [0x01, 0x00, 0x20, 0x09, 0x00, 0x00, 0x00, 0x01], [0x03, 0x20, 0x00, 0x08, 0x00, 0x00, 0x00, 0x01, 0xFB, 0xFF, 0x12, 0xC4, 0x80, 0x7F, 0x55, 0x0D]      # read the buttons
mq2, mr2 = [0x00, 0x00, 0x20, 0x03], [0x00, 0x20, 0x00, 0x07]                                                                # reset: no data, neither in the answer
mq3 = [0x00, 0x40, 0x61, 0x01]                                                                                                # nobody there
L('maple', 'maple', 4500, maple(mq1) + maple(mr1, 'r') + maple(mq2) + maple(mr2, 'r') + maple(mq3) + [('none', 0)] + maple(mq1) + [('none', 0)], mq1 + mq2 + mq3 + [2500.0] + mq1, mr1 + mr2, title='Maple bus (Dreamcast controllers)', step=2, rise=dict(a=100, b=100),
  sigrok=('maple_bus:sdcka={a}:sdckb={b}', 'maple_bus=start:end:size:source:dest:command:data:checksum:frame-error:checksum-error:size-error', sum(map(maple_ann, (mq1, mr1, mq2, mr2, mq3, mq1)), [])))
L('maple-sum', 'maple', 200, maple(mq2) + [('wrong', 0)] + maple(mr2, 'r') + [('rwrong', 0)], mq2, mr2, params=dict(BAD=0x5A000000), pparams=dict(BAD=0), mute={0: ['wrong'], 1: ['rwrong'], 2: ['rwrong'], 3: ['rwrong']}, title='Maple bus, one side computes wrong checksums', step=2, rise=dict(a=100, b=100),      # A finds B's right sum wrong, the others A's
  sigrok=('maple_bus:sdcka={a}:sdckb={b}', 'maple_bus=start:end:size:source:dest:command:data:checksum:frame-error:checksum-error:size-error', maple_ann(mq2)[:5] + ['Cksum error', f'Cksum: {0x23 ^ 0x5A:02X}', 'End pattern'] + maple_ann(mr2)))

atr = [0xA2, 0x13, 0x10, 0x91]
def card(*m): return [x for c, d in m for x in list(zip(('control', 'address', 'value'), c)) + (D(d, 'data') if d else [('done', 0)])]
ca = [([0x30, 0xFA, 0x00], [0x81, 0x15, 0xFF, 0x2C, 0x00, 0x3E]), ([0x31, 0x00, 0x00], [0x07, 0x00, 0x00, 0x00]), ([0x39, 0x00, 0x03], None), ([0x33, 0x01, 0xC5], None), ([0x34, 0x00, 0x00], [0xF0, 0xFF, 0xFE, 0x7D]), ([0x30, 0xFF, 0x00], [0x9A])]
cb = atr + [x for c, d in ca for x in d or [0] * (c[0] != 0x33)]
L('sle4442', 'sle4442', 18500, D(atr, 'answer') + card(*ca), [(2, 0)] + sum((c for c, _ in ca), []), cb, step=100, down=['rst', 'clk'], rise=dict(io=1000), params=dict(KHZ=48), title='SLE4442 memory card')

def ac_items(f): return [f[0] >> 8, f[0] & 255] + [x for s in f[1:] for x in (s >> 12, s >> 4 & 255, (s & 15) << 4)]
def ac_recs(o, i):
    r = []
    for k, (a, b_) in enumerate(zip(ac_items(o), ac_items(i))):
        t = 'tag' if k < 2 else ('reg', 'data', 'sound', 'sound')[(k - 2) // 3]; sh = 4 if k > 1 and k % 3 == 1 else 0
        r += [('o' + t, a >> sh)] * (o[0] >> 15) + [('i' + t, b_ >> sh)] * (i[0] & 0x7800 > 0)
    return r
# A and B do not report what they send themselves: their hosts have enough to do
aco = [[0xF800, 0x02000, 0x0A1B0, 0x12345, 0xFEDC8], [0xD801, 0xA6000, 0x00000, 0x00001, 0x80000], [0x9800, 0x00000, 0x00000, 0x7FFFF, 0xC3A59]]      # write register 02, read register 26, only sound
aci = [[0x9800, 0x00000, 0x00000, 0x2C481, 0x80F07], [0x8000, 0, 0, 0, 0], [0xF800, 0x26000, 0x000F0, 0x6E5D3, 0x00FF1]]                                   # the codec has nothing to say in the second frame
def ac_raw(f): return [f'{f[0]:04x}'] + [f'{s:05x}' for s in f[1:]] + ['00000'] * 8
def ac_sigrok(o, i):
    want = [x for a, b_ in zip(o, i) for p in zip(ac_raw(a), ac_raw(b_)) for x in p]; idle = [x for p in zip(ac_raw([0] * 5), ac_raw([0x8000, 0, 0, 0, 0])) for x in p]
    return lambda out: out[:len(want)] == want and all(x == idle[k % 26] for k, x in enumerate(out[len(want):]))       # after our frames only empty ones
L('ac97', 'ac97', 1100, [r for o, i in zip(aco, aci) for r in ac_recs(o, i)], sum(map(ac_items, aco), []), sum(map(ac_items, aci), []), step=2, mute={0: ['otag', 'oreg', 'odata', 'osound'], 1: ['itag', 'ireg', 'idata', 'isound']}, down=['clk', 'sync', 'sdo', 'sdi'], title="AC'97 sound chip link (10 times slower)",
  sigrok=('ac97:sync={sync}:clk={clk}:out={sdo}:in={sdi}', 'ac97=slot-out-raw:slot-in-raw', ac_sigrok(aco, aci)))

cj = [0x5F, 0x91, 0x0C, 0xE8]; ct = [0xB1, 0x2C]
L('cjtag', 'cjtag', 190, [('escape', 0xFF), ('escape', 0x3F), ('code', 0x8C), ('check', 0x40), ('in', cj[0]), ('in', cj[1]), ('tdo', ct[0]), ('in', cj[2]), ('in', cj[3]), ('tdo', ct[1]), ('escape', 0x0F), ('escape', 0x7F), ('code', 0x8C), ('check', 0x00),
   ('in', 0x44), ('in', 0x1B), ('tdo', 0x01)],
  [(1, 10), 0x00, (1, 6), 0x8C, 0x04] + cj + [(1, 4), 0x00, 0xFF, (1, 7), 0x8C, 0x00, 0x44, 0x1B], ct + [0x01], rise=dict(tmsc=500), step=2, title='cJTAG (IEEE 1149.7), OScan1')
