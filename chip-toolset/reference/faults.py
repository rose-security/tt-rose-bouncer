"""Is the exam blind? Plants one mistake at a time into a copy of our programs or our chip. Both chips on the bus get the same mistake, so they still understand each other. Then the exam has to say FAIL.
  python3 reference/faults.py [number of random mistakes in the Verilog] [seed] [word: only program mistakes with this word]        SPDX-License-Identifier: Apache-2.0"""
import os, random, re, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__)); EX = os.path.join(HERE, '..', 'exam'); sys.path[:0] = [EX, os.path.join(EX, 'secret')]; sys.dont_write_bytecode = True
import board, exam, robust  # noqa: E402
P = 'programs/'; ADA = 'adapter.py'; SEC = 'secret_plans.py'
# (what, language, file, [(old, new)])
UNUSED = r'is_mid|relay|\bfy\b|\bdir\b|blank|moved|late|log|alert|\brep\b|\bmod\b|str[01]|\by[dv]\b|\bly|lyp|armed|guard|sd_a|deny|sram|gate|rmii|eth|\bew|\bee'      # functions of the chip that no language of the exam uses
FAULTS = [
    ('wrong bit order', 'uart', 'uart', [('load A fifo wait rev', 'load A fifo wait'), ('push r0 tag=data rev', 'push r0 tag=data')]),
    ('6 % too fast', 'uart', ADA, [('BAUD=round(j.baud))', 'BAUD=round(j.baud * 1.06))')]),
    ('6 % too slow', 'uart', ADA, [('BAUD=round(j.baud))', 'BAUD=round(j.baud * 0.94))')]),
    ('3 % too slow', 'uart', ADA, [('BAUD=round(j.baud))', 'BAUD=round(j.baud * 0.97))')]),
    ('wrong polarity', 'uart', ADA, [('BAUD=round(j.baud))', 'BAUD=round(j.baud), INV=1)')]),
    ('stop bit too short (half a bit)', 'uart', 'uart', [('.time st = CLK / BAUD * (2 if STOP2 else 1)', '.time st = CLK / BAUD * (2 if STOP2 else 0.5)')]),
    ('odd and even parity changed round', 'uart-modes', ADA, [("1 if j.parity == 'even' else 2", "2 if j.parity == 'even' else 1")]),
    ('one stop bit instead of two', 'uart-modes', ADA, [('STOP2=int(j.stop == 2)', 'STOP2=0')]),
    ('SPI: wrong clock phase', 'spi', ADA, [("0: ('spi', {})", "0: ('spi_cpha1', dict(CPOL=0))")]),
    ('SPI: bit order', 'spi', 'spi', [('load A fifo wait', 'load A fifo wait rev'), ('load B fifo else=0xFF', 'load B fifo else=0xFF rev'), ('push r0 tag=mosi', 'push r0 tag=mosi rev'), ('push r1 tag=miso', 'push r1 tag=miso rev')]),
    ('SPI: 6 % too slow', 'spi', ADA, [('round(j.clock_mhz * 1e6 / j.speed / 2)', 'round(j.clock_mhz * 1e6 / j.speed / 2 * 1.06)')]),
    ('I2C: no acknowledge', 'i2c', 'i2c', [('load B imm=0x00', 'load B imm=0xFF')]),
    ('I2C: the target answers to every address', 'i2c', ADA, [("[] if A else [('allow', 'addr', j.address * 2, 0xFE)]", '[]')]),
    ('I2C: too fast for the standard', 'i2c', ADA, [('round(h * 1.04)', 'round(h * 0.85)')]),
    ('1-Wire: reset too short', 'onewire', 'onewire', [('.time rst = 500', '.time rst = 440')]),
    ('1-Wire: written zero too short', 'onewire', 'onewire', [('drv A dq z @60', 'drv A dq z @45')]),
    ('I2S: data one clock early', 'i2s', 'i2s', [('        edge A sck 1 @HALF\n        edge A sck 0 @HALF\nword:', 'word:')]),
    ('CAN: wrong checksum polynomial', 'can', 'can', [('.crc 15 0x4599', '.crc 15 0x4598')]),
    ('CAN: stuff bit after six bits', 'can', 'can', [('stuff=5', 'stuff=6')]),
    ('CAN: no acknowledge', 'can', 'can', [('drv B c 0               ; acknowledge', 'drv B c z')]),
    ('CAN: 6 % too fast', 'can', ADA, [("Plan('can', dict(BAUD=j.baud)", "Plan('can', dict(BAUD=round(j.baud * 1.06))")]),
    ('LIN: checksum without the identifier', 'lin', ADA, [('lin_sum([p] + x[1:])', 'lin_sum(x[1:])'), ('lin_sum([v] + x)', 'lin_sum(x)'), ('lin_sum(f[:-1])', 'lin_sum(f[1:-1])')]),
    ('LIN: parity of the identifier', 'lin', ADA, [('par(i & 0x17) << 6', 'par(i & 0x16) << 6')]),
    ('LIN: break of 11 bits', 'lin', 'lin', [('CLK / BAUD * 13', 'CLK / BAUD * 11')]),
    ('DMX: one stop bit', 'dmx512', ADA, [('STOPS=2.5', 'STOPS=1.5')]),
    ('DMX: break too short', 'dmx512', ADA, [('dict(STOPS=2.5)', 'dict(STOPS=2.5, BREAK=40)')]),
    ('WS2812: long pulse too long', 'ws2812', 'pulse_bits', [('.param T1H = 700', '.param T1H = 820')]),
    ('WS2812: red and green changed round', 'ws2812', ADA, [("Plan('pulse_bits', {}, lambda f: f + [(1, 0)], until_end(['data']))", "Plan('pulse_bits', {}, lambda f: [f[i ^ 1 if i % 3 < 2 else i] if i % 3 != 1 else f[i - 1] for i in range(len(f))] + [(1, 0)], until_end(['data']))")]),
    ('NEC: pause of a one 6 % too short', 'ir-nec', 'nec', [('.time one = 1687', '.time one = 1580')]),
    ('NEC: second byte not inverted', 'ir-nec', ADA, [('[f[0], f[0] ^ 255, f[1], f[1] ^ 255]', '[f[0], f[0], f[1], f[1]]')]),
    ('RC5: both halves changed round', 'ir-rc5', 'rc5', [('table=0x1212', 'table=0x2121')]),
    ('RC5: 6 % too slow', 'ir-rc5', 'rc5', [('.time h = 889', '.time h = 942'), ('.time h2 = 1778', '.time h2 = 1885')]),
    ('PS/2: even parity', 'ps2', 'ps2', [('set crc 0x80000000', 'set crc 0')]),
    ('SWD: wrong parity', 'swd', 'swd', [('set crc 0\n', 'set crc 0x80000000\n')]),
    ('SWD: bytes in the wrong order', 'swd', ADA, [('for i in range(4)]; f = []', 'for i in (3, 2, 1, 0)]; f = []'), ("bytes(x), 'little'", "bytes(x), 'big'"), ("bytes(q), 'little'", "bytes(q), 'big'")]),
    ('JTAG: highest bit first', 'jtag', ADA, [('v >> i & 1) for i in range(n)]', 'v >> n - 1 - i & 1) for i in range(n)]'), ('b << i for i, b in enumerate(got[k:k + n])', 'b << n - 1 - i for i, b in enumerate(got[k:k + n])')]),
    ('MDIO: 31 ones in front', 'mdio', 'mdio', [('set l0 32 ', 'set l0 31 '), ('drv A mdio 1\np:', 'drv A mdio 1\np:')]),
    ('Microwire: read and write changed round', 'microwire', ADA, [('(1 if len(f) > 1 else 2) << 6', '(2 if len(f) > 1 else 1) << 6'), ('rd = f[0] >> 6 == 2', 'rd = f[0] >> 6 == 1')]),
    ('Modbus: silence too short', 'modbus', 'modbus', [('.time gap = 2464', '.time gap = 1200'), ('.timeout 2464', '.timeout 1200'), ('set tmo 2464', 'set tmo 1200')]),
    ('Modbus: wrong start of the checksum', 'modbus', 'modbus', [('set crc 0xFFFF0000', 'set crc 0')]),
    ('USB: stuff bit after five ones', 'usb-low', 'usb_ls', [('stuff=6', 'stuff=5')]),
    ('USB: 6 % too fast', 'usb-low', ADA, [("Plan('usb_ls', {},", "Plan('usb_ls', dict(BAUD=1590000),")]),
    ('USB: both wires changed round', 'usb-low', ADA, [("['adata' if A else 'bdata'])", "['adata' if A else 'bdata'], names=dict(dm='dp', dp='dm'))")]),
    ('DALI: 6 % too slow', 'dali', 'dali', [('.time h = 416', '.time h = 442'), ('.time h2 = 833', '.time h2 = 883'), ('.time h15 = 625', '.time h15 = 663')]),
    ('DALI: halves changed round', 'dali', 'dali', [('table=0x2121', 'table=0x1212')]),
    ('the receiver reports the last value again', 'uart', ADA, [("back=every(1, ['data']))\n    def modes", "back=every(2, ['data'], lambda f: [f[0], f[0]]))\n    def modes")]),
    ('the receiver loses the last byte', 'spi', ADA, [("until_end(['miso' if A else 'mosi'])", "(lambda g: lambda t, v: [x[:-1] for x in g(t, v)])(until_end(['miso' if A else 'mosi']))")]),
    ('S1: 0 and 1 changed round', 's01-pulse-pairs', SEC, [('LSB=1), out, None if A else back)', "LSB=1), out, None if A else back, names=dict(p='n', n='p'))")]),
    ('S2: ticks 17 % too long', 's02-fall-distance', 'sent', [('round(CLK / 1000000 * TICK / 8)', 'round(CLK / 1000000 * TICK / 8 * 1.17)')]),
    ('S3: wrong check', 's03-level-length', SEC, [('8, 0x2F, 0xFF, 0xFF', '8, 0x2F, 0xFF, 0')]),
    ('S4: short preamble', 's04-square-wave', 'square_wave', [('set l0 15 ', 'set l0 11 ')]),
    ('S5: odd parity', 's05-two-way', SEC, [('_ones(x[0]) % 2 << 31', '(1 - _ones(x[0]) % 2) << 31'), ('_ones(x) % 2 == 0 else []\n        return []\n    return P(\'opentherm\'', '_ones(x) % 2 == 1 else []\n        return []\n    return P(\'opentherm\'')]),
    ('S5: 6 % too slow', 's05-two-way', SEC, [('dict(BIT=100)', 'dict(BIT=106)')]),
    ('S6: highest bit first', 's06-low-length', SEC, [('RW=0, LSB=1', 'RW=0, LSB=0')]),
    ('S7: x and y changed round', 's07-handshake', SEC, [("names=dict(red='x', white='y')", "names=dict(red='y', white='x')")]),
    ('S8: slots 3 % too long', 's08-pulse-place', SEC, [('CARRIER=12800000', 'CARRIER=12430000')]),
    ('S9: check not turned round', 's09-encoder', 'biss_c', [('.line crcinv', '; .line crcinv')]),
    ('S10: check bytes changed round', 's10-marks', SEC, [('return [_v(c[7::-1]), _v(c[:7:-1])]', 'return [_v(c[:7:-1]), _v(c[7::-1])]')]),
]


