"""Would the proof notice if a protection of the flash gate were missing? Takes one part out of src/bn_gate.v at a time; the proof must fail.
The parts marked `spare` are a second line of defence against things that the proof does not model (a latch that needs long to decide): it may pass without them.
python3 formal/broken.py [seconds] [number ...]        SPDX-License-Identifier: Apache-2.0"""
import os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
H = os.path.dirname(os.path.abspath(__file__)); SRC = open(os.path.join(H, '..', 'src', 'bn_gate.v')).read()
B = [('no check for a short low phase', '~kill & low_ok & ~late', '~kill & ~late'),
     ('the low phase is only looked at at one moment', 'nck & ~(|ct[K-1:0])', '~ct[K-1]'),
     ('no check for a short high phase', 'else if (~high_ok) kn', "else if (1'b0) kn", 'GF=1'),       # with counters this quick; slower ones do not see a short pulse at all, and stop
     ('no check that the flash got the pulse', 'kp | soon | ~s', 'kp | soon'),
     ('mosi goes to the flash without the latch', 'assign mosi_o = m1;', 'assign mosi_o = mosi;'),
     ('the latch opens as soon as sck falls', 'wire shut = sck | (|cd) | (|ct[H-1:0]);', 'wire shut = sck;'),
     ('mosi is cut off at the end of a frame', 'assign mosi_o = m1;', 'assign mosi_o = act & m1;'),
     ('a short pause of cs_n is enough', '.d(filter_on & (&id[8:1]))', '.d(filter_on)'),
     ('the gate opens before everything is reset', '.d(filter_on & (&id[8:1]))', '.d(filter_on & id[1])'),
     ('the 8th pulse is not held back', '(~last | cmd_ok) : ok', "1'b1 : ok"),
     ('the 16th pulse is not held back', "ok & (got_adr | ~last | adr_ok);", 'ok;', 'address_3'),
     ('the 16th pulse is judged by the wrong address bits', 'region[fine ? sr[4:1] : sr[6:3]]', 'region[fine ? sr[6:3] : sr[4:1]]', 'address_3'),
     ('the 16th pulse is judged, but nobody waits for the address', 'ok & (got_adr | ~last | adr_ok);', 'ok & (got_adr | (n != 3\'d6) | adr_ok);', 'address_3'),
     ('the gate forgets that a command has an address', 'got_adr <= ~hit;', "got_adr <= 1'b1;", 'hit_3'),
     ('the counters miss a bit', 'n <= n + 3\'d1; sr <= {sr[5:0], ml};\n      if (last) begin got_adr', 'n <= n + 3\'d1; sr <= {sr[5:0], sr[0]};\n      if (last) begin got_adr', 'count_3'),
     ('the gate as it is built lets the 16th pulse pass', '{2{ok & (got_adr | ~last | adr_look)}}', '{2{ok}}', 'same'),
     ('the first step of the command table picks the wrong row', "row <= allow[{sr[4:0], 3'd0} +: 8];", "row <= allow[{sr[3:0], sr[4], 3'd0} +: 8];", 'same'),
     ('spare: no check for a mosi that changes late', 'low_ok & ~late & next_ok', 'low_ok & next_ok'),
     ('spare: no check for a first clock too soon after cs_n', 'kp | soon | ~s', 'kp | ~s')]
def one(i):
    n, a, b, *more = B[i]; assert SRC.count(a) == 1, a; d = tempfile.mkdtemp(); os.makedirs(d + '/src'); os.makedirs(d + '/formal')
    open(d + '/src/bn_gate.v', 'w').write(SRC.replace(a, b)); [shutil.copy(os.path.join(H, f), d + '/formal') for f in ('gate.v', 'gate.sby')]
    p = d + '/formal/gate.sby'; s = open(p).read(); task = next((x for x in more if '=' not in x), 'command_3')
    for m in (x for x in more if '=' in x): s = re.sub(rf"-D{m.split('=')[0]}=\d+", '-D' + m, s)
    open(p, 'w').write(s)
    try: r = subprocess.run(['sby', '-f', 'gate.sby', task], cwd=d + '/formal', capture_output=True, text=True, timeout=T).stdout
    except subprocess.TimeoutExpired: r = 'no answer in time'
    m = re.search(r'failed assertion.*step (\d+)', r); shutil.rmtree(d, ignore_errors=True)
    unknown = task == 'same' and 'DONE (UNKNOWN' in r          # this proof is one step long: it does not find the way to the mistake, it just does not go through
    s = f'found after {m[1]} steps' if m else 'found: no proof any more' if unknown else 'the proof passes' if 'PASS' in r else r.strip().split('\n')[-1][-90:]; print(f'{n:54s} {s}', flush=True); return bool(m) or unknown or n.startswith('spare') and 'PASS' in r
T = int(sys.argv[1]) if len(sys.argv) > 1 else 600; w = [int(x) for x in sys.argv[2:]] or range(len(B))
with ThreadPoolExecutor(6) as ex: ok = list(ex.map(one, w))
print(f'{sum(ok)} of {len(ok)} found'); sys.exit(not all(ok))
