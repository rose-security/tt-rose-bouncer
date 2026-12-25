#!/bin/bash
# Everything except the layout and the planted bugs. About 5 minutes on a laptop.
cd "$(dirname "$0")/.." || exit 1
bad=0; t() { local n=$1; shift; if out=$("$@" 2>&1); then echo "ok    $n: $(echo "$out" | grep -v '^$' | tail -1 | cut -c1-100)"; else echo "FAIL  $n"; echo "$out" | tail -15; bad=1; fi; }
{ make -C model && make -C sim cosim board; } >/dev/null 2>&1 || { echo "the model or the simulators do not build"; exit 1; }
t "model by itself" ./model/build/selftest
t "chip against model" ./sim/obj_cosim/cosim ${1:-1} 800 4000
for x in t_basic t_middle t_firewall t_gate t_host; do t $x python3 test/$x.py; done
t "all languages" python3 test/run.py
command -v cocotb-config >/dev/null && t "Tiny Tapeout test" sh -c 'cd test && make -B FST= && ! grep -q "<failure" results.xml && echo "3 tests"' || echo "skip  Tiny Tapeout test (no cocotb here)"
exit $bad