def program(folder, name, change):
    if name.endswith('.py'): f = os.path.join(folder, name)
    else:
        f = os.path.join(folder, P, name + '.bn')
        if not os.path.exists(f): shutil.copy(os.path.join(folder, 'library', name + '.bn'), f)
    s = open(f).read()
    for a, b in change: assert a in s, (name, a); s = s.replace(a, b)
    open(f, 'w').write(s)


def run():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 0; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1; bad = []
    c = robust.copy_of(HERE); x = exam.Exam(c, 5, False); ok = all(v for m in ('known', 'secret') for p in x.talks(m, [1, 2], quiet=True).values() for v in p); shutil.rmtree(c); print('a copy without any mistake:', 'all right' if ok else 'FAIL, so the rest says nothing'); assert ok
    use = [f for f in FAULTS if len(sys.argv) < 4 or sys.argv[3] in f[0]]
    for what, lang, file, change in use:
        c = robust.copy_of(HERE); program(c, file, change); x = exam.Exam(c, 5, False); r = x.talks('secret' if lang[0] == 's' and lang[1].isdigit() else 'known', [1, 2], [lang], quiet=True)[lang]; shutil.rmtree(c)
        if all(r): bad.append(what)
        print(f'{"NOT NOTICED" if all(r) else "noticed":12s} {lang:18s} {what:42s} {x.why.get(lang, [""])[0][:170]}', flush=True)
    print(f'{len(use)} mistakes in programs, {len(use) - len(bad)} noticed. Not noticed: {bad}')
    if n:
        s = [q for q in robust.chip_sites(HERE) if q[0] in ('src/bn_core.v', 'src/bn_cluster.v', 'src/bn_fifo.v', 'src/bn_host.v') and not re.search(UNUSED, q[2])]; random.Random(seed).shuffle(s); k = 0
        for q in s[:n]:
            c = robust.copy_of(HERE); what = robust.plant(c, q); x = exam.Exam(c, 5, False)
            try: r = all(v for m in ('known', 'secret') for p in x.talks(m, [1], quiet=True).values() for v in p)
            except board.Fault: r = False
            shutil.rmtree(c); k += not r; print(f'{"NOT NOTICED" if r else "noticed":12s} {what}', flush=True)
        print(f'{n} mistakes in the chip, {k} noticed')


if __name__ == '__main__': os.nice(10); run()
