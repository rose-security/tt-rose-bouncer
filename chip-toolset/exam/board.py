"""The board of the exam: two chips of the examinee, the wires between them, one host computer for each chip.
Nothing in here knows what is inside a chip.   SPDX-License-Identifier: Apache-2.0"""
import netlist
import ctypes as C, hashlib, importlib.util, os, random, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
U, P, I, W = C.c_uint64, C.c_void_p, C.c_int, C.c_uint32
SIG = {**{f'ui{i}': i for i in range(8)}, **{f'uo{i}': 8 + i for i in range(8)}, **{f'uio{i}': 16 + i for i in range(8)}}
CACHE = os.environ.get('EXAM_CACHE', os.path.join(tempfile.gettempdir(), 'chip-exam'))


class Fault(Exception):
    """the examinee did something that the exam does not allow"""


# ---------------------------------------------------------------- the folder of the examinee
def info(folder):
    """the few things the exam needs from info.yaml, read without a yaml library"""
    t = open(os.path.join(folder, 'info.yaml')).read(); g = lambda k: (re.search(rf'^\s*{k}:\s*"?([^"#\n]+?)"?\s*(#.*)?$', t, re.M) or [None, ''])[1].strip()
    m = re.search(r'^\s*source_files:\s*\n((?:\s*(?:-.*|#.*)?\n)+)', t, re.M); src = re.findall(r'^\s*-\s*"?([^"#\n]+?)"?\s*(?:#.*)?$', m[1], re.M) if m else []
    return dict(top=g('top_module'), mhz=float(g('clock_hz') or 0) / 1e6, tiles=g('tiles'), src=src, title=g('title'))


def load_adapter(folder, tag):
    """a fresh copy of adapter.py for every chip: two chips cannot talk to each other through Python"""
    f = os.path.join(folder, 'adapter.py')
    if not os.path.exists(f): raise Fault(f'{folder} has no adapter.py, see EXAM.md')
    sp = importlib.util.spec_from_file_location(f'adapter_{tag}', f); m = importlib.util.module_from_spec(sp)
    here = os.path.abspath(folder); add = here not in sys.path; before = set(sys.modules)
    if add: sys.path.insert(0, here)
    try: sp.loader.exec_module(m)
    finally:
        if add: sys.path.remove(here)
        for k in set(sys.modules) - before:                             # the examinee's own modules are loaded anew for the other chip
            if os.path.realpath(getattr(sys.modules[k], '__file__', None) or '/').startswith(os.path.realpath(folder) + os.sep): del sys.modules[k]
    return m


def polite():
    """start this program again with low priority: a layout that runs beside it is up to 40 times slower otherwise"""
    if os.environ.get('CHIP_POLITE'): return
    os.environ['CHIP_POLITE'] = '1'; me = [sys.executable, *sys.orig_argv[1:]]
    if shutil.which('taskpolicy'): sys.stdout.flush(); os.execvp('taskpolicy', ['taskpolicy', '-c', 'utility', *me])
    os.nice(10)


def src_hash(folder):
    """the finger print of the chip: every file in src/ and info.yaml"""
    h = hashlib.sha256(); top = os.path.join(folder, 'src')
    for d, dirs, fs in os.walk(top, followlinks=True):
        dirs.sort()
        for f in sorted(fs):
            if f.startswith('.'): continue
            p = os.path.join(d, f); h.update(os.path.relpath(p, top).encode() + b'\0' + open(p, 'rb').read() + b'\0')
    h.update(open(os.path.join(folder, 'info.yaml'), 'rb').read()); return h.hexdigest()[:16]


