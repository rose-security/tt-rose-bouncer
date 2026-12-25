#!/bin/bash
# The flash gate with real delays against a hostile controller (sim/tb_gate.v).   SPDX-License-Identifier: Apache-2.0
#   t_gate_time.sh [frames] [set-up time of the flash in ns] [seeds ...]
#   NL=netlist.nl.v SDF=file.sdf PDK_ROOT=... t_gate_time.sh ...      the finished layout with its real delays
cd "$(dirname "$0")/.." || exit 1
F=${1:-1500}; U=${2:-1.5}; shift 2; [ $# -gt 0 ] || set -- 1 2 3 4; O=$(mktemp -d); trap 'rm -rf "$O"' EXIT
if [ -n "$NL" ]; then
  L=$PDK_ROOT/ihp-sg13cmos5l/libs.ref
  python3 tools/plainnames.py "$NL" "$SDF" "$O/n.v" "$O/n.sdf" && X=+doze &&
  iverilog -g2012 -gspecify -ginterconnect -Ttyp -DGL_TEST -DSDF="\"$O/n.sdf\"" -o "$O/t.vvp" sim/tb_gate.v "$O/n.v" "$L"/sg13cmos5l_stdcell/verilog/*.v "$L"/sg13cmos5l_sram/verilog/RM_IHPSG13_1P_{256x32_c2_bm_bist,core_behavioral_bm_bist}.v > "$O/log" 2>&1
else iverilog -g2012 -DBN_BEHAV_MEM -DBN_BEHAV_ICG -DBN_GATE_TIMING -o "$O/t.vvp" sim/tb_gate.v src/project.v src/bn_*.v > "$O/log" 2>&1; fi || { tail "$O/log"; exit 1; }
for s in "$@"; do vvp "$O/t.vvp" +seed="$s" +frames="$F" +su="$U" $X > "$O/$s.out" 2>&1 & done; wait
grep -h "frames\|^log" "$O"/*.out; grep -h "SDF ERROR" "$O"/*.out | cut -c1-200; grep -h "^log" "$O"/*.out | grep -qv " 0 not true, 0 missing" && exit 1
[ "$(grep -hc ' 0 wrong, flash broken into 0 times' "$O"/*.out | grep -c 1)" = $# ]
