"""Does the test suite notice bugs? Put one small bug at a time into a copy of the chip and see whether any test fails.
  python3 test/mutants.py [count] [seed] [parallel jobs] [core|edge|eth]        SPDX-License-Identifier: Apache-2.0"""
import os, random, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
CORE = ['bn_core.v', 'bn_cluster.v', 'bn_fifo.v']; EDGE = ['bn_gate.v', 'bn_host.v']; ETH = ['bn_eth.v']; ALL = ['project.v', 'bn_cluster.v', 'bn_core.v', 'bn_fifo.v', 'bn_mem.v', 'bn_gate.v', 'bn_host.v']
SWAP = [(r'(?<![&|])&(?![&|])', '|'), (r'(?<![&|])\|(?![&|])', '&'), (r'==', '!='), (r'!=', '=='), (r'~(?=[A-Za-z(])', ''), (r"1'b0", "1'b1"), (r"1'b1", "1'b0"), (r' \+ ', ' - '), (r' - ', ' + '), (r' \^ ', ' | ')]

def sites(f):
    """every place where a small bug fits: only real logic, not comments, declarations or simulation-only code"""
    out, skip, rst = [], False, False
    for n, l in enumerate(open(os.path.join(ROOT, 'src', f)).read().split('\n')):
        if '`ifdef' in l: skip = True
        if '`else' in l or '`endif' in l: skip = False
        code = re.sub(r'/\*.*?\*/', '', l.split('//')[0])
        if f in ETH and 'if (!rst_n) begin' in l: rst = True            # start values: most are overwritten before anybody can see them; test `regs` reads the others
        if rst: rst = 'else' not in l; continue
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
        if f in ETH or f == 'bn_cluster.v':                            # the cluster shares its memories with the Ethernet part
            r = run(['make', '-C', d + '/sim', 'eth'])
            if r is None or r.returncode: return 'does not build', what
            for t in ('rmii_tx 1', 'rmii_rx 1', 'rmii_rx 2', 'rmii_rx_neg 3', 'duplex 1', 'firewall 1', 'firewall 2', 'tricks 1', 'man_rx 1', 'man_rx 2', 'man_tx 1', 'guard 1', 'race 1', 'guard 2', 'regs 1'):
                r = run([d + '/sim/obj_eth/eth'] + t.split())
                if r is None or r.returncode: return 'found by eth ' + t, what
            if f in ETH: return 'NOT FOUND', what
        r = run(['make', '-C', d + '/sim', 'board'])
        if r is None or r.returncode: return 'does not build', what
        for t in ('t_gate.py', 't_host.py', 't_basic.py', 't_middle.py', 't_late.py'):
            r = run([sys.executable, f'{d}/test/{t}'])
            if r is None or r.returncode or 'failures: 0' not in r.stdout: return 'found by ' + t, what
        if f == 'bn_gate.v':
            r = run(['bash', f'{d}/test/t_gate_time.sh', '1500', '1.5', '1', '2', '3'])
            if r is None or r.returncode: return 'found by the hostile controller at the gate', what
        r = run([sys.executable, f'{d}/test/t_break.py', '80'])
        if r is None or ' 0 problems' not in r.stdout: return 'found by the hostile controller', what
        r = run([sys.executable, f'{d}/test/run.py', 'can', 'i2c', 'spi-mode0', 'pmbus', 'usb-ls'])
        if r is None or ' 0 problems' not in r.stdout: return 'found by the languages', what
        return 'NOT FOUND', what
    finally: shutil.rmtree(d, ignore_errors=True)

if __name__ == '__main__':
    a = sys.argv[1:]; cnt, seed, jobs = (int(x) for x in (a[:3] + ['60', '1', '4'][len(a[:3]):])); r = random.Random(seed); tot = {}
    if a[4:]: print(*trial((a[3], int(a[4]) - 1, *map(int, a[5:7]), a[7]))[::-1]); sys.exit()          # one certain bug: file, line, from, to, new text
    parts = {'core': CORE, 'edge': EDGE, 'eth': ETH}; use = a[3:] or list(parts); pick = []
    for p in use: s = [x for f in parts[p] for x in sites(f)]; pick += r.sample(s, min(len(s), cnt // len(use)))
    with ThreadPoolExecutor(jobs) as ex:
        for res, what in ex.map(trial, pick): tot[res] = tot.get(res, 0) + 1; print(f'{res:40s} {what}', flush=True)
    print(tot)
