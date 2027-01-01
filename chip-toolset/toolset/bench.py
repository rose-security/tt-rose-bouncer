"""bench.py: attack a finished chip through its pins. Two chips, their hosts, and a free hand that can pull every wire.   SPDX-License-Identifier: Apache-2.0

  import os; os.environ['PROJECT'] = '/path/to/a/copy/of/the/project'      # and EXAM = the folder of the exam, if it is not next to the toolset
  from bench import Bench
  b = Bench('spi', dict(mode=0, speed=1000000)); b.start()
  b.spike('cs', 20, 0.03)                                                 # 20 us from now, 30 ns long
  print(b.pump(2500, {0: [[1, 2], [3, 4]], 1: [[0xA1, 0xA2], [0xA3, 0xA4]]}))   # both hosts send and collect for 2500 us -> the reports of both sides
  b.forget([0]); b.start_one(1)                                           # 0 = controller, 1 = target
  async def hand(h): await h.play(['cs'], [(5000, 0), (100, None)])       # nanoseconds, level. None = let go
  b.pump(500, {}, hand)

`python3 bench.py PROJECT LANGUAGE [RUNS]` = a first round of simple attacks: spikes, `forget` at many moments, a sleeping host.
The rules of the language bind you too (LANGUAGES.md): PAUSE = microseconds between two frames of the controller, LEAD = the target gets its data so much earlier."""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__)); sys.dont_write_bytecode = True
if __name__ == '__main__' and len(sys.argv) > 2: os.environ['PROJECT'] = sys.argv[1]
F = os.path.realpath(os.path.expanduser(os.environ.get('PROJECT', '.'))); sys.path.insert(0, os.path.expanduser(os.environ.get('EXAM', HERE + '/../exam')))
import random, board, talk, known  # noqa: E402
if __name__ == '__main__': board.polite()
L = {l.name: l for l in known.ALL}; PAUSE = 120; LEAD = 50


class Bench:
    def __init__(s, lang, case=None, mhz=None, seed=1, err=(0.003, -0.004), model=False):
        s.L = L[lang]; c = dict(s.L.cases[0] if case is None else case); w = c.pop('clock', 'max'); s.c = c; top = board.info(F)['mhz']; s.lib = board.build_model(F) if model else board.build(F)
        ad = [board.load_adapter(F, f'b{i}') for i in (0, 1)]; s.mhz = mhz or talk.pick_clock({'clock': w}, top, getattr(ad[0], 'CLOCKS', None)); s.B = B = board.Board(s.lib, seed); s.x = []
        for n, k in s.L.bus(c).items(): B.wire(n, k)
        for i in (0, 1): B.chip(s.mhz * (1 + err[i]), ad[i].HOST)
        for i, role in enumerate(talk.ROLES): j = board.Job(language=lang, role=role, clock_mhz=s.mhz, **c); x = ad[i].Chip(); B.connect(i, x.pins(j)); s.x.append((x, B.hosts[i]['host'], j))
        B.power(); ws = list(s.L.bus(c)); [board.SIG.__setitem__(w, 16) for w in ws]     # the free hand: after power(), because it has no chip
        k = B.l.px_host(B.h, (board.I * len(ws))(*[B.net(w) for w in ws]), len(ws), 0, 0, 7); B.hosts.append(dict(names=ws, drive=0, val=0, host=board.Host(ws), mhz=s.mhz)); s.hand = B.hosts[k]['host']; B.clear()
    def do(s, tasks, us): return s.B.together(tasks, s.B.us - s.B.t0 + us)
    def start(s, who=(0, 1)):
        if len(s.do({i: s.x[i][0].start(s.x[i][1], s.x[i][2]) for i in who}, 60000)) < len(who): raise board.Fault('start() was not ready after 60 ms')
    def start_one(s, i): s.start([i])
    def forget(s, who=(0, 1)):
        if len(s.do({i: s.x[i][0].forget(s.x[i][1]) for i in who}, 20000)) < len(who): raise board.Fault('forget() was not ready after 20 ms')
    def spike(s, wire, at, us): s.B.spike(wire, at, us)
    def trace(s): return s.B.trace()
    def pump(s, us, sends={}, hand=None, sleep=()):
        """-> [reports of the controller, reports of the target]. sleep: hosts that do not collect. s.done[i]: has side i got rid of all its frames?"""
        got = [[], []]; s.done = [False, False]
        async def one(i):
            x, h, _ = s.x[i]
            if i == 0: await h.wait(LEAD)
            for f in sends.get(i, []):
                await x.send(h, [list(f)]); i in sleep or got[i].extend(await x.receive(h) or [])
                if i == 0: await h.wait(PAUSE)
            s.done[i] = True
            while True: i in sleep or got[i].extend(await x.receive(h) or []); await h.wait(max(1, us / 400))
        t = {0: one(0), 1: one(1), **({2: hand(s.hand)} if hand else {})}; s.do(t, us); return got


