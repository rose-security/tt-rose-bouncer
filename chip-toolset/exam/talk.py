"""One conversation: two chips of the examinee on one bus, each with its own host. The judge looks at the wires and at what the chips report.
SPDX-License-Identifier: Apache-2.0"""
import os, random, time, zlib
from board import Board, Fault, Job, info, load_adapter
from wires import Bad, Wires
ROLES = ('controller', 'target')


class Lang:
    """A language. A subclass has: name, title, wires {name: kind}, cases [settings], stream (True: the frames of a report may be cut anywhere),
    and three functions: make(r, s) -> Talk, read(w, s) -> what is on the wires, and hold(w, s), the times. The text of the class is what the examinee reads."""
    name = title = ''; wires = {}; cases = [{}]; stream = False; checked = False       # checked: the language has a checksum, so nothing wrong may be reported

    def make(s, r, c): raise NotImplementedError
    def read(s, w, c): raise NotImplementedError
    def hold(s, w, c): pass
    def bus(s, c): return s.wires


class Talk:
    """a, b: the frames that the controller and the target send. hear_a, hear_b: the frames that they must report. wire: what the reader must find.
    us: how long it takes on the wires. pause: microseconds between two frames of the controller."""
    def __init__(s, a, b, hear_a, hear_b, wire, us, pause=0): s.a, s.b, s.hear, s.wire, s.us, s.pause = a, b, (hear_a, hear_b), wire, us, pause


def flat(frames, stream):
    try: f = [[int(x) for x in f] for f in frames]
    except (TypeError, ValueError): return ['no numbers']
    return [x for y in f for x in y] if stream else f


def pick_clock(c, top, clocks):
    """the clock of the chips in this case, in MHz: the wish of the language, inside of what the chip allows. 'max' = the fastest clock of the chip"""
    lo, hi = clocks or (min(6, top), top); w = c.get('clock', 'max'); return hi if w == 'max' else min(max(w, lo), hi)


def first_difference(got, want, what):
    i = next((i for i, (p, q) in enumerate(zip(got, want)) if p != q), min(len(got), len(want)))
    return f'{what} {i + 1} of {len(want)}: got {str(got[i:i + 3])[:160]}, want {str(want[i:i + 3])[:160]}'


