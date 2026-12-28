#!/bin/bash
# Everything except the layout and the planted bugs. The parts run side by side: about 4 minutes on a laptop with 15 cores.
# PART=2/3 test/all.sh: only the second third, for several small machines. Where $CI is set, every result is printed at once.
cd "$(dirname "$0")/.." || exit 1
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; n=0
t() { local i=$1; shift; n=$((n + 1)); [ -z "$PART" ] || [ $((n % ${PART#*/})) = $((${PART%/*} % ${PART#*/})) ] || return 0; local f; f=$D/$(printf %02d $n); { { if "$@" > "$f.log" 2>&1; then echo "ok    $i: $(grep -v '^$' "$f.log" | tail -1 | cut -c1-100)"; else echo "FAIL  $i"; grep -A3 -E 'FAIL|Error' "$f.log" | head -40; echo "      the end of it:"; tail -5 "$f.log"; touch "$D/bad"; fi; } > "$f.out"; [ -z "$CI" ] || cat "$f.out"; } & }
{ make -C model && make -C sim cosim board eth; } > "$D/build" 2>&1 || { tail -20 "$D/build"; echo "the model or the simulators do not build"; exit 1; }
s=${1:-1}
t "model by itself" ./model/build/selftest
for i in 0 1; do t "chip against model, seed $((s + i))" ./sim/obj_cosim/cosim $((s + i)) 800 4000; done
t "hostile controller, select-wire languages" python3 test/t_break.py 400 "$s"
t "languages behind transceivers" python3 test/t_xcvr.py
for x in t_basic t_middle t_firewall t_gate t_host t_late t_first t_manual t_chain t_links; do t $x python3 test/$x.py; done
command -v iverilog > /dev/null && { t "flash gate with real delays, hostile controller" test/t_gate_time.sh; t "web page against the Verilog" python3 tools/page.py --check; }
for x in rmii_tx rmii_rx rmii_rx_neg duplex firewall tricks man_rx man_tx guard race regs; do t "Ethernet, $x" ./sim/obj_eth/eth $x "$s"; done
wait
PART= t "all languages" env PART="$PART" python3 test/run.py                # in every part, each with its own share of the languages
command -v cocotb-config > /dev/null && t "Tiny Tapeout test" sh -c 'cd test && make -B FST= && ! grep -q "<failure" results.xml && echo "$(grep -o "<testcase" results.xml | grep -c .) tests, 0 failed"'
wait; [ -n "$CI" ] || cat "$D"/*.out; command -v cocotb-config > /dev/null || echo "skip  Tiny Tapeout test (no cocotb here)"
[ ! -e "$D/bad" ]
