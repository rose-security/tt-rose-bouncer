#!/usr/bin/env python3
"""Rose Bouncer assembler. Written from docs/SPEC.md section 5.

One program text describes a protocol once. It is plain text, one instruction per line:

    edge A scl 0 @half              A drives scl low `half` clocks after the last event; everybody else waits for it
    bit A:mosi B:miso @2            each owner drives its next bit
    get A:mosi B:miso @half fold    everybody samples
    push r0 tag=addr                report a byte, and let the rules judge it

Time specs: @12 (clocks), @half (a .time constant), @half/2 /4 /8. @12! may never start late: the core then lets go
of all wires and stops. `.strict` marks every time in the program like that.
SPDX-License-Identifier: Apache-2.0
"""
import os, re, sys, ast, operator

OWN = {'A': 0, 'B': 1, 'ANY': 2}
COND = {'always': 0, 'crcok': 3, 'lost': 4, 'lerr': 5, 'eop': 6, 'tmo': 7, 'txne': 8, 'roleA': 9, 'roleB': 10, 'long': 11,
        'pin': 12, 'blocked': 13, 'due': 14, 'sel0': 15}
SRC = {'r0': 0, 'r0h': 1, 'r1': 2, 'r1h': 3, 'imm': 4, 'tc': 5, 'tch': 6, 'flags': 7}
DST = {'k0': 0, 'k1': 1, 'k2': 2, 'k3': 3, 'tmo': 4, 'pre': 5, 'l0': 6, 'l1': 7, 'crch': 8, 'crcl': 9, 'polyh': 10, 'polyl': 11,
       'ltab': 12, 'lcfg': 13, 'pins': 14}
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.LShift: operator.lshift, ast.RShift: operator.rshift, ast.BitOr: operator.or_, ast.BitAnd: operator.and_, ast.BitXor: operator.xor,
        ast.Mod: operator.mod}


class AsmError(Exception):
    pass


def evaluate(expr, names):
    """Integer expressions with names; no function calls except round, max and min."""
    def go(n):
        if isinstance(n, ast.Expression): return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
        if isinstance(n, ast.Name):
            if n.id in names: return names[n.id]
            raise AsmError(f'unknown name {n.id!r}')
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS: return _OPS[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub): return -go(n.operand)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Invert): return ~go(n.operand)
        if isinstance(n, ast.Compare) and len(n.ops) == 1:
            a, b = go(n.left), go(n.comparators[0])
            return int({ast.Eq: a == b, ast.NotEq: a != b, ast.Lt: a < b, ast.Gt: a > b, ast.LtE: a <= b, ast.GtE: a >= b}[type(n.ops[0])])
        if isinstance(n, ast.IfExp): return go(n.body) if go(n.test) else go(n.orelse)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ('round', 'max', 'min', 'rev8'):
            return {'round': round, 'max': max, 'min': min, 'rev8': lambda v: int(f'{v & 255:08b}'[::-1], 2)}[n.func.id](*[go(a) for a in n.args])
        raise AsmError(f'bad expression {expr!r}')
    try:
        return int(round(go(ast.parse(expr, mode='eval'))))
    except SyntaxError:
        raise AsmError(f'bad expression {expr!r}')


class Program:
    """Result: words, plus what the host needs to know to set the core up."""
    def __init__(self):
        self.name = ''; self.words = []; self.lines = []; self.labels = {}; self.pins = []; self.tags = {}; self.idle = 0
        self.params = {}; self.source = ''

    def pin(self, n): return self.pins.index(n)


