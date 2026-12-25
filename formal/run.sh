#!/bin/bash
# The proofs, side by side. Needs yosys, sby, yices, and a python3 with `click` (for the traces).   SPDX-License-Identifier: Apache-2.0
# run.sh [seconds for each] [task ...]     tasks: see gate.sby; the number says how many cells the counters are late
cd "$(dirname "$0")" || exit 1
s=${1:-14400}; shift; [ $# -gt 0 ] || set -- same cover join {command,flash,count,match,hit,address}_{2,3,4}
for t in "$@"; do sleep 1; timeout "$s" sby -f gate.sby "$t" > "gate_$t.log" 2>&1 & done; wait
if grep -l "implicitly declared" gate_*.log; then echo "a name in the proof is not connected"; exit 1; fi
r=0; for t in "$@"; do x=$(grep -hoE "DONE.*|failed assertion.*" "gate_$t.log" | tail -1); echo "$t: ${x:-no answer in time}"; case "$x" in *PASS*) ;; *) r=1 ;; esac; done; exit $r
