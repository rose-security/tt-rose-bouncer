#!/usr/bin/env python3
"""Does the layout keep the promises that the proof of the flash gate needs?   SPDX-License-Identifier: Apache-2.0
  python3 tools/gate_sta.py <run folder of LibreLane, or netlist.v>     needs $PDK_ROOT and docker

formal/gate.v counts time in delay cells: a decision is made within GL cells, the counters are GF cells late, and so on. This script measures the same
things in the finished layout, in three corners and with the resistance and capacitance of its wires, and compares. One cell is the fastest delay
cell of the corner, so every limit is on the strict side."""
import glob, os, re, subprocess, sys
SBY = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'formal', 'gate.sby')).read()
GC, GL, GF, GS = (max(int(x) for x in re.findall(rf'-D{k}=(\d+)', SBY)) for k in ('GC', 'GL', 'GF', 'GS')); GF0 = min(int(x) for x in re.findall(r'-DGF=(\d+)', SBY))
IMG = 'ghcr.io/librelane/librelane:3.1.0'; U = 'u_gate.'
TCL = '''
create_clock [get_ports {ui_in[4]}] -name g -period 80
set_propagated_clock [all_clocks]
set_input_transition 0.1 [all_inputs]
set_input_delay 0 -clock g -clock_fall [get_ports {ui_in[5] ui_in[3] ui_in[6]}]
set_output_delay 0 -clock g [get_ports {uo_out[5] uo_out[6] uo_out[7]}]
proc arr {name pin} { puts "@arr $name"; report_arrival $pin }
# the longest (or shortest) way that matches: every pin on it with its time
proc way {name args} {
  foreach e [find_timing_paths {*}$args] { puts "@way $name"; foreach p [get_property $e points] { puts "P [get_property [get_property $p pin] full_name] [get_property $p arrival]" }; puts "@end" }
}
foreach d {u_dc u_dw u_lag.u_t} { foreach p [get_pins "u_gate.$d.g*dly/X"] { arr "tap [get_property $p full_name]" $p } }
arr ck u_gate.u_icg.icg/CLK
arr close u_gate.u_m.lat/GATE_N
set G u_gate.u_icg.icg/GATE
way low -fall_through u_gate.u_nck.dly/Y -to $G
foreach p [get_pins -of_objects [get_nets u_gate.ckf]] {
  if { [get_property $p direction] ne "input" } continue
  arr ckf $p; set q [regsub {/CLK(_N)?$} [get_property $p full_name] /Q]
  set kind [expr { [string match *u_kp* $q] ? "stop" : [get_property [lindex [get_nets -of_objects [get_pins $q]] 0] full_name] eq "u_gate.kn" ? "stop" : "count" }]
  way $kind -through $q -to $G
}
way seen -rise_through u_gate.u_kp.dly/X -to u_gate.u_kp.ff/D
way late -through "u_gate.u_dm.g\\[3\\].dly/X" -to $G
way sck -through u_gate.u_icg.icg/GCLK -to [get_ports {uo_out[5]}]
way back -from [get_ports {ui_in[6]}] -to [get_ports {uo_out[7]}]
way mosi -through u_gate.u_mo/X -to [get_ports {uo_out[6]}]
set_false_path -through [get_pins u_gate.u_dm.g*dly/X]
way decide -through u_gate.u_m.lat/Q -to $G
exit
'''
def sta(pdk, nl, spef, lib, mem):
    L = f'{pdk}/ihp-sg13cmos5l/libs.ref'
    head = f'''read_liberty {L}/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_{lib}.lib
foreach f [glob {L}/*sram*/lib/RM_IHPSG13_1P_256x32_c2_bm_bist_{mem}.lib] {{ read_liberty $f }}
read_verilog {nl}
link_design tt_um_rose_security_bouncer
''' + (f'read_spef {spef}\n' if spef else '')
    vol = [x for d in {pdk, os.path.dirname(nl), os.path.dirname(spef or nl)} for x in ('-v', f'{d}:{d}:ro')]
    r = subprocess.run(['docker', 'run', '--rm', '-i', *vol, '--entrypoint', 'sh', IMG, '-c', 'cat > /tmp/t.tcl; sta -no_splash -exit /tmp/t.tcl'], input=head + TCL, capture_output=True, text=True)
    out = r.stdout + r.stderr
    if os.environ.get('RAW'): print(out)
    arrs, ways, cur, name = {}, {}, None, None
    for l in out.split('\n'):
        if l.startswith('@arr '): name = l[5:]; cur = None
        elif l.startswith('@way '): cur = []; ways.setdefault(l[5:], []).append(cur)
        elif l.startswith('@end'): cur = None
        elif l.startswith('P ') and cur is not None: _, p, t = l.split(); cur.append((p.replace('\\', ''), float(t) * (1e9 if abs(float(t)) < 1e-6 else 1)))
        elif name and (m := re.search(r'r\s+([\d.]+):([\d.]+)', l)): arrs.setdefault(name.replace('\\', ''), []).append((float(m[1]), float(m[2])))
    return arrs, ways, out
