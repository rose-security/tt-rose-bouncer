#!/bin/bash
# The hostile test of the flash gate with two more things: a frame that ends right after the 8th clock edge, and a flash that still reads a bit HO ns after
# the edge. The older test did not notice the bug `hole5`, only the proof did. Run it in the top folder of this repository.   SPDX-License-Identifier: Apache-2.0
O=$(mktemp -d); trap 'rm -rf "$O"' EXIT
python3 - sim/tb_gate.v "$O/tb.v" <<'P' || exit 1
import sys
t = open(sys.argv[1]).read()
def r(a, b):
    global t
    assert t.count(a) == 1, a; t = t.replace(a, b)
r("  always @(f_di) t_di = $realtime;\n", """  always @(f_di) t_di = $realtime;
  real ho = 1.0; realtime t_ck = -1000; integer nn = 0;            // nn: like n, but it stays when the frame ends
  always @(negedge f_cs) nn = 0;
  always @(posedge f_ck) if (f_cs === 1'b0) begin t_ck = $realtime; nn = nn + 1; end
  always @(f_di) if ($realtime - t_ck < ho && nn == 8 && allow[{sh[7:1], f_di}] !== 1'b1) begin
    bad = bad + 1; if (bad < 9) $display("  the data moved %0.2f ns after the 8th edge: the flash can hold forbidden command %02x at %0t", $realtime - t_ck, {sh[7:1], f_di}, $realtime);
  end
""")
r("kind = $urandom(seed) % 8;", "kind = $urandom(seed) % 9;")
r("        if (kind == 4 && i == at) begin #(rr(0.1, 5)) ck = 0; end else #(h) ck = 0;", "        if (kind == 8 && i == 7) begin #(rr(0, 4)) cs = 1; #(h) ck = 0; end\n        else if (kind == 4 && i == at) begin #(rr(0.1, 5)) ck = 0; end else #(h) ck = 0;")
open(sys.argv[2], 'w').write(t)
P
iverilog -g2012 -DBN_BEHAV_MEM -DBN_BEHAV_ICG -DBN_GATE_TIMING -o "$O/t.vvp" "$O/tb.v" src/project.v src/bn_*.v > "$O/log" 2>&1 || { tail "$O/log"; exit 1; }
for s in 1 2 3 4; do vvp "$O/t.vvp" +seed=$s +frames="${1:-1500}" > "$O/$s.out" 2>&1 & done; wait
grep -h "can hold" "$O"/*.out | head -3; grep -h "frames\|^log" "$O"/*.out; [ "$(grep -hc ' 0 wrong, flash broken into 0 times' "$O"/*.out | grep -c 1)" = 4 ]
