"""Do all links in the documents lead somewhere? Files and headings.   python3 test/t_links.py   SPDX-License-Identifier: Apache-2.0"""
import glob, os, re, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); bad = n = 0
def anchors(f): return {re.sub(r'[^\w\- ]', '', re.sub(r'`|\*|\[([^\]]*)\]\([^)]*\)', r'\1', h).strip().lower()).replace(' ', '-') for h in re.findall(r'^#+ (.*)$', open(f).read(), re.M)}
for f in sorted(glob.glob(R + '/*.md') + glob.glob(R + '/docs/*.md') + glob.glob(R + '/test/*.md')):
    t = re.sub(r'^```.*?^```', '', open(f).read(), flags=re.S | re.M)
    for l in re.findall(r'\]\(([^)\s]+)\)', t):
        if re.match(r'\w+:|\.\./\.\./', l): continue                    # the web, and GitHub's own pages
        n += 1; p, _, a = l.partition('#'); q = os.path.normpath(os.path.join(os.path.dirname(f), p)) if p else f
        if not os.path.exists(q) or a and a not in anchors(q): bad += 1; print('broken:', os.path.relpath(f, R), '->', l)
    for x in re.findall(r'@[A-Z][A-Z0-9]+@', t): bad += 1; print('not filled in:', os.path.relpath(f, R), x)
print(f'{n} links, {bad} problems'); sys.exit(bad > 0)