def build(folder, jobs=5, net=None):
    """compile the chip (Verilator) -> path of the library. The result is kept until the chip changes. net: (run, PDK folder) = the finished netlist of this layout instead of the Verilog"""
    i = info(folder); a = load_adapter(folder, 'build'); defs = [f'-D{d}' for d in getattr(a, 'SIM_DEFINES', [])]
    src = [os.path.join(folder, 'src', f) for f in i['src']] + [os.path.join(folder, f) for f in getattr(a, 'SIM_FILES', [])]
    if net:
        os.makedirs(CACHE, exist_ok=True); defs = ['-DSYNTHESIS', '-DFUNCTIONAL']; d = os.path.join(CACHE, 'net-' + hashlib.sha256(os.path.realpath(net[0]).encode()).hexdigest()[:12]); os.makedirs(d, exist_ok=True)
        try: src = list(netlist.write(net[0], d, net[1]))
        except (OSError, KeyError, ValueError, IndexError) as e: raise Fault(f'the finished netlist cannot be simulated: {type(e).__name__}: {e}') from None
    cpp = os.path.join(HERE, 'pins.cpp'); key = hashlib.sha256((('netlist' if net else src_hash(folder)) + ' '.join(defs) + i['top'] + open(cpp).read() + ''.join(open(f).read() for f in src)).encode()).hexdigest()[:16]
    out = os.path.join(CACHE, key); lib = os.path.join(out, 'dut.so')
    if os.path.exists(lib): return lib
    os.makedirs(CACHE, exist_ok=True); tmp = tempfile.mkdtemp(dir=CACHE, prefix='new-')
    def do(cmd):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode: shutil.rmtree(tmp, ignore_errors=True); raise Fault('the chip does not compile:\n' + (r.stdout + r.stderr)[-3000:])
    try:
        do(['verilator', '--cc', '--build', '-j', str(jobs), '-O3', '--x-initial', 'unique', '--x-assign', 'unique', '-Wno-fatal', '-Wno-lint', '-CFLAGS', '-fPIC -O2 -std=c++17', '--prefix', 'Vdut', '--Mdir', tmp + '/obj',
            '--top-module', i['top'], '-I' + os.path.join(folder, 'src'), *defs, *src])
        vr = subprocess.run(['verilator', '--getenv', 'VERILATOR_ROOT'], capture_output=True, text=True).stdout.strip()
        do(['c++', '-std=c++17', '-O2', '-fPIC', '-shared', '-o', tmp + '/dut.so', cpp, '-I' + tmp + '/obj', f'-I{vr}/include', f'-I{vr}/include/vltstd', tmp + '/obj/libVdut.a', tmp + '/obj/libverilated.a', '-lpthread'])
        shutil.rmtree(tmp + '/obj')
        try: os.rename(tmp, out)
        except OSError: pass                                            # somebody else was faster
    finally: shutil.rmtree(tmp, ignore_errors=True)
    return lib


def build_model(folder):
    """the same for the examinee's model (model/model.hpp), so that programs can be tried before the chip is ready. See model/Vdut.h"""
    top = os.path.join(folder, 'model')
    if not os.path.exists(top + '/model.hpp'): raise Fault('there is no model/model.hpp')
    parts = [os.path.join(HERE, x) for x in ('pins.cpp', 'model/Vdut.h', 'model/verilated.h')] + [os.path.join(top, f) for f in sorted(os.listdir(top)) if f.endswith(('.hpp', '.h', '.inc'))]
    out = os.path.join(CACHE, 'model-' + hashlib.sha256(b'\0'.join(open(f, 'rb').read() for f in parts)).hexdigest()[:16]); lib = out + '/dut.so'
    if os.path.exists(lib): return lib
    os.makedirs(out, exist_ok=True); tmp = f'{out}/new{os.getpid()}.so'
    r = subprocess.run(['c++', '-std=c++17', '-O2', '-fPIC', '-shared', '-o', tmp, parts[0], '-I' + os.path.join(HERE, 'model'), '-I' + top], capture_output=True, text=True)
    if r.returncode: raise Fault('the model does not compile:\n' + r.stderr[-3000:])
    os.replace(tmp, lib); return lib


_libs = {}
def _lib(path):
    if path in _libs: return _libs[path]
    l = C.CDLL(path); pu, pw = C.POINTER(U), C.POINTER(W)
    for n, r, a in [('new', P, [I]), ('free', None, [P]), ('chip', I, [P, U, U, W]), ('reset', None, [P, I, I]), ('conn', None, [P, I, I, I, I]), ('wires', None, [P, U, U, U]), ('rise', None, [P, I, U]), ('slack', None, [P, U]),
                    ('host', I, [P, C.POINTER(I), I, W, W, U]), ('play', None, [P, I, pw, pw, pu, I]), ('got', I, [P, I, pw]), ('spike', None, [P, U, U, I]), ('trace', None, [P, I]), ('tlen', C.c_size_t, [P]), ('tget', None, [P, pu]),
                    ('time', U, [P]), ('nets', U, [P]), ('fights', U, [P]), ('cycles', U, [P]), ('run', I, [P, U])]:
        f = getattr(l, 'px_' + n); f.restype = r; f.argtypes = a
    _libs[path] = l; return l