def first_round(lang, runs=40):
    """Five attacks. "quiet" and "cut" must be right at once. "one" (only one side forgets, then sending at once): old data may come first, the new data has to follow.
    After "spike" and "sleep" one transfer may be lost, the next one has to be right by itself. A note is no fault yet: some languages cannot do better, look at it."""
    global PAUSE
    breaks = {}; notes = {}; n = 0
    for c in range(len(L[lang].cases)):
        for k in range(runs):
            b = Bench(lang, L[lang].cases[c], seed=k + 1); r = random.Random(k); n += 1; wires = list(b.L.bus(b.c)); fl = lambda g: talk.flat(g, b.L.stream)
            def talks(hand_in=None, late=False, **kw):
                """one normal conversation -> right or wrong"""
                global PAUSE
                T = b.L.make(r, b.c); PAUSE = max(T.pause, 1); hand_in and hand_in(T); got = b.pump(max(T.us, T.pause * len(T.a)) * 2 + 1500 + 4000 / b.mhz, {0: T.a, 1: T.b}, **kw); return all((fl(g)[-len(fl(w)):] if late and w else fl(g)) == fl(w) for g, w in zip(got, T.hear))
            T = b.L.make(r, b.c); PAUSE = max(T.pause, 1); span = max(T.us, T.pause * len(T.a)); d = {0: T.a, 1: T.b}; b.start(); b.B.run(200)
            kind = ('quiet', 'cut', 'one', 'spike', 'sleep')[k % 5]
            if kind == 'quiet': w = wires[k // 5 % len(wires)]; at = r.uniform(5, LEAD - 5); what = f'30 ns spike on {w} while nothing is sent, {LEAD - at:.0f} us before the first frame'; ok = talks(lambda T: b.spike(w, at, .03))
            elif kind == 'cut': at = LEAD + r.uniform(0, span); what = f'forget of both sides after {at:.1f} us, then sending at once'; b.pump(at, d); b.forget(); ok = talks()
            elif kind == 'one': who = k // 5 % 2; at = LEAD + r.uniform(0, span); what = f'forget of side {who} after {at:.1f} us, then sending at once'; b.pump(at, d); b.forget([who]); ok = talks(late=True)
            elif kind == 'spike': w = r.choice(wires); at = r.uniform(0, span); us = r.choice([.03, .1, .3, 1]); what = f'spike on {w} at {at:.1f} us, {us} us long'; b.spike(w, LEAD + at, us); b.pump(span * 1.5 + 500, d); talks(); ok = talks()
            else: who = k // 5 % 2; what = f'host {who} did not collect'; b.pump(span * 1.5 + 500, d, sleep=[who]); b.pump(500); talks(); ok = talks()
            if ok: continue
            b.B.run(max(span, 200)); b.forget(); b.B.run(max(span, 200)); again = talks(); (breaks if kind in ('quiet', 'cut') or not again else notes).setdefault(kind + ('' if again else ', not even right after forget'), []).append(f'{b.c} seed {k + 1}: {what}')
    for t, d in (('BREAK', breaks), ('note, right only after forget', notes)):
        for kind, x in d.items(): print(f'{t}: {lang}, {kind}, {len(x)} times, for example {x[0]}')
    print(f'{lang}: {sum(map(len, breaks.values()))} breaks, {sum(map(len, notes.values()))} notes in {n} attacks'); return len(breaks)


if __name__ == '__main__':
    if len(sys.argv) < 3: sys.exit(__doc__)
    sys.exit(1 if sum(first_round(x, *map(int, sys.argv[3:4])) for x in sys.argv[2].split(',')) else 0)
