"""Test entries. make(data) returns one setup: what A and B send, what everybody must report, and what sigrok must read. See docs/PROGRAMMING.md, "Testing a new language"."""
ALL = []
def L(name, prog, us, want, a=(), b=(), **k): ALL.append(dict(name=name, prog=prog, us=us, want=want, a=a, b=b, **k)); return ALL[-1]


def make(data):
    """data: one or more numbers from 0 to 7 (the bus has three data lines; a program has four wires, and one is the clock).
    One number goes over the bus with every clock. Behind the data A sends one closing 0: sigrok shows an item only when the next clock edge comes,
    so without it nobody would check the last number. All chips report the closing 0, sigrok does not show it."""
    data = list(data)
    if not data or any(x not in range(8) for x in data): raise ValueError('one or more numbers from 0 to 7')
    sent = data + [0]
    return L('parallel', 'parallel', 100 + 25 * len(sent), [('item', x) for x in sent], a=sent, title='Parallel bus, 3 data lines and clock', down=['clk'],
             sigrok=('parallel:clk={clk}:d0={d0}:d1={d1}:d2={d2}', 'parallel=items', [f'{x:x}' for x in data]))


make([5, 0, 7, 1, 2, 4, 3, 6, 6, 1])