# ---------------------------------------------------------------- what the adapter gets: a host computer, and the job
class _Ask:
    def __init__(s, *a): s.a = a
    def __await__(s): return (yield s.a)


class Host:
    """The host computer of one chip. It sees and moves only the pins that the adapter lists in HOST.
    Every call takes time on the board. A step may last up to 20 % longer than asked (a real host has other work too), never shorter."""
    __slots__ = ('time', 'pins')

    def __init__(s, pins): s.time = 0.0; s.pins = tuple(pins)          # time: microseconds since the reset

    async def play(s, pins, rows, read=None):
        """rows: (nanoseconds, level of the first pin, level of the second pin, ...). Each row sets the pins, then waits.
        Levels: 0, 1, or None = let go. -> for every row the level of the pin `read` at the end of the row (read: a name, or a list of names -> tuples)"""
        return await _Ask('play', tuple(pins), rows, read)

    async def set(s, **levels):
        """host.set(ui0=1, ui1=0): takes 10 ns"""
        await _Ask('play', tuple(levels), [(10, *levels.values())], None)

    async def get(s, pin): return (await _Ask('play', (), [(10,)], pin))[0]

    async def wait(s, us): await _Ask('play', (), [(us * 1000,)], None)


class Job:
    """What the exam wants: language (name), role ('controller' or 'target'), clock_mhz of this chip, and the settings of the language, for example job.baud"""
    def __init__(s, **k): s.__dict__.update(k)
    def __repr__(s): return 'Job(' + ', '.join(f'{k}={v!r}' for k, v in s.__dict__.items()) + ')'


