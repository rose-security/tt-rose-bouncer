#!/usr/bin/env python3
"""loop.py: one command after every change. Cheapest tests first, many side by side, nothing twice, only the first fault is shown.   SPDX-License-Identifier: Apache-2.0

  loop.py PROJECT              runs what the last change can have broken. Exit code 0 = all right, 1 = a fault
  loop.py PROJECT NAME ...     only these steps, also when nothing changed
  loop.py PROJECT all          everything again
  loop.py PROJECT wait         waits for the slow steps in the background and shows their answers
  loop.py PROJECT times        where did the time go?

PROJECT/loop.json lists the steps:
  {"steps": [{"name": "lint", "level": 1, "run": "verilator --lint-only src/*.v", "reads": ["src/*.v"]},
             {"name": "layout", "level": 9, "run": "python3 $TOOLSET/lay.py look .", "reads": ["src/*"], "background": true, "minutes": 15}]}
level: small numbers run first; the same level runs side by side. reads: files that the answer depends on; if they are the same as at the last good run, the step is skipped.
makes: files that the step builds; when one is missing, the step runs again. cores: how many processors a step uses (default 1). background: slow steps; they start when everything before is right, and are stopped and started again when their files change.
A step is right when its command ends with exit code 0. $TOOLSET is the folder of this file."""
import collections, glob, hashlib, json, os, re, signal, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__)); CORES = int(os.environ.get('CHIP_CORES', max(1, (os.cpu_count() or 4) - 2)))
def say(*a): print(*a, flush=True)

