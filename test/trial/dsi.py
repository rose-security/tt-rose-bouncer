"""Test entries. make(data) returns one setup: what A and B send, what everybody must report, and what sigrok must read. See docs/PROGRAMMING.md, "Testing a new language"."""
ALL = []
def L(name, prog, us, want, a=(), b=(), **k): ALL.append(dict(name=name, prog=prog, us=us, want=want, a=a, b=b, **k)); return ALL[-1]


def make(data):
    """data: 1 to 3 brightness values, each 0 to 255 (one DSI frame of 18.3 ms per value, sent by A; B, the lamp, only listens).
    Not more than 3: sigrok's decoder looks at every nanosecond, needs 20 s or more per frame, and Board.sigrok gives up after 120 s."""
    data = [int(x) for x in data]; assert data and all(0 <= x <= 255 for x in data)
    read = []                                                  # everything that sigrok says, in its order: 9 bits, start bit (two rows), data, level in percent
    for x in data: read += ['0', *f'{x:08b}', 'Startbit: 0', 'Startbit: 0', f'Data: {x:02X}', f'Level: {int(x / 2.55)}%']
    return L('dsi', 'dsi', 18500 * len(data) + 4500, [('level', x) for x in data], a=data, down=['d'],
             title='DSI (lamps)', sigrok=('dsi:dsi={d}:polarity=active-high', None, read))


make([0xA5, 0x0E])