def assemble(text, **params):
    prog = Program(); prog.source = text
    names = {'CLK': params.pop('CLK', 60_000_000)}
    times = []; od = strm = take = grd = 0; lcfg = {'stuff': 0, 'ones': 0, 'toggle': 0, 'crcinv': 0, 'pb': 0, 'lv': 0}
    ltab = None; crc = None; pre = None; tmo = None; tall = False; strict = os.environ.get('BN_STRICT') == '1'      # a test: all programs strict
    body = []          # (lineno, tokens)
    cond = []          # .if stack: [active, was any branch taken, parent active]
    for no, raw in enumerate(text.splitlines(), 1):
        line = re.split(r'[;#]', raw, maxsplit=1)[0].strip()
        if not line: continue
        t = line.split()
        try:
            d = t[0]
            on = all(c[0] for c in cond)
            if d == '.if':
                v = on and evaluate(' '.join(t[1:]), names) != 0; cond.append([v, v]); continue
            if d == '.else': cond[-1][0] = not cond[-1][1]; cond[-1][1] = True; continue
            if d == '.endif': cond.pop(); continue
            if not on: continue
            if d == '.name': prog.name = t[1]
            elif d == '.param':
                names[t[1]] = params.pop(t[1]) if t[1] in params else evaluate(' '.join(t[2:]).lstrip('= '), names)
                prog.params[t[1]] = names[t[1]]
            elif d == '.pins':
                prog.pins = t[1:]
                if len(prog.pins) > 4: raise AsmError('at most 4 logical pins')
            elif d == '.od': od = sum(1 << prog.pin(p) for p in t[1:])
            elif d == '.idle1': prog.idle = sum(1 << prog.pin(p) for p in t[1:])
            elif d == '.stretch': strm = sum(1 << prog.pin(p) for p in t[1:])
            elif d == '.takeover': take = 1
            elif d == '.guard':                                   # .guard select clock ...: in the middle, nobody may move these wires unseen
                if prog.pin(t[1]) != 0: raise AsmError('the first guarded wire is the select wire and has to be the first one of .pins')
                grd = sum(1 << prog.pin(p) for p in t[1:])
            elif d == '.strict': strict = True                    # every time in this program has the ! mark
            elif d == '.time':
                v = evaluate(' '.join(t[2:]).lstrip('= '), names)
                if not 0 <= v <= 65535: raise AsmError(f'time {t[1]} = {v} does not fit 16 bits')
                times.append((t[1], v)); names['T_' + t[1]] = v
                if len(times) > 4: raise AsmError('at most 4 .time constants')
            elif d == '.need':                                    # .need condition: this program only works like that
                if not evaluate(' '.join(t[1:]), names): raise AsmError('this program needs ' + ' '.join(t[1:]))
            elif d == '.pre': pre = evaluate(' '.join(t[1:]), names)
            elif d == '.timeout':                                 # .timeout expr all: every edge and choice, except those marked `idle` or `rdy`
                tall = t[-1] == 'all'; tmo = evaluate(' '.join(t[1:len(t) - tall]), names)
            elif d == '.tag': prog.tags[t[1]] = evaluate(t[2], names)
            elif d == '.line':      # .line table=0x... stuff=5 ones toggle crcinv pb=1 lv=1
                for f in t[1:]:
                    k, _, v = f.partition('=')
                    if k == 'table': ltab = evaluate(v, names)
                    elif k in lcfg: lcfg[k] = evaluate(v, names) if v else 1
                    else: raise AsmError(f'unknown .line option {k}')
            elif d == '.crc':       # .crc width poly
                w, p = evaluate(t[1], names), evaluate(t[2], names)
                crc = (w, p << (32 - w) & 0xFFFFFFFF)
                names['CRCONES'] = 0xFFFFFFFF << (32 - w) & 0xFFFFFFFF
            elif d.startswith('.'): raise AsmError(f'unknown directive {d}')
            else: body.append((no, line, t))
        except (AsmError, IndexError, ValueError) as e:
            raise AsmError(f'line {no}: {e}: {raw.strip()}') from None
    if cond: raise AsmError('.if without .endif')
    if params: raise AsmError(f'unknown parameters: {", ".join(params)}')

    out = []           # (lineno, text, function(labels) -> word)
    tnames = {n: i for i, (n, _) in enumerate(times)}

    def emit(no, text, f): out.append((no, text, f))
    def setw(reg, v):
        top = {'pre': 255, 'l0': 256, 'l1': 256}.get(reg) or (0xFFFF if reg in ('k0', 'k1', 'k2', 'k3', 'tmo') else None)
        if top and not 0 <= v <= top: raise AsmError(f'{v} does not fit into {reg} (0 to {top})')      # 256 loops = 0
        return 10 << 28 | DST[reg] << 24 | (v & 0xFFFF)
    def auto(reg, v): emit(0, f'set {reg} {v}', lambda L, w=setw(reg, v): w)
    for i, (n, v) in enumerate(times): auto(f'k{i}', v)
    if pre: auto('pre', pre)
    if tmo is not None: auto('tmo', tmo)
    if crc: auto('polyh', crc[1] >> 16); auto('polyl', crc[1])
    if ltab is not None: auto('ltab', ltab)
    lc = lcfg['stuff'] | lcfg['ones'] << 3 | lcfg['toggle'] << 4 | lcfg['crcinv'] << 5 | lcfg['pb'] << 6 | lcfg['lv'] << 7
    if lc: auto('lcfg', lc)
    if grd & strm: raise AsmError('.guard and .stretch do not go together')
    if od or strm or take or grd: auto('pins', od | take << 4 | strm << 8 | grd << 12)

    def pin(s):
        if s not in prog.pins: raise AsmError(f'unknown pin {s!r}')
        return prog.pin(s)

    def lvl(s): return evaluate(s, names) & 1

    def ts(s):
        m = re.fullmatch(r'@(\w+)(?:/([1248]))?', s)
        if m and m.group(1) in tnames:
            return 256 | {None: 0, '1': 0, '2': 1, '4': 2, '8': 3}[m.group(2)] << 2 | tnames[m.group(1)]
        v = evaluate(s[1:], names)
        if not 0 <= v <= 255: raise AsmError(f'time {v} needs a .time constant (more than 255)')
        return v

    def limit(o, tv):
        """the tmo bit of an edge or choice"""
        if 'idle' in o and not tall: raise AsmError('`idle` only means something after .timeout ... all')
        on = 'tmo' in o or (tall and not 'idle' in o and not 'rdy' in o)
        if on and tmo is None: raise AsmError('`tmo` needs a .timeout')
        at = tv & 255 if not tv & 256 else times[tv & 3][1] >> (tv >> 2 & 3)
        if on and tall and at >= tmo: raise AsmError(f'the timeout ({tmo}) comes before the time of this step ({at}): mark it `idle` or use a longer .timeout')
        return on

    def options(toks, allowed, mark=None):
        """-> (dict of options, ts value)"""
        o = {}; tv = 0; i = 0
        while i < len(toks):
            k = toks[i]
            if k.startswith('@') and k.endswith('!'):      # may never start late
                if mark is None: raise AsmError('this instruction has no ! mark')
                tv = ts(k[:-1]) | 1 << mark
            elif k.startswith('@'): tv = ts(k); tv |= (strict and tv > 0 and mark is not None) << (mark or 0)
            elif k == 'loop' and 'loop' in allowed: o['loop'] = (toks[i + 1], toks[i + 2]); i += 2
            else:
                n, _, v = k.partition('=')
                if n not in allowed: raise AsmError(f'unknown option {k!r}')
                o[n] = v if v else True
            i += 1
        return o, tv

    def loopbits(o):
        if 'loop' not in o: return 0, None
        r, lab = o['loop']
        if r not in ('l0', 'l1'): raise AsmError('loop needs l0 or l1')
        return (1 if r == 'l0' else 2) << 18, lab

    def withlab(w, lab):
        if lab is None: return lambda L: w
        def f(L):
            if lab not in L: raise AsmError(f'unknown label {lab!r}')
            return w | L[lab] << 9
        return f

    def owners(toks):
        """A:pin B:pin"""
        w = 0; rest = []
        for x in toks:
            m = re.fullmatch(r'([AB]):(\w+)', x)
            if m: w |= (1 << 27 | pin(m.group(2)) << 25) if m.group(1) == 'A' else (1 << 24 | pin(m.group(2)) << 22)
            else: rest.append(x)
        return w, rest

    for no, line, t in body:
        try:
            while t and t[0].endswith(':'):
                lab = t[0][:-1]
                if lab in prog.labels: raise AsmError(f'label {lab} used twice')
                prog.labels[lab] = len(out); t = t[1:]
            if not t: continue
            op, a = t[0], t[1:]
            if op == 'edge':
                o, tv = options(a[3:], ('rdy', 'tmo', 'idle', 'keep', 'loop'), 17); lb, lab = loopbits(o)
                w = 1 << 28 | OWN[a[0]] << 26 | pin(a[1]) << 24 | lvl(a[2]) << 23 | ('rdy' in o) << 22 | limit(o, tv) << 21 | ('keep' in o) << 20 | lb | tv
                emit(no, line, withlab(w, lab))
            elif op == 'tick':
                o, tv = options(a, ('keep', 'loop'), 17); lb, lab = loopbits(o)
                emit(no, line, withlab(2 << 28 | ('keep' in o) << 20 | lb | tv, lab))
            elif op in ('bit', 'get'):
                ow, rest = owners(a)
                o, tv = options(rest, ('line', 'diff', 'crc', 'raw') + (('last', 'fold', 'arb') if op == 'get' else ()), 15 if op == 'bit' else 12)
                chip = 0 if o.get('line', True) is True else int(o['line'])
                w = (3 if op == 'bit' else 4) << 28 | ow | ('line' in o) << 21 | chip << 19 | ('diff' in o) << 18 | ('crc' in o) << 17 | ('raw' in o) << 16 | tv
                if op == 'get': w |= ('last' in o) << 15 | ('fold' in o) << 14 | ('arb' in o) << 13
                emit(no, line, withlab(w, None))
            elif op == 'choice':
                o, tv = options(a[4:], ('tmo', 'idle'))
                if a[1] == a[3]: raise AsmError('choice needs two different pins')
                emit(no, line, withlab(5 << 28 | OWN[a[0]] << 26 | pin(a[1]) << 24 | lvl(a[2]) << 23 | limit(o, tv) << 21 | pin(a[3]) << 19 | tv, None))
            elif op == 'load':
                o, _ = options(a[1:], ('fifo', 'imm', 'wait', 'rev', 'else', 'sel'))
                v = evaluate(str(o.get('imm', o.get('else', '0xFF'))), names) & 255
                w = 6 << 28 | OWN[a[0]] << 26 | ('imm' in o) << 25 | ('wait' in o) << 24 | ('rev' in o) << 23 | evaluate(str(o.get('sel', '0')), names) << 8 | v
                emit(no, line, withlab(w, None))
            elif op == 'push':
                s, _, v = a[0].partition('=')
                o, _ = options(a[1:], ('tag', 'rev', 'check'))
                tag = o.get('tag', '0'); tag = prog.tags[tag] if tag in prog.tags else evaluate(tag, names)
                w = 7 << 28 | tag << 24 | SRC[s] << 21 | ('rev' in o) << 20 | ('check' in o) << 19 | (evaluate(v, names) & 255 if v else 0)
                emit(no, line, withlab(w, None))
            elif op == 'jmp': emit(no, line, withlab(8 << 28, a[0]))
            elif op == 'loop': emit(no, line, withlab(8 << 28 | {'l0': 1, 'l1': 2}[a[0]] << 24, a[1]))
            elif op == 'jlast': emit(no, line, withlab(8 << 28 | {'l0': 1, 'l1': 2}[a[0]] << 24 | 1 << 23, a[1]))
            elif op in ('jif', 'jnot'):
                c = a[0]; w = 8 << 28 | (op == 'jnot') << 23
                if c.startswith('x.') or c.startswith('y.'): w |= 12 << 24 | pin(c[2:]) << 21 | (c[0] == 'y') << 20
                elif c.startswith('long'): w |= 11 << 24 | ts(c[4:])
                else: w |= COND[c] << 24
                emit(no, line, withlab(w, a[1]))
            elif op in ('jr', 'jrn'):    # jr r0 mask value label
                w = 9 << 28 | (a[0] == 'r1') << 27 | (op == 'jrn') << 26 | (evaluate(a[1], names) & 255) << 17 | (evaluate(a[2], names) & 255)
                emit(no, line, withlab(w, a[3]))
            elif op == 'set':
                if a[0] == 'crc':
                    v = evaluate(' '.join(a[1:]), names) & 0xFFFFFFFF
                    emit(no, line, withlab(setw('crch', v >> 16), None)); emit(no, line, withlab(setw('crcl', v), None))
                else: emit(no, line, withlab(setw(a[0], evaluate(' '.join(a[1:]), names)), None))
            elif op == 'drv':
                o, tv = options(a[3:], ('solo',), 20)
                emit(no, line, withlab(11 << 28 | OWN[a[0]] << 26 | pin(a[1]) << 24 | (2 if a[2] == 'z' else lvl(a[2])) << 22 | ('solo' in o) << 21 | tv, None))
            elif op == 'sys':
                w = 0
                for x in a:
                    n, _, v = x.partition('=')
                    w |= {'halt': 1, 'frame': 2, 'alert': 4, 'clr0': 8, 'clr1': 16, 'line': 32, 'untrack': 128, 'release': 1024, 'len0': 2048,
                          'len1': 4096, 'nibble': 8192, 'event': 16384, 'listen': 32768, 'fold0': 1 << 16, 'leno': 1 << 17, 'learn': 1 << 18}[n] if n != 'track' else 64 | pin(v) << 8
                emit(no, line, withlab(w, None))
            else: raise AsmError(f'unknown instruction {op!r}')
        except (AsmError, IndexError, ValueError, KeyError) as e:
            raise AsmError(f'line {no}: {type(e).__name__ if isinstance(e, KeyError) else ""} {e}: {line}') from None
    if len(out) > 256: raise AsmError(f'program has {len(out)} words, 256 fit')
    last = re.sub(r'^\s*(\w+:\s*)*', '', out[-1][1]).split()
    if last[:1] != ['jmp'] and not (last[:1] == ['sys'] and 'halt' in last): raise AsmError(f'the program can run off its end: the last line must be a jmp or sys halt, not: {out[-1][1].strip()}')
    for no, line, f in out:
        try: prog.words.append(f(prog.labels) & 0xFFFFFFFF)
        except AsmError as e: raise AsmError(f'line {no}: {e}') from None
        prog.lines.append((no, line))
    prog.times = dict(times)
    return prog


if __name__ == '__main__':
    js = '--json' in sys.argv; a = [x for x in sys.argv[1:] if x != '--json']
    p = assemble(open(a[0]).read(), **{k: evaluate(v, {}) for k, v in (x.split('=') for x in a[1:])})
    if js:                                                        # for host/bouncer.py. checksum: the word that the guard wants behind the program
        import json, zlib
        c = zlib.crc32(b''.join(w.to_bytes(4, 'big') for w in p.words)).to_bytes(4, 'little')
        print(json.dumps(dict(name=p.name, words=p.words, pins=p.pins, idle=p.idle, tags=p.tags, checksum=int.from_bytes(c, 'big')))); sys.exit()
    print(f'; {p.name}: {len(p.words)} words, pins {p.pins}, idle {p.idle:04b}, tags {p.tags}')
    for i, (w, (no, l)) in enumerate(zip(p.words, p.lines)): print(f'{i:02x}: {w:08x}  {l}')
