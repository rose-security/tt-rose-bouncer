"""Part 3, speed: how fast is the fastest transfer that is still right? The chip runs at its own fastest clock. The exam makes the bits shorter step by step: so and so many clocks of the chip for each bit.
What counts is the speed that the wires show.   SPDX-License-Identifier: Apache-2.0"""
from known import I2c, Spi, Uart
from wires import need


class UartFast(Uart):
    cases = [dict(divide=64, divide_what='baud')]
    def hold(s, w, c): T = 1e6 / c['baud']; need([v for _, _, v in w.chars('d', T, glitch=.15 * T)] == s.read(w, c), 'the two readers do not agree')      # one clock of the chip is a big part of a bit here
    def rate(s, w, c): return c['baud']


class SpiFast(Spi):
    cases = [dict(mode=0, divide=64, divide_what='speed')]
    def hold(s, w, c): w.steady('sck', 1e6 / c['speed'], .03, 1)
    def rate(s, w, c): return c['speed']


class I2cFast(I2c):
    """the same transfers, but as fast as the chip can, on short wires (20 ns)"""
    wires = {'sda': 'od:20', 'scl': 'od:20'}; cases = [dict(address=0x50, divide=240, divide_what='speed')]
    def hold(s, w, c): pass
    def rate(s, w, c): r = w.turns('scl', 1); d = sorted(y - x for x, y in zip(r, r[1:])); return 1e6 / d[len(d) // 2]


STEPS = [64, 40, 32, 24, 20, 16, 14, 12, 10, 9, 8, 7, 6, 5, 4, 3, 2]
WIDE = [200, 140, 100, 80, 60, 50, 40, 36, 32, 28, 26, 24, 22, 20, 18, 16, 14, 12, 10, 8]
TESTS = {'uart': (UartFast(), STEPS), 'spi': (SpiFast(), STEPS), 'i2c': (I2cFast(), WIDE)}
