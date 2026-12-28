#!/bin/bash
# Can the chip be taught languages that came after it? Puts the chip of version 1 (its Verilog as it was on 25 December, from the git history)
# under today's languages and runs them all. test/old_chip.sh [setup ...]. About 2 minutes with 15 cores.   SPDX-License-Identifier: Apache-2.0
V1=9493fb0047a746f4e8214cd3d71d4ec14e05c3fa
cd "$(dirname "$0")/.." || exit 1
git cat-file -e $V1 2> /dev/null || git fetch -q --depth 1 https://github.com/rose-security/tt-rose-bouncer.git $V1 || { echo "needs the git history"; exit 1; }
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
cp -R programs test tools sim "$D" && rm -rf "${D:?}"/sim/obj_* "${D:?}"/sim/libbsim.* "${D:?}"/sim/results.json && G=$(git rev-parse --show-toplevel) || exit 1
git -C "$G" archive $V1 src | tar -x -C "$D" && git -C "$G" ls-tree --name-only $V1:programs | sed 's/\.bn$//' > "$D/old" || exit 1
cd "$D" || exit 1
sed -i.x 's# ../src/bn_eth.v##' sim/Makefile                                                 # version 1 had no Ethernet
sed -i.x 's/^  for (int i = 0; i < 8; i++) { o\[i\] = COV.*/  for (int i = 0; i < 16; i++) o[i] = 0; (void)r;/' sim/bsim.cpp      # and no counter of program lines for the tests
make -C sim board > make.log 2>&1 || { tail -20 make.log; exit 1; }
python3 test/t_late.py > /dev/null 2>&1 && { echo "this is not the old chip: it knows the ! mark of version 2"; exit 1; }
python3 test/run.py "$@" > run.log 2>&1; r=$?; grep -E 'FAIL|^   (one bus|middle)' run.log
python3 - sim/results.json old $r <<'P'
import json, sys, os
if not os.path.exists(sys.argv[1]): print('all right on the chip of version 1' if sys.argv[3] == '0' else 'not all right'); sys.exit()        # only some setups: no count
r = json.load(open(sys.argv[1])); old = set(open(sys.argv[2]).read().split()); n = [v for v in r.values() if v['prog'] not in old]; ok = [v for v in n if v['one'] == 'ok' and v['middle'] in ('ok', '-')]
print(f"written after version 1: {len({v['prog'] for v in n})} programs, {len(n)} setups. On the unchanged chip of version 1: {len({v['prog'] for v in ok} - {v['prog'] for v in n if v not in ok})} programs, {len(ok)} setups are right")
P
exit $r
