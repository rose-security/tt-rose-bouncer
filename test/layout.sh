#!/bin/bash
# Everything that can only be checked on a finished layout, in one go.   SPDX-License-Identifier: Apache-2.0
#   PDK_ROOT=... test/layout.sh <LibreLane run folder> [frames of the hostile controller]
# 1. no setup or hold violation in any corner   2. where two clocks meet   3. the delays that the proof needs
# 4. power reaches every cell and every SRAM   5. the Tiny Tapeout test on the netlist (needs cocotb)
# 6. the hostile controller with the delay of every wire, three corners
R=$(cd "$1" && pwd) || exit 1; F=${2:-300}; cd "$(dirname "$0")/.." || exit 1; D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; bad=0
say() { if [ "$1" = 0 ]; then echo "ok    $2"; else echo "FAIL  $2"; bad=1; fi; }
NL=$(ls "$R"/final/nl/*.nl.v) || exit 1; export NL
python3 - "$R/final/metrics.json" <<'P'
import json, sys
m = json.load(open(sys.argv[1])); n = {k: m.get(k) for k in ('timing__setup_vio__count', 'timing__hold_vio__count', 'route__drc_errors', 'design__lvs_error__count', 'antenna__violating__nets')}
print('     ', ', '.join(f'{k} {v}' for k, v in n.items())); print(f"      setup {m['timing__setup__ws']:.3f} ns, hold {m['timing__hold__ws']:.3f} ns to spare in the worst corner"); sys.exit(any(v != 0 for v in n.values()))
P
say $? "layout without violations"
python3 -I tools/cdc.py "$NL" > "$D/cdc" 2>&1; say $? "two clocks: $(tail -1 "$D/cdc")"
python3 tools/gate_sta.py "$R" > "$D/sta" 2>&1; say $? "delays that the proof needs"; cat "$D/sta"
python3 tools/power_check.py "$R" > "$D/power" 2>&1; say $? "power reaches every cell and SRAM: $(tail -1 "$D/power")"
if python3 -c 'import cocotb' 2> /dev/null; then
  cp -R test tools src programs "$D"/ && cp "$NL" "$D/test/gate_level_netlist.v"
  (cd "$D/test" && make -B GATES=yes FST= > ../gl 2>&1 && python3 -m cocotb_tools.check_results results.xml > /dev/null); say $? "Tiny Tapeout test on the netlist: $(grep -o 'TESTS=.*SKIP=[0-9]*' "$D/gl")"; grep "Error:\|FAIL  " "$D/gl" | head -5
else echo "skip  Tiny Tapeout test on the netlist (no cocotb here)"; fi
for c in nom_slow_1p08V_125C nom_typ_1p20V_25C nom_fast_1p32V_m40C; do
  SDF=$(ls "$R"/final/sdf/$c/*.sdf) test/t_gate_time.sh "$F" 1.5 21 22 > "$D/$c" 2>&1; echo $? > "$D/$c.r" &
done; wait
for c in nom_slow_1p08V_125C nom_typ_1p20V_25C nom_fast_1p32V_m40C; do say "$(cat "$D/$c.r")" "hostile controller, $c"; grep frames "$D/$c" | sed 's/^/      /'; done
exit $bad
