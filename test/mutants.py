"""Does the test suite notice bugs? Put one small bug at a time into a copy of the chip and see whether any test fails.
  python3 test/mutants.py [count] [seed] [parallel jobs]        SPDX-License-Identifier: Apache-2.0"""
import os, random, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
CORE = ['bn_core.v', 'bn_cluster.v', 'bn_fifo.v']; EDGE = ['bn_gate.v', 'bn_host.v']; ALL = ['project.v', 'bn_cluster.v', 'bn_core.v', 'bn_fifo.v', 'bn_mem.v', 'bn_gate.v', 'bn_host.v']
SWAP = [(r'(?<![&|])&(?![&|])', '|'), (r'(?<![&|])\|(?![&|])', '&'), (r'==', '!='), (r'!=', '=='), (r'~(?=[A-Za-z(])', ''), (r"1'b0", "1'b1"), (r"1'b1", "1'b0"), (r' \+ ', ' - '), (r' - ', ' + '), (r' \^ ', ' | ')]

def sites(f):
    """every place where a small bug fits: only real logic, not comments, declarations or simulation-only code"""
    out, skip = [], False
    for n, l in enumerate(open(os.path.join(ROOT, 'src', f)).read().split('\n')):
        if '`ifdef' in l: skip = True
        if '`else' in l or '`endif' in l: skip = False
        code = re.sub(r'/\*.*?\*/', '', l.split('//')[0])
        if skip or not code.strip() or re.match(r'\s*(/?\*|`|module|parameter|localparam|input|output|reg\b)', l) or ('<=' not in code and '=' not in code and 'if' not in code): continue
        for pat, rep in SWAP:
            for m in re.finditer(pat, code): out.append((f, n, m.start(), m.end(), rep))
    return out

def run(cmd, **k):
    try: return subprocess.run(cmd, capture_output=True, text=True, timeout=150, **k)
    except subprocess.TimeoutExpired: return None

def trial(m):
    f, n, a, b, rep = m; d = tempfile.mkdtemp(prefix='bn_mut_')
    try:
        shutil.copytree(os.path.join(ROOT, 'src'), d + '/src', ignore=shutil.ignore_patterns('*.json', '*.py')); shutil.copytree(os.path.join(ROOT, 'sim'), d + '/sim', ignore=shutil.ignore_patterns('obj_*', '*.log', '*.txt', '*.dylib', '*.so'))
        for x in ('model', 'test', 'tools', 'programs'): shutil.copytree(os.path.join(ROOT, x), f'{d}/{x}', ignore=shutil.ignore_patterns('build', '__pycache__', 'sim_build'))
        L = open(f'{d}/src/{f}').read().split('\n'); old = L[n]; L[n] = old[:a] + rep + old[b:]; open(f'{d}/src/{f}', 'w').write('\n'.join(L))
        what = f'{f}:{n + 1}: {old.strip()[:110]}   ->   {L[n].strip()[:110]}'
        if f in CORE:
            r = run(['make', '-C', d + '/sim', 'cosim'])
            if r is None or r.returncode: return 'does not build', what
            r = run([d + '/sim/obj_cosim/cosim', '77', '400', '4000'])
            if r is None or r.returncode or 'no difference' not in r.stdout: return 'found by the comparison with the model', what
        r = run(['make', '-C', d + '/sim', 'board'])
        if r is None or r.returncode: return 'does not build', what
        for t in ('t_gate.py', 't_host.py', 't_basic.py', 't_middle.py'):
            r = run([sys.executable, f'{d}/test/{t}'])
            if r is None or r.returncode or 'failures: 0' not in r.stdout: return 'found by ' + t, what
        r = run([sys.executable, f'{d}/test/run.py', 'can', 'i2c', 'spi-mode0', 'pmbus', 'usb-ls'])
        if r is None or ' 0 problems' not in r.stdout: return 'found by the languages', what
        return 'NOT FOUND', what
    finally: shutil.rmtree(d, ignore_errors=True)

if __name__ == '__main__':
    cnt, seed, jobs = (int(x) for x in (sys.argv[1:] + ['60', '1', '4'][len(sys.argv) - 1:])[:3])
    r = random.Random(seed); pick = r.sample([s for f in CORE for s in sites(f)], cnt * 2 // 3) + r.sample([s for f in EDGE for s in sites(f)], cnt - cnt * 2 // 3); tot = {}
    with ThreadPoolExecutor(jobs) as ex:
        for res, what in ex.map(trial, pick): tot[res] = tot.get(res, 0) + 1; print(f'{res:40s} {what}', flush=True)
    print(tot)
