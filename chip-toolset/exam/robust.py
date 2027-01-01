"""Part 4, robust: clocks that are far apart, spikes on the wires, and planted mistakes: do the examinee's own tests notice them?   SPDX-License-Identifier: Apache-2.0"""
import glob, os, random, re, shutil, signal, subprocess, tempfile
from board import info, load_adapter

# Languages in which the wire gives the time again and again (every character, bit or frame): their chips must stand a big difference of the clocks.
CLOCKS = ['uart', 'uart-modes', 'spi', 'i2c', 'onewire', 'can', 'lin', 'dmx512', 'ws2812', 'usb-low']; ERROR = 0.015
# Languages that tell a listener where the next frame begins (a pause, a break, a select wire): after noise they must come back without help.
NOISE = ['uart', 'uart-modes', 'spi', 'can', 'lin', 'dmx512', 'ws2812', 'ir-nec', 'microwire', 'usb-low']; NOISE_RUNS = 3

SWAP = [(r'(?<![&|])&(?![&|])', '|'), (r'(?<![&|])\|(?![&|])', '&'), (r'==', '!='), (r'!=', '=='), (r'~(?=[A-Za-z(])', ''), (r"1'b0", "1'b1"), (r"1'b1", "1'b0"), (r' \+ ', ' - '), (r' - ', ' + '), (r' \^ ', ' | '), (r'(?<=[^<=!>])<(?=[^<=])', '>='), (r'&&', '||'), (r'\|\|', '&&')]


def chip_sites(folder):
    """(file, line, new line, what) for every place in the Verilog where a small mistake fits"""
    out = []
    for f in info(folder)['src']:
        path = os.path.join('src', f); depth = 0; rst = False
        for n, l in enumerate(open(os.path.join(folder, path)).read().split('\n')):
            if re.match(r'\s*`(ifdef|ifndef)', l): depth += 1
            if re.match(r'\s*`endif', l): depth -= 1
            code = re.sub(r'/\*.*?\*/', lambda m: ' ' * len(m[0]), l.split('//')[0])
            if re.search(r'if\s*\(\s*(!|~)\s*rst', code): rst = 'else' not in code; continue          # start values: most of them nobody can see
            if rst: rst = 'else' not in code; continue
            if depth or not code.strip() or re.match(r'\s*(\(\*|/?\*|`|module|parameter|localparam|input|output|inout|reg\b|wire\s+[^=]*$|genvar|initial)', code) or not re.search(r'<=|=|\bif\b', code): continue
            for pat, rep in SWAP:
                for m in re.finditer(pat, code): out.append((path, n, l[:m.start()] + rep + l[m.end():], f'{m[0].strip()} -> {rep.strip() or "nothing"}'))
            for m in re.finditer(r'(?<![<>=!])\b\w+(\[[^\]]*\])?\s*<=\s*[^;]+;', code):
                if not re.search(r'\b(if|assign|for|while)\b', m[0]) and code[:m.start()].count('(') == code[:m.start()].count(')'): out.append((path, n, l[:m.start()] + ';' + l[m.end():], 'a register keeps its value'))
    return out


def program_sites(folder, patterns):
    """the same for the examinee's programs, whatever their language is: another number, a line left out, two lines changed round"""
    out = []; files = sorted({f for p in ([patterns] if isinstance(patterns, str) else patterns or []) for f in glob.glob(os.path.join(folder, p))})
    for f in files:
        L = open(f, errors='replace').read().split('\n'); path = os.path.relpath(f, folder); code = [re.split(r';|#|//', l)[0].rstrip() for l in L]; ok = [n for n, c in enumerate(code) if c.strip() and not c.strip().endswith(':')]
        for n in ok:
            for m in re.finditer(r'(?<![\w.])\d+(?![\w.])', code[n]): v = int(m[0]); out.append((path, n, L[n][:m.start()] + str(v ^ 1 if v < 2 else v + max(1, v // 8)) + L[n][m.end():], 'another number'))
            out.append((path, n, '', 'a line left out'))
        for a, b in zip(ok, ok[1:]):
            if b == a + 1 and code[a].strip() != code[b].strip(): out.append((path, a, (L[b], L[a]), 'two lines changed round'))
    return out


def copy_of(folder):
    d = tempfile.mkdtemp(prefix='exam-copy-'); shutil.copytree(os.path.realpath(folder), d, symlinks=False, dirs_exist_ok=True, ignore=shutil.ignore_patterns('obj_*', '__pycache__', '*.log', '*.fst', '*.vcd', 'sim_build', '.git', 'node_modules', 'runs', '*.dylib', '*.so', 'exam-*')); return d


def own_test(folder, command, limit, jobs):
    """-> True: the tests passed, False: they noticed something, None: no answer in time (counts as noticed)"""
    p = subprocess.Popen(command, shell=True, cwd=folder, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env={**os.environ, 'EXAM_JOBS': str(jobs)})
    try: return p.wait(limit) == 0
    except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.wait(); return None


def plant(folder, site):
    path, n, new, what = site; f = os.path.join(folder, path); L = open(f, errors='replace').read().split('\n'); old = L[n]
    if isinstance(new, tuple): L[n], L[n + 1] = new
    else: L[n] = new
    open(f, 'w').write('\n'.join(L)); return f'{path}:{n + 1}: {old.strip()[:90]}   ({what})'


def pick(folder, chip, programs, seed):
    a = load_adapter(folder, 'plant'); r = random.Random(seed); s = chip_sites(folder); p = program_sites(folder, getattr(a, 'PROGRAMS', None)); r.shuffle(s); r.shuffle(p); return s[:chip] + p[:programs]
