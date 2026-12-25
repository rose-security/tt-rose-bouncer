# SPDX-License-Identifier: Apache-2.0
"""The test that runs for the RTL and for the finished gate-level netlist (Icarus, with unknown and floating values).
One chip is enough: its cores talk to each other over the eight bidirectional pins, and the test also reads the wires itself.
The big tests (random programs against a model, 50+ languages between five chips) are in sim/, t_*.py and run.py."""
import os, sys
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
from basm import assemble

HERE = os.path.dirname(os.path.abspath(__file__)); A, B, MON, MID = 0, 1, 2, 3
def prog(n, **k):
    with open(os.path.join(HERE, '..', 'programs', n + '.bn')) as f: return assemble(f.read(), **k)

class Chip:
    """the host port (SPI mode 0, at most clk/8) and the inputs of the gate"""
    def __init__(s, dut): s.d = dut; s.ui = 1 | 1 << 3 | 1 << 6; s.progs = {}
    def pin(s, n, v): s.ui = s.ui & ~(1 << n) | (v & 1) << n; s.d.ui_in.value = s.ui
    async def reset(s):
        cocotb.start_soon(Clock(s.d.clk, 16, unit='ns').start()); s.d.ena.value = 1; s.d.ui_in.value = s.ui; s.d.ext_oe.value = 0; s.d.ext_out.value = 0; s.d.rst_n.value = 0
        await ClockCycles(s.d.clk, 10); await FallingEdge(s.d.clk); s.d.rst_n.value = 1; await ClockCycles(s.d.clk, 5)
    async def spi(s, data):
        out = []; await FallingEdge(s.d.clk); s.pin(0, 0); await ClockCycles(s.d.clk, 5, FallingEdge)
        for v in data:
            r = 0
            for i in range(7, -1, -1):
                s.pin(2, v >> i & 1); await ClockCycles(s.d.clk, 5, FallingEdge); r = r << 1 | int(s.d.uo_out.value[0]); s.pin(1, 1); await ClockCycles(s.d.clk, 5, FallingEdge); s.pin(1, 0)
            out.append(r)
        await ClockCycles(s.d.clk, 5, FallingEdge); s.pin(0, 1); await ClockCycles(s.d.clk, 5, FallingEdge); return out
    async def write(s, space, addr, *w): await s.spi((0x8000 | space << 12 | addr).to_bytes(2, 'big') + b''.join(x.to_bytes(4, 'big') for x in w))
    async def read(s, space, addr): return int.from_bytes(bytes((await s.spi((space << 12 | addr).to_bytes(2, 'big') + bytes(5)))[3:]), 'big')
    async def load(s, core, p, role, x, y={}, rules=()):
        """x, y: {name in the program: pin number of uio}"""
        m = lambda d: sum((16 | v) << 5 * p.pin(k) for k, v in d.items()); s.progs[core] = p
        await s.write(0, core << 8, *p.words); await s.write(1, core << 8, p.idle << 4 | role, m(x), m(y), 0xFFFF)
        await s.write(1, core << 8 | 8, *([1 << 21 | (k == 'deny') << 20 | p.tags[t] << 16 | 0xFF00 | v for k, t, v in rules] + [0] * 4)[:4])
    async def send(s, core, *b): await s.write(1, core << 8 | 4, *b)
    async def recv(s, core):
        out = []; names = {v: k for k, v in s.progs[core].tags.items()}
        while True:
            v = await s.read(1, core << 8 | 5); out += [(names[x >> 8 & 15], x & 255) for x in (v >> 16, v & 0xFFFF) if x >> 15]
            if not v >> 15 & 1: return out

@cocotb.test()
async def test_uart(dut):
    """three cores, one program: one talks, one receives, one listens. The test reads the wire with its own receiver."""
    c = Chip(dut); await c.reset(); p = prog('uart', BAUD=3000000); msg = [0x48, 0x69, 0x00, 0xFF]; wire = []
    async def ear():
        while True:
            await Timer(4, 'ns')
            if str(dut.bus.value[0]) != '0': continue
            bit = 16 * 20; await Timer(bit * 3 // 2, 'ns'); v = 0
            for i in range(8): v |= int(dut.bus.value[0]) << i; await Timer(bit, 'ns')
            wire.append(v)
    for i, r in enumerate((A, B, MON)): await c.load(i, p, r, {'d': 0})
    await c.write(2, 0, 7); await ClockCycles(dut.clk, 50); e = cocotb.start_soon(ear()); await c.send(0, *msg); await ClockCycles(dut.clk, 1200); e.cancel()
    assert wire == msg, wire
    for i in range(3): got = await c.recv(i); assert got == [('data', x) for x in msg], (i, got)

@cocotb.test()
async def test_spi_in_the_middle(dut):
    """controller on pins 0-3, device on pins 4-7, the chip's third core in the middle: it passes everything on and stops one byte"""
    c = Chip(dut); await c.reset(); p = prog('spi', HALF=14); n = ('cs', 'sck', 'mosi', 'miso')
    l = {k: i for i, k in enumerate(n)}; r = {k: 4 + i for i, k in enumerate(n)};
    await c.load(1, p, B, r); await c.load(2, p, MID, l, r); await c.load(0, p, A, l); await c.write(2, 0, 6); await c.send(1, 0xA5, 0x3C, 0x81); await c.write(2, 0, 7)
    await c.send(0, 0x9F, 0x12, 1 << 8 | 0x34); await ClockCycles(dut.clk, 1800); g = [await c.recv(i) for i in range(3)]; cocotb.log.info('%s', g)
    assert g[0] == g[1] == g[2] and [v for t, v in g[0] if t != 'end'] == [0x9F, 0xA5, 0x12, 0x3C, 0x34, 0x81], g

@cocotb.test()
async def test_flash_gate(dut):
    """the filter works on the controller's own clock (25 MHz here), before the last clock pulse of a forbidden command"""
    c = Chip(dut); await c.reset(); allow = 1 << 0x9F | 1 << 0x20; await c.write(2, 3, 0)
    for i in range(7, -1, -1): await c.write(2, 4, allow >> 32 * i & 0xFFFFFFFF)
    await c.write(2, 5, 0x20); await c.write(2, 6, 1 << 16 | 0xFFFE); await c.write(2, 3, 1); await ClockCycles(dut.clk, 5)
    async def frame(data):
        got = []; c.pin(3, 0); await Timer(21, 'ns')
        for v in data:
            for i in range(7, -1, -1):
                c.pin(5, v >> i & 1); await Timer(20, 'ns'); c.pin(4, 1); await Timer(9, 'ns')
                if str(dut.uo_out.value[5]) == '1': got.append(int(dut.uo_out.value[6]))
                await Timer(11, 'ns'); c.pin(4, 0)
        await Timer(20, 'ns'); c.pin(3, 1); await Timer(50, 'ns'); return got
    bits = lambda *d: [v >> i & 1 for v in d for i in range(7, -1, -1)]
    assert await frame([0x9F, 1, 2]) == bits(0x9F, 1, 2)                 # allowed
    assert await frame([0xC7]) == bits(0xC7)[:7]                         # erase all: the flash never sees the 8th bit
    assert await frame([0x20, 0x05, 0, 0]) == bits(0x20, 0x05)[:15]        # erase in the protected area
    assert await frame([0x20, 0x35, 0, 0]) == bits(0x20, 0x35, 0, 0)     # erase somewhere else
    log = [await c.read(2, 7) for _ in range(5)]; assert [x & 0x103FF for x in log] == [0x1009F, 0x101C7, 0x10020, 0x10220, 0], [hex(x) for x in log]   # the log holds four
