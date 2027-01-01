#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Our own tests in a small version, for the exam: chip against model, host port, gate, and the languages of the exam. Works in a copy, changes nothing.
cd "$(dirname "$0")" || exit 1; D=$(mktemp -d); trap 'rm -rf "$D"' EXIT; mkdir "$D/programs" "$D/docs"
for x in src sim test tools model; do mkdir "$D/$x"; (cd "$x/" && tar -cf - --exclude 'obj_*' --exclude '*.log' --exclude '*.dylib' --exclude build --exclude __pycache__ --exclude sim_build --exclude '*.fst' .) | tar -xf - -C "$D/$x"; done
cp library/*.bn "$D/programs/"; cp programs/*.bn "$D/programs/"; cp docs/*.md "$D/docs/"
J=${EXAM_JOBS:-4}; sed -i.bak "s/-j 8/-j $J/" "$D/sim/Makefile"; sed -i.bak "s/min(12, os.cpu_count() or 4)/$J/" "$D/test/run.py"; cd "$D" || exit 1
make -C sim cosim board > build.log 2>&1 || { tail -5 build.log; echo "does not build"; exit 1; }
sim/obj_cosim/cosim 77 "${RUNS:-300}" 4000 > c.log 2>&1 && grep -q 'no difference' c.log || { tail -3 c.log; echo "chip and model differ"; exit 1; }
for t in t_host t_basic t_gate t_late; do python3 test/$t.py > $t.log 2>&1 && grep -q 'failures: 0' $t.log || { tail -3 $t.log; echo "$t failed"; exit 1; }; done
python3 test/run.py uart spi spi_cpha1 spi_cpha0 i2c onewire i2s can lin break_uart pulse_bits nec rc5 ps2 swd jtag mdio microwire modbus usb_ls dali > l.log 2>&1 && grep -q ' 0 problems' l.log || { grep -A2 FAIL l.log | head -6; tail -1 l.log; echo "languages failed"; exit 1; }
echo "all tests passed"
