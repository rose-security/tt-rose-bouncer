"""Test entries. make(data) returns one setup: what A and B send, what everybody must report, and what sigrok must read. See docs/PROGRAMMING.md, "Testing a new language"."""
ALL = []
def L(name, prog, us, want, a=(), b=(), **k): ALL.append(dict(name=name, prog=prog, us=us, want=want, a=a, b=b, **k)); return ALL[-1]


def make(data):
    """data: 1 to 8 numbers, each 0 to 255. data[i] goes to cell (data[0] + i) % 128 of the EEPROM: the cell is erased, written and read back."""
    data = [int(x) & 0xFF for x in data]; ms = 1               # 1 ms for a write or an erase keeps the test short. A real memory needs 10 to 20 ms
    a, b, want, sg = [], [], [], []
    bits = lambda *v: [str(x >> i & 1) for x in v for i in range(8)]           # lowest bit first
    for i, v in enumerate(data):
        adr = (data[0] + i) % 128; w = 0x80 | adr; field = lambda cb: [f'addr: {adr:02X}', f'CB: {cb:02X}']
        a += [w, (3, 1), v, w, (3, 0), adr, (3, 1)]; b += [v]
        want += [('erase', w), ('write', w), ('value', v), ('read', adr), ('data', v)]
        sg += bits(w) + field(1) + [f'Erase: {adr:02X}']                       # every line that the decoder prints, in its order
        sg += bits(v, w) + field(1) + [f'data: {v:02X}', f'Write to {adr:02X}: {v:02X}']
        sg += bits(adr) + field(0) + [f'read: {adr:02X}', 'read'] + bits(v) + [f'{v:02X}']
    return L('sda2506', 'sda2506', len(data) * (2000 * ms + 3400) + 500, want, a=a, b=b, params=dict(PROG_MS=ms),
             title='SDA 2506 EEPROM', down=['clk'], rise=dict(dat=300), sigrok=('sda2506:clk={clk}:d={dat}:ce={ce}', 'sda2506', sg))


make([0xA6, 0x1D])
