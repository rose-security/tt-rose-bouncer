"""Test entries. make(data) returns one setup: what A and B send, what everybody must report, and what sigrok must read. See docs/PROGRAMMING.md, "Testing a new language"."""
ALL = []
def L(name, prog, us, want, a=(), b=(), **k): ALL.append(dict(name=name, prog=prog, us=us, want=want, a=a, b=b, **k)); return ALL[-1]

def t55xx_reads(cmds):
    """What sigrok's decoder t55xx has to say about these commands, line by line. cmds: (opcode, password or None, lock, data word, address); a reset is (0,)."""
    out = []; half = 0                                         # half: sigrok remembers three bits of an EM4100 number from block 1 to block 2
    for op, *rest in cmds:
        bits = f'{op:02b}'
        if rest: pw, lock, word, adr = rest; w = f'{word:032b}'; bits += ('' if pw is None else f'{pw:032b}') + f'{lock}{w}{adr:03b}'
        out += ['Start gap'] + [s for b in bits for s in ('Write gap', b, 'Bit')] + ['Write mode exit', f'Opcode: {op:02b}']
        if not rest: continue
        if pw is not None: out.append(f'Password: {pw:X}')
        out += [f'Lock: {lock}', f'Data: {word:X}', f'Addr: {adr}']
        n = lambda i, k: int(w[i:i + k], 2)                    # k bits of the data word from bit i on, first sent = 0
        if adr == 0:                                           # the tag's settings
            mod = ('', 'Manchester', 'Biphase', 'Reserved')[n(15, 2)] or ('Direct', 'PSK1', 'PSK2', 'PSK3', 'FSK1', 'FSK2', 'FSK1a', 'FSK2a')[n(17, 3)]
            out += [f'Safer Key: {n(0, 4):X}', f'Data Bit Rate: RF/{(8, 16, 32, 40, 50, 64, 100, 128)[n(11, 3)]}', f'Modulation: {mod}', f"PSK-CF: {('RF/2', 'RF/4', 'RF/8', 'Reserved')[n(20, 2)]}",
                    f'AOR: {n(22, 1)}', f'Max-Block: {n(24, 3)}', f'PWD: {n(27, 1)}', f'ST-sequence terminator: {n(28, 1)}', f'POR delay: {n(31, 1)}']
        if adr == 1: out += ['EM4100 header'] + [f'{n(i, 4):X}' for i in (9, 14, 19, 24)] + ['Partial nibble']; half = n(29, 3) << 1
        if adr == 2: out += [f'{half + n(0, 1):X}' if half else 'Partial nibble'] + [f'{n(i, 4):X}' for i in (2, 7, 12, 17, 22)] + ['EM4100 trailer']; half = 0
        if adr == 7: out.append(f'Password: {word:X}')
    return out

def make(data):
    """T55xx (125 kHz RFID): the reader writes blocks into a tag.
    data: bytes 0..255, 5 for each block that is written: 5, 10, 15, ... of them (tried up to 30).
      byte 0    bits 2-0 address, bit 3 lock bit, bit 4 page, bit 7: a reset command goes first; bits 5 and 6 do not count
      byte 1-4  the data word, highest byte first
    4 bytes more (9, 14, 19, ...): the first 4 are a password, and every write carries it."""
    data = [int(x) for x in data]
    if len(data) < 5 or len(data) % 5 not in (0, 4) or not all(0 <= x <= 255 for x in data): raise ValueError('make wants 5, 10, 15, ... or 9, 14, 19, ... bytes')
    pw = data[:4] if len(data) % 5 == 4 else []; cmds = []; a = []; want = []; bits = ''
    for i in range(len(pw), len(data), 5):
        c, *word = data[i:i + 5]; op = 2 | c >> 4 & 1; lock = c >> 3 & 1; adr = c & 7
        if c >> 7: cmds.append((0,)); a.append(0); want += [('op', 0), ('done', 1)]
        cmds.append((op, int.from_bytes(bytes(pw), 'big') if pw else None, lock, int.from_bytes(bytes(word), 'big'), adr))
        a += [op << 6, *pw, lock << 7, *word, adr << 5]
        want += [('op', op), *[('pwd', x) for x in pw], ('lock', lock), *[('data', x) for x in word], ('addr', adr), ('done', 1)]
    lines = t55xx_reads(cmds)
    periods = 3 * 128 + len(cmds) * (32 + 6 * 128 + 8) + lines.count('0') * 48 + lines.count('1') * 80      # may count a few too many: some lines of sigrok's block decoding look like bits
    return L('t55xx', 't55xx', round(periods * 8 * 1.01) + 300, want, a=a, params=dict(PWD=int(bool(pw))), title='T55xx RFID tag, write', down=['d'],
             sigrok=('t55xx:data={d}', None, lines))

make([0xDE, 0xAD, 0xBE, 0xEF,  0x90, 0x00, 0x14, 0x80, 0x41,  0x09, 0xFF, 0x8C, 0x65, 0x2B,  0x02, 0x51, 0x0F, 0x00, 0x3C])      # with a password: a reset, then blocks 0 (page 1), 1 (locked) and 2