class Meeting:
    """two chips on one bus, ready to talk"""
    def __init__(s, folder, lib, L, case, seed, clock_error=0.005, change=None):
        s.L, s.r = L, random.Random(zlib.crc32(f'{seed} {L.name} {case}'.encode()) ^ seed * 7919); c = {**L.cases[case], **(change or {})}; ad = [load_adapter(folder, x) for x in ROLES]
        s.clk = pick_clock(c, info(folder)['mhz'], getattr(ad[0], 'CLOCKS', None)); c.pop('clock', None)
        if 'divide' in c: c[c.pop('divide_what')] = s.clk * 1e6 / c.pop('divide')                 # speed test: so many clocks for each bit
        s.c = c; err = clock_error if isinstance(clock_error, tuple) else [s.r.uniform(-clock_error, clock_error) for _ in ROLES]
        s.B = B = Board(lib, s.r.getrandbits(30)); s.x = []
        for n, k in L.bus(c).items(): B.wire(n, k)
        for i in (0, 1):
            if not isinstance(getattr(ad[i], 'HOST', None), dict): raise Fault('adapter.py has no HOST')
            B.chip(s.clk * (1 + err[i]), ad[i].HOST, 0 if getattr(L, 'same_clock', False) else None)
        for i, role in enumerate(ROLES): j = Job(language=L.name, role=role, clock_mhz=s.clk, **c); x = ad[i].Chip(); B.connect(i, x.pins(j)); s.x.append((x, j, B.hosts[i]['host']))
        B.power(); s.start()

    def start(s):
        res = s.B.together({i: x.start(h, j) for i, (x, j, h) in enumerate(s.x)}, s.B.us - s.B.t0 + 60000)
        for i in (0, 1):
            if i not in res: raise Fault(f'{ROLES[i]}: start() was not ready after 60 ms')
        s.B.run(2)

    def forget(s): s.B.together({i: x.forget(h) for i, (x, j, h) in enumerate(s.x)}, s.B.us - s.B.t0 + 20000)

    def talk(s, T, noise=(), limit=3.0):
        """-> the reports of both sides. The exam listens a little longer than needed: a chip that says too much is wrong too."""
        B, L = s.B, s.L; got = [[], []]; sent = [False, False]; want = [flat(h, L.stream) for h in T.hear]; bits = max(T.us, 20); mark = [None]; have = lambda k: flat(got[k], L.stream)
        def quiet():
            if mark[0] is None: mark[0] = B.us
            return B.us - mark[0] > max(20, bits / 12)
        async def one(k, frames, first):
            x, j, h = s.x[k]; step = max(2, min(bits / 300, 200))
            if first: await h.wait(first)
            for f in frames:
                await x.send(h, [list(f)]); got[k].extend(await x.receive(h) or [])
                if T.pause and k == 0: await h.wait(T.pause)
            sent[k] = True
            while True:
                got[k].extend(await x.receive(h) or []); await h.wait(step)
                if not noise and all(sent) and all(len(have(q)) >= len(want[q]) for q in (0, 1)) and quiet(): break
        total = max(T.us, T.pause * len(T.a)) + T.pause; B.clear(); head = max(50, 800 / s.clk)       # the target gets its data first
        for w, at, us in noise: B.spike(w, head + at, us)
        try: B.together({1: one(1, T.b, 0), 0: one(0, T.a, head)}, B.us - B.t0 + head + total * (1.2 if noise else limit) + (0 if noise else 1500 + 4000 / s.clk))
        except Fault: raise
        except Exception as e:
            if os.environ.get('EXAM_DEBUG'): raise
            raise Fault(f'the adapter stopped: {type(e).__name__}: {e}')
        return [have(0), have(1)], want

    def judge(s, T, got, want):
        """-> {who: [problems]}"""
        out = dict(controller=[], target=[], wire=[]); B = s.B; w = s.w = Wires(B.trace(), B.names[:B.nw], B.us)
        for k, role in enumerate(ROLES):
            if got[k] != want[k]: out[role].append(first_difference(got[k], want[k], 'report'))
        if B.fights: out['wire'].append(f'{B.fights} times both sides pushed against each other')
        try:
            seen = s.L.read(w, s.c)
            if seen != T.wire: out['wire'].append(first_difference(seen, T.wire, 'the reader, part'))
            s.L.hold(w, s.c)
        except Bad as e: out['wire'].append(str(e))
        except (IndexError, ValueError, StopIteration, ZeroDivisionError, OverflowError) as e: out['wire'].append(f'the reader lost the signal ({type(e).__name__}: {e})')
        return out


def converse(folder, lib, L, case, seed, clock_error=0.005, change=None):
    """one language, one setting -> dict(controller=[problems], target=[problems], wire=[problems], ...). A problem on the wires counts for both roles."""
    t0 = time.time(); m = None
    try: m = Meeting(folder, lib, L, case, seed, clock_error, change); T = L.make(m.r, m.c); out = m.judge(T, *m.talk(T)); out['raw'] = m.w
    except Fault as e: out = dict(controller=[], target=[], wire=[str(e)])
    except Exception as e:
        if os.environ.get('EXAM_DEBUG'): raise
        out = dict(controller=[], target=[], wire=[f'the adapter stopped: {type(e).__name__}: {e}'])
    out.update(seconds=time.time() - t0, clock=m.clk if m else 0, time=m.w.end - m.w.start if m and hasattr(m, 'w') else 0, used=m.B.cycles if m else 0); return out


def after_noise(folder, lib, L, case, seed):
    """a conversation with 1 to 6 spikes on the wires, a pause, then the same language without spikes, with new data.
    -> 0: right at once, 1: right in the second conversation, 2: right after start() has run again, 3: never"""
    try:
        m = Meeting(folder, lib, L, case, seed, getattr(L, 'error', 0.005)); r = m.r; T = L.make(r, m.c); wires = list(L.bus(m.c)); span = max(T.us, T.pause * len(T.a))
        got, want = m.talk(T, [(r.choice(wires), r.uniform(0, span), 0.03 * (T.us / 0.6) ** r.random()) for _ in range(r.randint(1, 6))])
        lie = [f for g, w in zip(got, want) for f in g if f not in w]
        if L.checked and lie: return 3, f'reported a frame that the exam never sent: {lie[0]}'
        for k in range(3):
            m.B.run(max(T.us, 200)); m.forget()
            if k == 2: m.start()
            T = L.make(r, m.c); got, want = m.talk(T)
            if got == want: return k, ''
        return 3, 'never right again'
    except Fault as e: return 3, str(e)
    except Exception as e:
        if os.environ.get('EXAM_DEBUG'): raise
        return 3, f'{type(e).__name__}: {e}'
