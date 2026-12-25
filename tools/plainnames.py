#!/usr/bin/env python3
"""Icarus cannot find instances like \\u_gate.u_dc.g[0].dly from a delay file: it takes the dots for a hierarchy.
This writes the netlist and the delay file again with plain names. It leaves out what Icarus cannot read: empty delays, and the
delays of the four memories (their pins are buses); the memories then answer with the delay of their own model.   SPDX-License-Identifier: Apache-2.0
  python3 tools/plainnames.py netlist.nl.v delays.sdf out.v out.sdf"""
import re, sys
MAP = {'.': '_D_', '[': '_L_', ']': '_R_', '$': '_S_', '/': '_H_', ':': '_C_'}
plain = lambda n: 'n_' + ''.join(MAP.get(c, c) for c in n)
nl, sdf, onl, osdf = sys.argv[1:]
t = re.sub(r'\\(\S+)\s', lambda m: plain(m[1]) + ' ', open(nl).read())
open(onl, 'w').write(t)
name = re.compile(r'(?:\w|\\.)*\\(?:.(?:\w|\\.)*)')                       # a name with at least one escaped character
out, cell = [], []
with open(sdf) as f, open(osdf, 'w') as o:
    for l in f:
        if '\\' in l: l = name.sub(lambda m: plain(re.sub(r'\\(.)', r'\1', m[0])), l)
        if l.startswith(' (CELL'): cell = [l]; continue
        if l.startswith((' (VOLTAGE', ' (PROCESS', ' (TEMPERATURE')): continue
        if not cell: o.write(l); continue
        cell.append(l)
        if l.startswith(' )'):
            if 'RM_IHPSG13' not in cell[1]: o.writelines(x for x in cell if '()' not in x or 'IOPATH' not in x)
            cell = []
