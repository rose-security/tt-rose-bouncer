"""Test entries. make(data) returns one setup: what A and B send, what everybody must report, and what sigrok must read. See docs/PROGRAMMING.md, "Testing a new language"."""
ALL = []
def L(name, prog, us, want, a=(), b=(), **k): ALL.append(dict(name=name, prog=prog, us=us, want=want, a=a, b=b, **k)); return ALL[-1]

def em4305_frame(cmd, word=None, four=None):
    """-> (the bits of one frame, what sigrok has to print for it). Lowest bit first; sigrok prints the bytes highest bit first, so mirrored"""
    lsb = lambda v, n: [v >> i & 1 for i in range(n)]; num = lambda b: int(''.join(map(str, b)), 2); par = lambda b: b + [sum(b) & 1]
    c = [cmd >> 2 & 1, cmd >> 1 & 1, cmd & 1]; bits = [0] + par(c); ok = 'Row parity OK'
    says = ['Logic zero', 'Command'] + (['Password'] if word is None else ['Address', 'Data']) + [{1: 'Login', 2: 'Write word', 4: 'Read word', 5: 'Disable', 6: 'Protect'}[cmd], ok]
    if word is not None: bits += par(lsb(word, 4) + [0, 0]); says += [f'Addr: {word}', 'Zero bits', ok]
    if four is None:                                           # a read: sigrok knows no fields for it, and it only sees ones that have a gap behind them
        while bits[-1]: bits.pop()
        return bits, []
    x = four[0] ^ four[1] ^ four[2] ^ four[3]; D = [b for v in four for b in par(lsb(v, 8))] + lsb(x, 8) + [0]; m = [num(lsb(v, 8)) for v in four]
    for v in m: says += [f'Data: {v:X}', ok]
    says += ['Column parity OK', 'Stop bit']; pw = m[3] << 24 | m[2] << 16 | m[1] << 8 | m[0]; hx = lambda *i: f'{num([D[k] for k in i]):X}'
    if cmd == 1: says += [f'Login password: {pw:X}']
    if word == 2: says += [f'Write password: {pw:X}']
    if word == 4: says += ['Data rate: ' + ('RF/8', 'RF/16', 'Unused', 'RF/32', 'RF/40', 'Unused', 'Unused', 'RF/64')[num(D[2:5])], 'Encoder: ' + ('not used', 'Manchester', 'Bi-phase', 'not used')[D[6] + 2 * D[7]], 'Zero bits',
        'Delayed on: ' + ('No delay', 'Delayed on - BP/8', 'Delayed on - BP/4', 'No delay')[D[13] + 2 * D[14]], f'Last default read word: {num([D[15], D[16], D[18], D[19]])}', f'Read login: {D[20]}', 'Zero bits', f'Write login: {D[22]}',
        'Zero bits', f'Disable: {D[25]}', f'Reader talk first: {D[27]}', 'Zero bits', f'Pigeon mode: {D[29]}', 'Reserved']
    if word == 5: says += ['EM4100 header', hx(10, 11, 12, 13), hx(15, 16, 18, 19), hx(21, 22, 23, 24), hx(27, 28, 29, 30), 'Partial nibble']
    if word == 6: says += ['Partial nibble', hx(2, 3, 4, 5), hx(7, 9, 10, 11), hx(13, 14, 15, 16), hx(19, 20, 21, 22), hx(24, 25, 27, 28), 'EM4100 trailer']
    return bits + D, says

# The decoder ends a frame after 300 periods of field without a gap. That number is fixed, but 16 ones in a row (bytes like FE FF) are 530 periods.
# So it is told half the field frequency (its period is then two of ours) and half of its other limits: the same times, except 600 instead of 300.
EM4305_SIGROK = 'em4305:data={d}:coilfreq=62500:first_field_stop=20:w_gap=6:w_one_max=16:w_zero_on_min=8:w_zero_off_max=13'

def make(data):
    """data: exactly 5 numbers: a word number 0 to 15, then the four bytes of the word, 0 to 255 each.
    The reader logs in with the four bytes as the password, writes them into the word, and asks for the word (the tag's answer is not part of this)."""
    word, four = data[0], list(data[1:]); assert len(four) == 4 and 0 <= word < 16 and all(0 <= v < 256 for v in four)
    rows = [('data', v) for v in four] + [('parity', four[0] ^ four[1] ^ four[2] ^ four[3])]; says = ['First field stop', 'Write mode exit']      # the rest before the field comes on counts as a field stop without a frame
    for bits, fields in (em4305_frame(1, None, four), em4305_frame(2, word, four), em4305_frame(4, word)): says += ['First field stop'] + [str(b) for b in bits] + ['Write mode exit'] + fields
    return L('em4305', 'em4305', 62000, [('cmd', 1)] + rows + [('cmd', 2), ('addr', 4 * word + 1)] + rows + [('cmd', 4), ('addr', 4 * word)],
      a=[1000.0, 1, *four, 2, word, *four, 4, word], title='EM4305 RFID tag (reader to tag)', down=['d'], step=50, sigrok=(EM4305_SIGROK, 'em4305', says))

make([4, 0x5F, 0xFE, 0xFF, 0x03])
