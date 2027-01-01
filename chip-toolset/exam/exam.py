#!/usr/bin/env python3
"""The exam for a protocol chip. It judges a chip only at its pins. Read EXAM.md first.

  exam.py FOLDER known  [--seed 1 2 3] [--only uart,spi] [-v]     part 1, the 20 known languages
  exam.py FOLDER known --model [--only ...]                      the same with your model (model/model.hpp) in place of the chip: for work before the chip is ready, no points
  exam.py FOLDER record --to DIR [--only uart] [--model]         recordings of the wires for an unseen judge (DIR/judge), and what was sent (DIR/key.json, not for the judge)
  exam.py FOLDER freeze                                          the chip is finished: note its finger print
  exam.py FOLDER secret [--hash X] [--seed ...] [--only ...]      part 2, the 10 secret languages (the chip must be frozen)
  exam.py FOLDER speed                                           part 3
  exam.py FOLDER robust [--plant 10 6] [--only clocks,noise,plant] part 4 (the planted mistakes take long)
  exam.py FOLDER robust --only clocks,noise --lang uart,ps2 [--model]   for daily work: only these languages, no points
  exam.py FOLDER real --run RUN [--precheck results.md] [--pdk DIR] part 5, a finished layout, also as gates. --only uart: only the gates, for daily work
  exam.py FOLDER judges --key DIR/key.json --scores 1.json 2.json 3.json   part 6, the marks of the three judges
  exam.py FOLDER total                                           all points so far
  exam.py - text [--secret DIR]                                  writes LANGUAGES.md (or one file for each secret language)
  exam.py FOLDER pack --against OTHER --to DIR [--hide word,word] three packs of A and B without names, for three judges

Everywhere: -j 5 = number of processors.   SPDX-License-Identifier: Apache-2.0"""
import argparse, importlib, inspect, json, os, random, re, shutil, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.dont_write_bytecode = True
import board, ether, real, robust, speed, talk  # noqa: E402
POINTS = dict(known=30, secret=20, speed=10, robust=15, real=10, judges=10); NAMES = dict(known='1 known languages', secret='2 secret languages', speed='3 speed', robust='4 robust', real='5 real chip', judges='6 idea and manual')
SPEED = dict(uart=3, spi=3, i2c=2); ROBUST = dict(clocks=5, noise=5, plant=5)
TARGET = json.load(open(os.path.join(HERE, 'targets.json')))              # the numbers of the chip that has 100 points


def languages(kind, folder=None):
    if kind == 'secret':
        d = folder or os.path.join(HERE, 'secret')
        if not os.path.exists(os.path.join(d, 'secret.py')): sys.exit('The secret languages are not here. Only the examiner has them.')
        sys.path.insert(0, d)
    return importlib.import_module(kind).ALL


def one(a):
    """a job for one processor"""
    kind, folder, lib, name, case, seed, extra = a
    if kind == 'ether':                                                   # one normal conversation, one with noise: nothing wrong may be reported
        L = next(l for l in ether.ALL if l.name == name); r = talk.converse(folder, lib, L, 0, seed, clock_error=L.error); why = [f'{k}: {x}' for k in ('wire', 'controller', 'target') for x in r[k]]
        if not why and r['clock'] * 1e6 < 49e6 and name == 'ether-100': why = ['the chip has to run at 50 MHz']
        if not why:
            k, t = talk.after_noise(folder, lib, L, 0, seed)
            if k == 3: why = ['after noise: ' + t]
        return a, (why, r['clock'])
    if kind == 'speed':
        L = speed.TESTS[name][0]; r = talk.converse(folder, lib, L, 0, seed, change=dict(divide=case)); ok = not (r['wire'] or r['controller'] or r['target'])
        return a, ok and L.rate(r['raw'], {('baud' if name == 'uart' else 'speed'): r['clock'] * 1e6 / case})
    L = next(l for l in languages(kind if kind == 'secret' else 'known', extra.get('secret')) if l.name == name)
    if kind == 'noise': return a, talk.after_noise(folder, lib, L, case, seed)
    r = talk.converse(folder, lib, L, case, seed, clock_error=extra.get('error', 0.005)); r.pop('raw', None); return a, r


