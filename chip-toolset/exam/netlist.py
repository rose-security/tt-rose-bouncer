"""The chip after the layout: its gates, wired up as they will be made. The exam runs the same conversations on them.
The cell models of the factory use tables (UDP) and delays, which are slow. Here they become plain logic without delays; the delays are checked by the timing part.
SPDX-License-Identifier: Apache-2.0"""
import glob, json, os, re

# the same ports, in the same order, as the tables of the factory. v (notifier) and xcr have no meaning without delays
UDP = '''
module ihp_dff_r(output reg q, input v, clk, d, r, xcr); always @(posedge clk or posedge r) if (r) q <= 1'b0; else q <= d; endmodule
module ihp_dff_s(output reg q, input v, clk, d, s, xcr); always @(posedge clk or posedge s) if (s) q <= 1'b1; else q <= d; endmodule
module ihp_dff(output reg q, input v, clk, d, xcr); always @(posedge clk) q <= d; endmodule
module ihp_dff_sr_1(output reg q, input v, clk, d, s, r, xcr); always @(posedge clk or posedge s or posedge r) if (s) q <= 1'b1; else if (r) q <= 1'b0; else q <= d; endmodule
module ihp_dff_sr_0(output reg q, input v, clk, d, s, r, xcr); always @(posedge clk or posedge r or posedge s) if (r) q <= 1'b0; else if (s) q <= 1'b1; else q <= d; endmodule
module ihp_latch(output reg q, input v, clk, d); always_latch if (clk) q = d; endmodule
module ihp_latch_r(output reg q, input v, clk, d, r); always_latch if (r) q = 1'b0; else if (clk) q = d; endmodule
module ihp_latch_s(output reg q, input v, clk, d, s); always_latch if (s) q = 1'b1; else if (clk) q = d; endmodule
module ihp_latch_sr_0(output reg q, input v, clk, d, s, r); always_latch if (r) q = 1'b0; else if (s) q = 1'b1; else if (clk) q = d; endmodule
module ihp_latch_sr_1(output reg q, input v, clk, d, s, r); always_latch if (s) q = 1'b1; else if (r) q = 1'b0; else if (clk) q = d; endmodule
module ihp_mux2(output z, input a, b, s); assign z = s ? b : a; endmodule
module ihp_mux4(output z, input a, b, c, d, s0, s1); assign z = s1 ? (s0 ? d : c) : (s0 ? b : a); endmodule
module ihp_mux8(output z, input a, b, c, d, e, f, g, h, s0, s1, s2); assign z = s2 ? (s1 ? (s0 ? h : g) : (s0 ? f : e)) : (s1 ? (s0 ? d : c) : (s0 ? b : a)); endmodule
'''


def plain(text):
    """cell models of the factory -> plain logic"""
    n = [0]
    def name(m): n[0] += 1; return f'{m[1]} exam_u{n[0]} ('
    t = re.sub(r'\bspecify\b.*?\bendspecify\b', '', text, flags=re.S); t = re.sub(r'^\s*wire\s+delayed_[^;]*;', '', t, flags=re.M); t = re.sub(r'\bdelayed_(\w+)', r'\1', t)
    return re.sub(r'\b(ihp_\w+)\s*\(', name, t)


def used(text): return set(re.findall(r'\b(sg13\w+|RM_IHP\w+)\b', text))


def files(run, pdk=None):
    """-> (the netlist, the cell models of the factory, the models of the memories), as paths. pdk: the PDK folder, if it has moved since the layout"""
    n = glob.glob(os.path.join(run, 'final', 'nl', '*.nl.v')) + glob.glob(os.path.join(run, 'final', 'nl', '*.v')); r = json.load(open(os.path.join(run, 'resolved.json')))
    if not n: raise FileNotFoundError('the layout has no final/nl/*.v')
    here = lambda f: f if os.path.exists(f) or not pdk else os.path.join(pdk, os.path.relpath(f, r['PDK_ROOT'])); cells = [here(f) for f in r['CELL_VERILOG_MODELS']]
    mem = [m for m in used(open(n[0]).read()) if m.startswith('RM_')]; lib = os.path.dirname(os.path.dirname(os.path.dirname(cells[0]))); d = glob.glob(os.path.join(lib, '*_sram', 'verilog'))
    ms = [os.path.join(d[0], m + '.v') for m in sorted(mem)] if mem else []
    core = sorted({f for m in ms for x in re.findall(r'\b(SRAM_\w+)\s*#?\s*\(', open(m).read()) for f in glob.glob(os.path.join(d[0], '*core_behavioral*.v')) if re.search(rf'^\s*module\s+{x}\b', open(f).read(), re.M)})
    return n[0], cells, ms + core


def write(run, out, pdk=None):
    """writes the two files that Verilator gets -> their paths"""
    n, cells, mem = files(run, pdk); net = open(n).read(); need = used(net); models = plain('\n'.join(open(f).read() for f in cells))
    mods = {m[1]: m[0] for m in re.finditer(r'^\s*module\s+(\w+).*?^\s*endmodule', models, re.S | re.M)}; lost = sorted(x for x in need if x.startswith('sg13') and x not in mods)
    if lost: raise KeyError(f'no model for {", ".join(lost)}')
    a, b = os.path.join(out, 'netlist.v'), os.path.join(out, 'cells.v'); open(a, 'w').write(net)
    open(b, 'w').write('`timescale 1ns/1ps\n' + UDP + '\n'.join(mods[x] for x in sorted(need) if x in mods) + '\n' + '\n'.join(re.sub(r'#0\s*;', ';', re.sub(r'\bspecify\b.*?\bendspecify\b', '', open(f).read(), flags=re.S)) for f in mem)); return a, b


if __name__ == '__main__':                                                # for your own tests: netlist.py RUN OUT [PDK folder] writes OUT/netlist.v and OUT/cells.v. Compile both with -DSYNTHESIS -DFUNCTIONAL
    import sys
    if len(sys.argv) < 3: sys.exit('netlist.py RUN OUT [PDK folder]')
    os.makedirs(sys.argv[2], exist_ok=True); print(*write(*sys.argv[1:4]))
