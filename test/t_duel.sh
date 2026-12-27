#!/bin/bash
# Rose Bouncer and PinV as flash firewalls on the same test bench (sim/tb_duel.v).   SPDX-License-Identifier: Apache-2.0
#   git clone https://github.com/Edoouuard/protocol-emulator-ASIC pinv && git -C pinv checkout a6cd09c
#   test/t_duel.sh pinv          SRC=folder: another version of Rose Bouncer. Needs Icarus and Python. One minute with 12 processors.
R=$(cd "${0%/*}/.." && pwd); P=$(cd "${1:?folder with PinV}" && pwd) || exit 1; B=${SRC:-$R/src}; O=$(mktemp -d) && cd "$O" || exit 1; trap 'rm -rf "$O"' EXIT
N=$(python3 -I -c "import sys; b = open(sys.argv[1], 'rb').read(); open('pinv.hex', 'w').write('\n'.join('%02x' % x for x in b)); print(len(b))" "$P/test/programs/spi_firewall.bin") || exit 1
iverilog -g2012 -DPINV -o p.sim "$R/sim/tb_duel.v" "$P"/src/{project,pinv_io,pinv_loader,pinv_witness,picorv32}.v 2> p.log || { cat p.log; exit 1; }
iverilog -g2012 -DBN_BEHAV_MEM -DBN_BEHAV_ICG -DBN_GATE_TIMING -o b.sim "$R/sim/tb_duel.v" "$B/project.v" "$B"/bn_*.v 2> b.log || { cat b.log; exit 1; }
show() { for f in "$@"; do while read -r l; do case $l in RESULT*) echo "  ${l#RESULT }";; *forbidden*) echo "  $l";; esac; done < "$f"; done; }
SLOW="15000 10000 7000 6000 5000 2000 500"; FAST="500 50 20 12.5 10"
for h in $SLOW; do vvp p.sim +len="$N" +h="$h" +gap=50000 +n=20 > "p$h" & done
for h in $FAST; do vvp b.sim +h="$h" +gap=100 +n=200 > "b$h" & done; wait
echo "PinV, legal reads and forbidden commands in turn"; for h in $SLOW; do show "p$h"; done
echo "Rose Bouncer, the same"; for h in $FAST; do show "b$h"; done
for s in 1 2 3 4 5 6 7 8 9 10; do vvp p.sim +len="$N" +h=7000 +gap=50000 +hostile=50 +seed=$s > "hp$s" & vvp b.sim +h=10 +gap=60 +hostile=2000 +seed=$s > "hb$s" & done; wait
echo "PinV, hostile controller"; show hp*; echo "Rose Bouncer, hostile controller"; show hb*