class Loop:
    def __init__(s, p):
        s.p = os.path.realpath(p); s.d = s.p + '/.loop'; os.makedirs(s.d, exist_ok=True); s.f = s.d + '/state.json'; s.state = json.load(open(s.f)) if os.path.exists(s.f) else {}
        s.steps = json.load(open(s.p + '/loop.json'))['steps']; n = [x['name'] for x in s.steps]; assert len(n) == len(set(n)), 'two steps have the same name'
        for x in s.steps:
            if not re.fullmatch(r'[\w.-]+', x['name']): sys.exit(f'{x["name"]}: only letters, digits, . _ - in a name')
    def save(s): t = s.f + '.new'; json.dump(s.state, open(t, 'w'), indent=1); os.replace(t, s.f)
    def key(s, x):
        h = hashlib.sha256(x['run'].encode()); files = sorted({f for g in x.get('reads', ['**/*']) for f in glob.glob(g, root_dir=s.p, recursive=True)})
        if not files: sys.exit(f'step {x["name"]}: "reads" matches no file: {x.get("reads")}')
        for f in files:
            if os.path.isfile(f'{s.p}/{f}') and not f.startswith('.loop'): h.update(f.encode()); h.update(open(f'{s.p}/{f}', 'rb').read())
        return h.hexdigest()[:16]
    def start(s, x, k):
        log = f'{s.d}/{x["name"]}.log'; pr = subprocess.Popen(['/bin/sh', '-c', x['run']] if x.get('background') else [HERE + '/polite', '/bin/sh', '-c', x['run']], cwd=s.p, stdout=open(log, 'w'), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True, env={**os.environ, 'TOOLSET': HERE})
        return {'p': pr, 'x': x, 'k': k, 't': time.time(), 'log': log}
    def note(s, x, k, ok, sec, **more):
        s.state[x['name']] = {'key': k, 'ok': ok, 'seconds': round(sec, 2), 'at': time.strftime('%F %T'), **more}; s.save()
        open(s.d + '/times.jsonl', 'a').write(json.dumps({'step': x['name'], 'ok': ok, 'seconds': round(sec, 2), 'at': time.strftime('%F %T')}) + '\n')
    def fault(s, x, log, sec):
        l = [y.rstrip()[:240] for y in open(log, errors='replace') if y.strip()]; e = [i for i, y in enumerate(l) if re.search(r'%(Error|Warning)-|\b(FAIL|ERROR|BAD|WRONG|Traceback|mismatch)', y)] or [i for i, y in enumerate(l) if re.search(r'(?i)\b(error|assert)', y)]
        show = l[max(0, e[0] - 1):e[0] + 9] if e else l[-10:]; say(f'FAULT in "{x["name"]}" after {sec:.1f} s'); [say('   ' + y) for y in show]; say(f'   command: {x["run"]}\n   whole answer: {os.path.relpath(log, s.p)}')

    def front(s, steps, force):
        ran = skipped = 0; t0 = time.time()
        for lev in sorted({x.get('level', 5) for x in steps}):
            todo = []
            for x in [y for y in steps if y.get('level', 5) == lev]:
                k = s.key(x); o = s.state.get(x['name'], {})
                if not force and o.get('ok') and o.get('key') == k and all(os.path.exists(f'{s.p}/{f}') for f in x.get('makes', [])): skipped += 1
                else: todo.append((x, k))
            live = []; bad = None; todo.sort(key=lambda y: s.state.get(y[0]['name'], {}).get('seconds', 0))
            while (todo and not bad) or live:
                while todo and not bad and (not live or sum(y['x'].get('cores', 1) for y in live) + todo[0][0].get('cores', 1) <= CORES): live.append(s.start(*todo.pop(0)))
                time.sleep(.02)
                for r in [y for y in live if y['p'].poll() is not None or time.time() - y['t'] > 60 * y['x'].get('minutes', 10)]:
                    live.remove(r); sec = time.time() - r['t']; late = r['p'].poll() is None
                    if late: s.kill(r['p'].pid); open(r['log'], 'a').write(f'\nERROR: stopped after {r["x"].get("minutes", 10)} minutes\n')
                    ok = r['p'].returncode == 0 and not late; ran += 1; s.note(r['x'], r['k'], ok, sec); w = ok and re.search(r'^.*\bFAIL\b.*$', open(r['log'], errors='replace').read(), re.M)
                    if w: say(f'   careful: "{r["x"]["name"]}" ended with 0 (right), but it says: {w[0].strip()[:150]}')
                    if not ok and not bad: bad = (r['x'], r['log'], sec); [s.kill(y['p'].pid) for y in live]; [y['p'].wait() for y in live]; live = []; break
            if bad: s.fault(*bad); say(f'{ran} ran, {skipped} unchanged, {time.time() - t0:.1f} s. Steps after level {lev} did not run.'); return False
        say(f'OK. {ran} ran, {skipped} unchanged, {time.time() - t0:.1f} s'); return True

    # ---- slow steps: they outlive this command
    def kill(s, pid):
        try: os.killpg(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError): pass
    def back(s, force=(), only=None):
        for x in [y for y in s.steps if y.get('background') and (not only or y['name'] in only)]:
            k = s.key(x); o = s.state.get(x['name'], {}); f = f'{s.d}/{x["name"]}.bg'; b = json.load(open(f)) if os.path.exists(f) else None
            if b: b = s.collect(x, b, f)
            if b and b['key'] == k: say(f'   running: {x["name"]}, {(time.time() - b["t"]) / 60:.1f} min'); continue
            if b: s.kill(b['pid']); os.remove(f); say(f'   stopped: {x["name"]}, its files have changed')
            o = s.state.get(x['name'], {})
            if o.get('key') == k and o.get('ok') is not None and x['name'] not in force: continue
            e = f'{s.d}/{x["name"]}.exit'; os.path.exists(e) and os.remove(e)
            pr = subprocess.Popen(['/bin/sh', '-c', f'( {x["run"]} ) > "$LOG" 2>&1; echo $? > "$EXIT.new"; mv "$EXIT.new" "$EXIT"'], cwd=s.p, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env={**os.environ, 'TOOLSET': HERE, 'LOG': f'{s.d}/{x["name"]}.log', 'EXIT': e})
            json.dump({'pid': pr.pid, 'key': k, 't': time.time()}, open(f, 'w')); say(f'   started: {x["name"]}, in the background')
    def collect(s, x, b, f):
        e = f'{s.d}/{x["name"]}.exit'
        if os.path.exists(e):
            ok = open(e).read().strip() == '0'; sec = os.path.getmtime(e) - b['t']; s.note(x, b['key'], ok, sec, told=False); os.remove(f); return None
        try: os.kill(b['pid'], 0)
        except ProcessLookupError: os.remove(f); return None                       # it was killed from outside: starts again
        return b
    def answers(s):
        good = True
        for x in [y for y in s.steps if y.get('background')]:
            f = f'{s.d}/{x["name"]}.bg'; os.path.exists(f) and s.collect(x, json.load(open(f)), f); o = s.state.get(x['name'])
            if o and o['key'] != s.key(x): continue
            if o and not o['ok']: good = False; s.fault(x, f'{s.d}/{x["name"]}.log', o['seconds'])
            elif o and o.get('told') is False: say(f'   good: {x["name"]}, {o["seconds"] / 60:.1f} min')
            if o: o['told'] = True; s.save()
        return good
    def times(s):
        c = collections.defaultdict(lambda: [0, 0, 0]); f = s.d + '/times.jsonl'
        for l in open(f) if os.path.exists(f) else []: j = json.loads(l); r = c[j['step']]; r[0] += 1; r[1] += j['seconds']; r[2] += not j['ok']
        t = sum(r[1] for r in c.values()) or 1; say(f'{"step":20s} {"runs":>5s} {"faults":>7s} {"minutes":>8s} {"share":>6s}'); [say(f'{n:20s} {r[0]:5d} {r[2]:7d} {r[1] / 60:8.1f} {100 * r[1] / t:5.0f} %') for n, r in sorted(c.items(), key=lambda y: -y[1][1])]

if __name__ == '__main__':
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'): sys.exit(__doc__)
    s = Loop(sys.argv[1]); a = sys.argv[2:]; front = [x for x in s.steps if not x.get('background')]
    if a == ['times']: s.times(); sys.exit(0)
    if a == ['wait']:
        while any(os.path.exists(f'{s.d}/{x["name"]}.bg') and s.collect(x, json.load(open(f'{s.d}/{x["name"]}.bg')), f'{s.d}/{x["name"]}.bg') for x in s.steps if x.get('background')): time.sleep(1)
        ok = s.answers(); say('nothing is running any more'); sys.exit(0 if ok else 1)
    names = {x['name'] for x in s.steps}; bad = [n for n in a if n not in names | {'all'}]
    if bad: sys.exit(f'no such step: {", ".join(bad)}. There are: {", ".join(sorted(names))}')
    pick = [x for x in front if not a or 'all' in a or x['name'] in a]; ok = s.front(pick, bool(a)) if pick else True
    if ok and (not a or 'all' in a or any(x['name'] in a for x in s.steps if x.get('background'))): s.back(names if 'all' in a else a, None if 'all' in a else a); ok = s.answers()
    sys.exit(0 if ok else 1)
