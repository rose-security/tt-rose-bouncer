#!/usr/bin/env python3
"""The PDK's cell models have no delays. The flash gate looks at its own clock through delay cells and stops a frame whose pulses
have no length. For the netlist test the delay cell gets 0.35 ns here, about what it has in the layout; all other cells stay as they are.
  python3 tools/slowcells.py stdcell.v out.v        SPDX-License-Identifier: Apache-2.0"""
import re, sys
t = open(sys.argv[1]).read()
t, n = re.subn(r'(module \w+_dlygate4sd3_1\b.*?\bbuf)\s*(\(\s*\w+\s*,\s*A\s*\))', r'\1 #0.35 \2', t, count=1, flags=re.S)
if n != 1: sys.exit('no delay cell in ' + sys.argv[1])
open(sys.argv[2], 'w').write(t)