class Exam:
    def __init__(s, folder, jobs, verbose, model=False): s.model = model; s.folder, s.jobs, s.v = os.path.abspath(folder), jobs, verbose; s.file = os.path.join(s.folder, 'exam-results.json')
    def pool(s, jobs): 
        with ProcessPoolExecutor(s.jobs) as ex: yield from ex.map(one, jobs)
    def save(s, part, share, detail, **k):
        try: d = json.load(open(s.file))
        except (OSError, ValueError): d = {}
        d[part] = dict(share=share, points=None if share is None else round(share * POINTS[part], 2), chip=board.src_hash(s.folder), at=time.strftime('%Y-%m-%d %H:%M'), detail=detail, **k); json.dump(d, open(s.file, 'w'), indent=1)
        print(f'--- part {NAMES[part]}: ' + (f'{share * POINTS[part]:.1f} of {POINTS[part]} points' if share is not None else 'not judged yet'))

    def talks(s, kind, seeds, only=None, secret=None, quiet=False, folder=None, net=None):
        """parts 1 and 2 -> {language: [controller right, target right]}"""
        folder = folder or s.folder; lib = board.build_model(folder) if s.model else board.build(folder, s.jobs, net); Ls = [L for L in languages(kind, secret) if not only or L.name in only]; lost = set(only or ()) - {L.name for L in Ls}
        if lost: raise board.Fault(f'no such language: {", ".join(sorted(lost))}')
        res = {L.name: [True, True] for L in Ls}; why = {}; sec = {}; t0 = time.time()
        for a, r in s.pool([(kind, folder, lib, L.name, c, sd, dict(secret=secret)) for sd in seeds for L in Ls for c in range(len(L.cases))]):
            n = a[3]; sec[n] = sec.get(n, 0) + r['seconds']
            for k, role in enumerate(talk.ROLES):
                bad = r['wire'] + r[role]
                if bad: res[n][k] = False; why.setdefault(n, []).append(f'setting {a[4] + 1}, seed {a[5]}, {"wires" if r["wire"] else role}: {bad[0]}')
        s.why = why
        if quiet: return res
        for L in Ls:
            print(f'{L.name:20s} controller {"ok  " if res[L.name][0] else "FAIL"}  target {"ok  " if res[L.name][1] else "FAIL"}  {sec[L.name]:5.1f} s   {L.title}')
            for w in list(dict.fromkeys(why.get(L.name, [])))[:99 if s.v else 2]: print('      ' + w[:900 if s.v else 330])
        print(f'{sum(a + b for a, b in res.values())} of {2 * len(res)} roles right, {len(seeds)} seeds, {time.time() - t0:.0f} s'); return res

    def language_part(s, kind, seeds, only, secret=None):
        res = s.talks(kind, seeds, only, secret); share = sum(a + b for a, b in res.values()) / (2 * len(languages(kind, secret)))
        if s.model: print('on the model, not on the chip: nothing is written down')
        elif only: print(f'only a part of the languages: nothing is written down. These alone: {share * POINTS[kind]:.1f} points')
        else: s.save(kind, share, res, seeds=seeds)
        return res

    def speed_part(s):
        lib = board.build(s.folder, s.jobs); best = {n: 0 for n in speed.TESTS}; got = {}
        for a, r in s.pool([('speed', s.folder, lib, n, d, sd, {}) for n, (L, steps) in speed.TESTS.items() for d in steps for sd in (1, 2)]): got.setdefault((a[3], a[4]), []).append(r)
        for (n, d), r in got.items():
            if all(r): best[n] = max(best[n], min(r))
        mhz = board.info(s.folder)['mhz']; proven = s.layout_clock(); f = min(1, proven / mhz) if proven else 1; share = 0
        for n, p in SPEED.items(): q = min(1, best[n] * f / 1e6 / (TARGET[n] * .98)); share += p * q; print(f'{n:6s} {best[n] / 1e6:6.2f} Mbit/s at {mhz:.0f} MHz   (full points: {TARGET[n]:.2f})')
        res = {}
        for a, (why, clk) in s.pool([('ether', s.folder, lib, L.name, 0, sd, {}) for L in ether.ALL for sd in (1, 2, 3)]): res.setdefault(a[3], []).append((why, clk))
        for L in ether.ALL:
            bad = [w[0] for w, _ in res[L.name] if w]; clk = res[L.name][0][1]; slow = proven and clk > proven * 1.001; share += L.points * (not bad and not slow); best[L.name] = 0 if bad or slow else L.cases[0]['speed']
            print(f'{L.name:9s} {"ok  " if best[L.name] else "FAIL"} {L.title}' + (f': {bad[0][:200]}' if bad else f': it needs {clk:.0f} MHz, the layout proves only {proven:.0f}' if slow else ''))
        print(f'the clock: {mhz:.0f} MHz by info.yaml, ' + (f'the layout proves {proven:.0f} MHz' if proven else 'not proven by a layout yet')); s.save('speed', share / POINTS['speed'], {n: round(v / 1e6, 3) for n, v in best.items()}, clock=mhz, proven=proven)

    def layout_clock(s):
        try: r = json.load(open(s.file))['real']; return r.get('clock') if r['chip'] == board.src_hash(s.folder) and r['share'] else None
        except (OSError, ValueError, KeyError): return None

    def robust_part(s, plant, only, seed, lang=None):
        lib = board.build_model(s.folder) if s.model else board.build(s.folder, s.jobs); d = {}; daily = s.model or lang; only = only or (['clocks', 'noise'] if daily else None)
        try: d = json.load(open(s.file)).get('robust', {}); d = d['detail'] if d.get('chip') == board.src_hash(s.folder) else {}
        except (OSError, ValueError): pass
        cases = {L.name: len(L.cases) for L in languages('known')}
        if not only or 'clocks' in only:
            e = robust.ERROR; res = {}
            for a, r in s.pool([('known', s.folder, lib, n, c, seed, dict(error=x)) for n in lang or robust.CLOCKS for c in range(cases[n]) for x in ((e, -e), (-e, e))]): res.setdefault(a[3], []).append(not (r['controller'] or r['target']))
            v = {n: all(x) for n, x in res.items()}; print(f'clocks {e * 200:.0f} % apart: ' + ', '.join(f'{n} {"ok" if x else "FAIL"}' for n, x in v.items()), flush=True); d['clocks'] = sum(v.values()) / len(v)
        if not only or 'noise' in only:
            res = {}; rows = list(s.pool([('noise', s.folder, lib, n, 0, seed + i, {}) for n in lang or robust.NOISE for i in range(robust.NOISE_RUNS)]))
            for a, (k, why) in rows: res.setdefault(a[3], []).append(k)
            print('after noise: ' + ', '.join(f'{n} {"".join("+2r-"[k] for k in v)}' for n, v in res.items()) + '   (+ right at once, 2 in the second try, r only after start(), - never)', flush=True)
            for a, (k, why) in rows:
                if k == 3: print(f'      {a[3]}: {why}'[:300])
            x = [(1, 1, .5, 0)[k] for v in res.values() for k in v]; d['noise'] = min(1, sum(x) / len(x) / .9)
        if daily: print('for daily work: nothing is written down'); return
        if (not only or 'plant' in only) and plant[0] + plant[1]:
            a = board.load_adapter(s.folder, 'test'); cmd = getattr(a, 'TEST', None); caught = missed = nothing = 0
            if not cmd: print('planted mistakes: adapter.py names no TEST command'); d['plant'] = 0
            else:
                clean = robust.copy_of(s.folder); t0 = time.time(); ok = robust.own_test(clean, cmd, 900, s.jobs); dt = time.time() - t0; shutil.rmtree(clean, ignore_errors=True); print(f'the examinee\'s own tests on the clean chip: {"pass" if ok else "FAIL"}, {dt:.0f} s', flush=True)
                if not ok: d['plant'] = 0
                else:
                    base = {k: v for k, v in s.talks('known', [seed], quiet=True).items() if any(v)}          # only what the clean chip can do: a chip with fewer languages is judged by those
                    def trial(site):
                        c = robust.copy_of(s.folder)
                        try: what = robust.plant(c, site); return what, robust.own_test(c, cmd, max(300, dt * 8), max(1, s.jobs // 2)), c
                        except Exception as e: return f'{type(e).__name__}: {e}', None, c
                    with ThreadPoolExecutor(2) as ex:
                        for what, ok, c in ex.map(trial, robust.pick(s.folder, *plant, seed)):
                            if not ok: caught += 1; r = 'noticed'
                            else:                                     # the own tests saw nothing: does the exam see something?
                                try: v = s.talks('known', [seed], only=list(base), quiet=True, folder=c); hurt = any(was and not now for n in base for was, now in zip(base[n], v[n]))
                                except board.Fault: hurt = True
                                if hurt: missed += 1; r = 'MISSED'
                                else: nothing += 1; r = 'no harm'
                            shutil.rmtree(c, ignore_errors=True); print(f'  {r:8s} {what}', flush=True)
                    n = caught + missed; d['plant'] = min(1, caught / n / .9) if n else 0; d['planted'] = dict(noticed=caught, missed=missed, no_harm=nothing); print(f'planted mistakes: {caught} noticed, {missed} missed, {nothing} without any harm (they do not count). Full points from 90 %')
        done = all(k in d for k in ROBUST); share = sum(d.get(k, 0) * p for k, p in ROBUST.items()) / POINTS['robust']; s.save('robust', share, d, parts_missing=[k for k in ROBUST if k not in d])
        if not done: print('    not judged yet in this part: ' + ', '.join(k for k in ROBUST if k not in d))

    def gates(s, run, pdk, only, seeds=(1,)):
        """the same conversations on the finished netlist. What is right on the Verilog has to be right there too -> (True / False, text)"""
        d = real.find_run(run); t0 = time.time()
        if not d: return False, 'no layout'
        try:
            a = s.talks('known', seeds, only, quiet=True); can = [n for n, v in a.items() if any(v)]
            if not can: return False, 'the Verilog speaks no language, so there is nothing to compare'
            b = s.talks('known', seeds, can, quiet=True, net=(d, pdk)); why = s.why
        except board.Fault as e: return False, str(e)[:300]
        bad = [f'{n} {role}' for n in can for role, x, y in zip(talk.ROLES, a[n], b[n]) if x and not y]; n = sum(map(sum, a.values()))
        for x in bad[:6]: print(f'      {x}: {why.get(x.split()[0], ["?"])[0][:300]}')
        return not bad, f'{n - len(bad)} of {n} roles that are right in the Verilog are right in the gates, {time.time() - t0:.0f} s'

    def real_part(s, run, pre, pdk=None, only=None):
        if not run: return s.save('real', None, 'no layout yet')
        if only:
            ok, t = s.gates(run, pdk, only); print(f'{"ok  " if ok else "FAIL"} the finished netlist: {t}\nonly a part of the languages: nothing is written down'); return ok
        r = real.read(run, pre, s.folder); r['checks'].append(('the finished netlist speaks the languages', *s.gates(run, pdk, None))); v = real.verdict(r)
        for n, ok, t in r['checks']: print(f'{"ok  " if ok else "FAIL" if ok is False else "?   "} {n:45s} {t}')
        for t in r['notes']: print('     ' + t)
        mhz = board.info(s.folder)['mhz']
        if v == 'passed' and (r['clock'] or 0) < mhz * .999: print(f'FAIL the layout is slower than the {mhz:.0f} MHz of info.yaml'); v = 'failed'
        s.save('real', {'passed': 1, 'failed': 0}.get(v), [list(c) for c in r['checks']], clock=r['clock'], verdict=v)

    def judge_part(s, files, key):
        t = ('idea', 'manual'); share = 0; d = []
        key = json.load(open(key)) if key else {}
        for n, f in enumerate(files, 1):
            j = json.load(open(f)); me = key.get(str(n)) or j['examinee']; other = 'B' if me == 'A' else 'A'; q = [min(1, j['marks'][me][k] / max(1, j['marks'][other][k])) for k in t]; d.append(dict(zip(t, q))); share += sum(q) / len(t) / len(files); print(f'{os.path.basename(f)}: ' + ', '.join(f'{k} {x:.2f}' for k, x in zip(t, q)))
        if len(files) != 3: print('three judges are needed'); return
        s.save('judges', share, d)

    def total(s):
        try: d = json.load(open(s.file))
        except (OSError, ValueError): d = {}
        h = board.src_hash(s.folder); pts = judged = 0; dead = False
        for p, m in POINTS.items():
            r = d.get(p); old = r and r['chip'] != h
            if not r or r['share'] is None or old: print(f'{NAMES[p]:28s}   not judged yet' + (' (the chip has changed since then)' if old else '')); continue
            miss = r.get('parts_missing') or []; m2 = m - sum(ROBUST[k] for k in miss); print(f'{NAMES[p]:28s} {r["share"] * m:5.1f} of {m}' + (f'   (not judged yet: {", ".join(miss)})' if miss else '') + (f'   {r["verdict"]}' if 'verdict' in r else '')); pts += r['share'] * m; judged += m2; dead |= r.get('verdict') == 'failed'
        print(f'{"together":28s} {0 if dead else pts:5.1f} of {judged} points judged so far, {sum(POINTS.values())} in all' + ('   ZERO: a must-have of the real chip has failed' if dead else ''))


def record(x, to, only, seeds):
    """one recording for every setting: each line is a change on the wires. The judge gets DIR/judge, never key.json"""
    lib = board.build_model(x.folder) if x.model else board.build(x.folder, x.jobs); os.makedirs(to + '/judge'); key = {}; n = 0
    for L in languages('known'):
        if only and L.name not in only: continue
        for c in range(len(L.cases)):
            for sd in seeds:
                sd += 100 * c; m = talk.Meeting(x.folder, lib, L, c, sd); T = L.make(m.r, m.c); m.talk(T); n += 1; f = f'rec{n:02d}'; w = m.B.names[:m.B.nw]
                with open(f'{to}/judge/{f}.csv', 'w') as o:
                    o.write(f'# {L.name}, settings {json.dumps({k: v for k, v in m.c.items()})}\nmicroseconds,{",".join(w)}\n' + ''.join(f'{t:.4f},' + ','.join(str(v >> i & 1) for i in range(len(w))) + '\n' for t, v in m.B.trace()) + f'# end of the recording: {m.B.us:.4f}\n')
                key[f] = dict(language=L.name, seed=sd, controller=T.a, target=T.b)
    json.dump(key, open(to + '/key.json', 'w'), indent=1); print(f'{n} recordings in {to}/judge')


def write_texts(secret):
    def body(L):
        t = '\n'.join(x.strip() for x in inspect.getdoc(type(L)).split('\n')); b = [L.bus(x) for x in L.cases]; w = {n: {y[n] for y in b} for n in b[0]}; kinds = dict(up='rests high', down='rests low'); o = [f'`{n}`: ' + ('rests high or low, see the settings' if len(k) > 1 else kinds.get(min(k)) or f'open drain, a resistor makes it high in {min(k)[3:]} ns') for n, k in w.items()]
        c = [', '.join(f'{k} = {v!r}' for k, v in x.items() if k != 'clock') + (', ' if len(x) > ('clock' in x) else '') + f'chip clock {"as fast as the chip can" if x.get("clock", "max") == "max" else str(x["clock"]) + " MHz"}' for x in L.cases]
        return f'## {L.name}: {L.title}\n\n{t}\n\nWires: {"; ".join(o)}.\n\nTested with: ' + ' | '.join(c) + '\n'
    if secret:
        for L in languages('secret', secret): open(os.path.join(secret, L.name + '.md'), 'w').write('<!-- SPDX-License-Identifier: Apache-2.0 -->\n' + body(L)[1:])
    else: open(os.path.join(HERE, 'LANGUAGES.md'), 'w').write('<!-- SPDX-License-Identifier: Apache-2.0. Written by `exam.py - text` from known.py -->\n# The 20 known languages\n\nHow frames, roles and settings work: [EXAM.md](EXAM.md). "+-" is what the judge allows on the wires.\n\n' + '\n'.join(body(L) for L in languages('known')))


def pack(folder, other, to, hide):
    """three packs of two folders without names, one for each judge. The order changes from judge to judge. Which one is the examinee stays outside, in key.json."""
    me = random.choice('AB'); key = {}; info2 = [board.info(f) for f in (folder, other)]; words = {w for w in hide or [] if w}
    for f, i in zip((folder, other), info2):
        t = open(os.path.join(f, 'info.yaml')).read(); au = re.search(r'^\s*author:\s*"([^"]+)"', t, re.M); words |= {w for w in [i['top'], i['title'], au and au[1]] if w and len(w) > 2}
    words = sorted(words, key=len, reverse=True); name = '|'.join(re.escape(w) if len(w) > 5 else f'(?<![a-z]){re.escape(w)}(?![a-z])' for w in words)      # a long name also inside a word (Vtt_um_name), a short one only alone
    clean = lambda t: re.sub(r'https?://\S+', 'LINK', re.sub(name, lambda m: ('CHIP' + 'x' * len(m[0]))[:len(m[0])], t, flags=re.I))      # the length stays: a test may count the letters
    for n in '123':
        top = os.path.join(to, n); key[n] = me
        for tag, f in ((me, folder), ('B' if me == 'A' else 'A', other)):
            d = os.path.join(top, tag); os.makedirs(d)
            for x in sorted(os.listdir(f)):                              # everything that a stranger would find in the repository, without old runs and big files
                if x.startswith('.') or x in ('runs', 'tt', 'node_modules', 'minutes.md', 'exam-results.json', 'frozen.json') or x.startswith('obj_'): continue
                p = os.path.join(f, x)
                if os.path.isdir(p): shutil.copytree(p, os.path.join(d, x), ignore=shutil.ignore_patterns('.*', '*.png', '*.gds', '*.fst', '*.vvp', '*.dylib', '*.so', '*.log', '__pycache__', 'obj_*', 'sim_build', 'exam-results.json'))
                elif os.path.exists(p): shutil.copy(p, d)
            known = subprocess.run(['git', 'ls-files'], cwd=f, capture_output=True, text=True).stdout.split('\n')[:-1]; known = {os.path.normpath(x) for x in known}
            for r, ds, fs in os.walk(d, topdown=False):
                if known:                                               # in a git repository: only what belongs to it
                    for x in fs[:]:
                        if os.path.normpath(os.path.relpath(os.path.join(r, x), d)) not in known: os.remove(os.path.join(r, x)); fs.remove(x)
                for x in fs:
                    q = os.path.join(r, x)
                    try: t = open(q).read()
                    except UnicodeDecodeError: os.remove(q); continue
                    open(q, 'w').write(clean(t))
                for x in [y for y in ds if not os.listdir(os.path.join(r, y))]: os.rmdir(os.path.join(r, x))
                for x in [y for y in ds + fs if os.path.exists(os.path.join(r, y))]:
                    if clean(x) != x: os.rename(os.path.join(r, x), os.path.join(r, clean(x)))
        for x in ('judges/JOB.md', 'CONTEST.md'): shutil.copy(os.path.join(HERE, x), top)
        os.makedirs(top + '/.claude'); json.dump({'permissions': {'deny': ['WebSearch', 'WebFetch', 'Agent', 'AskUserQuestion', 'Bash(gh:*)', 'Bash(git clone:*)', 'Bash(curl:*)', 'mcp__ccd_session_mgmt', 'mcp__claude-artifacts', 'Read(~/Projects/**)', 'Read(~/.claude/projects/**)', f'Read(/{os.path.realpath(to)}/key.json)']}}, open(top + '/.claude/settings.json', 'w'), indent=1)      # a judge in Claude Code sees only its own folder
        me = 'B' if me == 'A' else 'A'
    json.dump(key, open(os.path.join(to, 'key.json'), 'w')); print(f'{to}/1, 2 and 3 are for the three judges, {to}/key.json is not. Look for names that are left before you give them away.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('folder'); p.add_argument('part', choices=['record', 'known', 'secret', 'speed', 'robust', 'real', 'judges', 'freeze', 'total', 'text', 'pack'])
    p.add_argument('--seed', type=int, nargs='+', default=None); p.add_argument('--only'); p.add_argument('-j', type=int, default=5); p.add_argument('-v', action='store_true'); p.add_argument('--model', action='store_true'); p.add_argument('--lang'); p.add_argument('--pdk'); p.add_argument('--key'); p.add_argument('--hash'); p.add_argument('--secret'); p.add_argument('--run'); p.add_argument('--precheck')
    p.add_argument('--plant', type=int, nargs=2, default=(10, 6), metavar=('CHIP', 'PROGRAMS')); p.add_argument('--scores', nargs='+', default=[]); p.add_argument('--against'); p.add_argument('--to'); p.add_argument('--hide')
    a = p.parse_args(); board.polite(); only = a.only.split(',') if a.only else None
    if a.part == 'text': write_texts(a.secret); sys.exit()
    if not os.path.exists(os.path.join(a.folder, 'info.yaml')): sys.exit(f'{a.folder} has no info.yaml')
    x = Exam(a.folder, a.j, a.v, a.model and a.part in ('known', 'record', 'robust')); frozen = os.path.join(a.folder, 'frozen.json')
    try:
        if a.part == 'known': res = x.language_part('known', a.seed or [1, 2, 3], only)
        elif a.part == 'freeze': h = board.src_hash(a.folder); json.dump(dict(chip=h, at=time.strftime('%Y-%m-%d %H:%M')), open(frozen, 'w')); print(f'frozen: {h}. The examiner keeps this number.')
        elif a.part == 'secret':
            h = a.hash or (json.load(open(frozen))['chip'] if os.path.exists(frozen) else None)
            if not h: sys.exit('The chip is not frozen yet: exam.py FOLDER freeze')
            if h != board.src_hash(a.folder): sys.exit(f'The chip has changed after it was frozen ({h} -> {board.src_hash(a.folder)}): no points for part 2.')
            res = x.language_part('secret', a.seed or [1, 2, 3], only, a.secret)
        elif a.part == 'record': record(x, a.to or sys.exit('--to DIR is missing'), only, a.seed or [1])
        elif a.part == 'speed': x.speed_part()
        elif a.part == 'robust': x.robust_part(a.plant, only, (a.seed or [1])[0], a.lang.split(',') if a.lang else None)
        elif a.part == 'real': x.real_part(a.run, a.precheck, a.pdk, only)
        elif a.part == 'judges': x.judge_part(a.scores, a.key)
        elif a.part == 'pack': pack(a.folder, a.against, a.to, a.hide.split(',') if a.hide else [])
        else: x.total()
    except board.Fault as e: sys.exit(f'{e}')
    if a.part in ('known', 'secret') and any(q < 1 for v in res.values() for q in v): sys.exit(1)          # so that a test loop notices it