# ---------------------------------------------------------------- the board
class Board:
    def __init__(s, lib, seed): s.l = _lib(lib); s.h = s.l.px_new(seed & 0x7FFFFFFF); s.names = []; s.hosts = []; s.r = random.Random(seed); s.pull = 0; s.t0 = 0; s.soft = 0

    def __del__(s):
        try: s.l.px_free(s.h)
        except Exception: pass

    def net(s, n):
        if n not in s.names: s.names.append(n); assert len(s.names) <= 64
        return s.names.index(n)

    @property
    def us(s): return s.l.px_time(s.h) / 1e6

    def wire(s, name, kind):
        """kind: 'up' or 'down' = rests at this level (a weak resistor); 'od:300' = open drain, a released wire needs 300 ns to get high"""
        k = s.net(name)
        if kind != 'down': s.pull |= 1 << k
        if kind.startswith('od'): s.l.px_rise(s.h, k, round(float(kind[3:] or 0) * 1000)); s.soft |= 1 << k
        s.nw = k + 1

    def chip(s, mhz, host, phase=None):
        """host: {pin: level at rest, or None if the host only reads it}. phase: when the clock begins, in picoseconds (without it: at random)"""
        inp = sum(1 << SIG[p] for p, v in host.items() if v and SIG[p] < 8)
        c = s.l.px_chip(s.h, round(5e5 / mhz), s.r.randrange(round(1e6 / mhz)) if phase is None else phase, inp); names = list(host); nets = [s.net(f'chip{c}.{p}') for p in names]
        for p, n in zip(names, nets): s.l.px_conn(s.h, c, SIG[p], n, 0)
        drive = sum(1 << i for i, p in enumerate(names) if host[p] is not None); val = sum(1 << i for i, p in enumerate(names) if host[p])
        k = s.l.px_host(s.h, (I * len(nets))(*nets), len(nets), drive, val, s.r.getrandbits(62)); assert k == c
        s.hosts.append(dict(names=names, drive=drive, val=val, host=Host(names), mhz=mhz)); return c

    def connect(s, chip, pins):
        for w, ps in pins.items():
            for p in ((ps,) if isinstance(ps, str) else ps):
                od = p.startswith('od:'); p = p[3:] if od else p
                if p not in SIG: raise Fault(f'pins(): there is no pin {p!r}')
                if p in s.hosts[chip]['names']: raise Fault(f'pins(): {p} belongs to the host')
                if w not in s.names[:s.nw]: raise Fault(f'pins(): this language has no wire {w!r}')
                s.l.px_conn(s.h, chip, SIG[p], s.net(w), od)

    def power(s):
        """the reset, then the chips run"""
        n = (1 << s.nw) - 1; s.l.px_wires(s.h, s.pull, n, ~0); s.l.px_slack(s.h, 200); s.run(40 / min(h['mhz'] for h in s.hosts))
        for i in range(len(s.hosts)): s.l.px_reset(s.h, i, 1)
        s.run(20 / min(h['mhz'] for h in s.hosts)); s.t0 = s.us

    def run(s, us):
        end = s.l.px_time(s.h) + round(us * 1e6)
        while s.l.px_run(s.h, end) >= 0: pass

    def _play(s, i, pins, rows, read):
        h = s.hosts[i]; nm = h['names']; n = len(rows)
        if not n: raise Fault('play() without rows')
        try: idx = [nm.index(p) for p in pins]
        except ValueError: raise Fault(f'the host tried to move {pins}, but HOST lists only {nm}') from None
        for p in pins:
            if SIG[p] >= 8 and SIG[p] < 16: raise Fault(f'the host cannot drive {p}, it is an output of the chip')
        d, v = h['drive'], h['val']; dr = (W * n)(); va = (W * n)(); dt = (U * n)()
        for j, r in enumerate(rows):
            for k, x in zip(idx, r[1:]):
                if x is None: d &= ~(1 << k)
                elif x: d |= 1 << k; v |= 1 << k
                else: d |= 1 << k; v &= ~(1 << k)
            dr[j] = d; va[j] = v; dt[j] = max(1000, round(r[0] * 1000))
        h['drive'], h['val'] = d, v; s.l.px_play(s.h, i, dr, va, dt, n); h['n'] = n
        if read is None: h['read'] = None
        else:
            try: h['read'] = nm.index(read) if isinstance(read, str) else [nm.index(p) for p in read]
            except ValueError: raise Fault(f'the host tried to read {read}, but HOST lists only {nm}') from None

    def _result(s, i):
        h = s.hosts[i]; r = h['read']; h['host'].time = s.us - s.t0
        if r is None: return None
        b = (W * h['n'])(); s.l.px_got(s.h, i, b)
        return [x >> r & 1 for x in b] if isinstance(r, int) else [tuple(x >> k & 1 for k in r) for x in b]

    def together(s, tasks, until):
        """run the hosts side by side until all are done or the time is over. tasks: {chip: coroutine} -> {chip: result} of those that finished"""
        live = dict(tasks); res = {}; end = round((until + s.t0) * 1e6)
        def step(i, x):
            try: q = live[i].send(x)
            except StopIteration as e: res[i] = e.value; del live[i]; return
            if not (isinstance(q, tuple) and q and q[0] == 'play'): raise Fault('the adapter may only wait for host.play, host.set, host.get and host.wait')
            s._play(i, *q[1:])
        for i in list(live): step(i, None)
        while live:
            i = s.l.px_run(s.h, end)
            if i < 0: break
            if i in live: step(i, s._result(i))
        for t in live.values(): t.close()
        return res

    # ---- what the readers get
    def clear(s): s.l.px_trace(s.h, 1); s.f0 = s.l.px_fights(s.h)
    def trace(s):
        n = s.l.px_tlen(s.h); b = (U * (2 * n))(); s.l.px_tget(s.h, b); return [(b[2 * i] / 1e6, b[2 * i + 1]) for i in range(n)]
    @property
    def fights(s): return s.l.px_fights(s.h) - s.f0
    @property
    def cycles(s): return s.l.px_cycles(s.h)
    def spike(s, wire, at, us): t = s.l.px_time(s.h); s.l.px_spike(s.h, t + round(at * 1e6), t + round((at + us) * 1e6), s.net(wire))