def main(run):
    pdk = os.path.realpath(os.environ['PDK_ROOT']); run = os.path.abspath(run); fin = os.path.isdir(run); ok = True
    if fin and os.path.isdir(run + '/final'): run += '/final'
    nl = glob.glob(run + '/nl/*.nl.v')[0] if fin else run; spef = (glob.glob(run + '/spef/nom*/*.spef') + [None])[0] if fin else None
    for corner, lib, mem in (('fast', 'fast_1p32V_m40C', 'fast_1p32V_m55C'), ('typical', 'typ_1p20V_25C', 'typ_1p20V_25C'), ('slow', 'slow_1p08V_125C', 'slow_1p08V_125C')):
        a, w, out = sta(pdk, nl, spef, lib, mem)
        try:
            tap = lambda d, i: a[f'tap {U}{d}.g[{i}].dly/X'][0][0]
            cells = [tap('u_dc', i) - tap('u_dc', i - 1) for i in range(1, 6)] + [tap('u_dw', i) - tap('u_dw', i - 1) for i in range(1, 11)]
            c, big = min(cells), max(cells); ck = a['ck'][0]; close = a['close'][0][0]; ckf = a['ckf']
            at = lambda path, pin: next(t for p, t in path if p == pin); G = U + 'u_icg.icg/GATE'
            leg = lambda name, pin: max(at(x, G) - at(x, pin) for x in w[name])
            dec = max(at(x, G) - at(x, U + 'u_m.lat/Q') for x in w['decide']); lat = 0.25 * c / 0.38                  # latch: gate to output
            late = leg('late', U + 'u_dm.g[3].dly/X'); low = leg('low', U + 'u_nck.dly/A')
            after = lambda name: max(at(x, G) - x[0][1] for x in w[name]) + lat                             # register: clock to output
            seen = max(x[-1][1] for x in w['seen']); f0, f1 = min(x[0] for x in ckf), max(x[1] for x in ckf)
            pad = max(x[-1][1] - at(x, U + 'u_mo/X') for x in w['mosi']) - min(x[-1][1] - at(x, U + 'u_icg.icg/GCLK') for x in w['sck'])
        except (KeyError, StopIteration, ValueError, IndexError) as e: print(corner, 'cannot measure:', repr(e), out[-1500:]); return False
        print(f'{corner}: one delay cell is {c:.2f} to {big:.2f} ns; the clock switch hears sck after {ck[0]:.2f} ns, the counters after {f0:.2f} to {f1:.2f} ns')
        for text, got, lim in (
            (f'the data latch is closed ({GC} cells)', close + lat, GC * c), (f'its bit is judged ({GL} cells)', dec, GL * c),
            ('both, before the clock comes to the switch', close + lat + dec + 0.1, ck[0]),
            (f'the check for a late bit is made ({GL} cells)', late, GL * c), ('a pulse closes the switch behind it (1 cell)', low, c),
            (f'a stopped frame closes the switch ({GL} cells)', after('stop'), GL * c), (f'new counters are judged ({GS} cells)', after('count'), GS * c),
            (f'the counters are late (at most {GF} cells)', f1 - ck[0], GF * c), (f'and not less than {GF0} cells', GF0 * c, f0 - ck[0]), ('the pulse on the flash wire is seen before the counters move', seen + 0.1, f0),
            ('mosi is not later than sck on the way out (1 cell)', pad, c)):
            good = got <= lim; ok &= good; print(f'   {"ok " if good else "BAD"} {text:62s} {got:5.2f} of {lim:5.2f} ns')
        way = lambda name: max(x[-1][1] - x[0][1] for x in w[name])
        print(f'   what a flash bus gets longer by: sck {way("sck"):.1f} ns from pin to pin, the data coming back {way("back"):.1f} ns')
    return ok
if __name__ == '__main__': sys.exit(not main(sys.argv[1]))
