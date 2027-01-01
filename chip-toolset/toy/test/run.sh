#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# run.sh SEED: one random test
d=$(mktemp -d); iverilog -g2012 -o $d/t src/toy.v test/tb.v && vvp $d/t +seed=$1 | tee $d/o; grep -q '^ok' $d/o; r=$?; rm -r $d; exit $r
