"""audit.py NAME transcript.jsonl: every tool call of a blind session, and everything outside its own folder"""
import json, re, sys, os
n, f = sys.argv[1:3]; home = f'/scratchpad/trial/{n}'; calls = []; 
for l in open(f):
    try: m = json.loads(l)
    except ValueError: continue
    c = (m.get('message') or {}).get('content')
    for x in c if isinstance(c, list) else []:
        if x.get('type') == 'tool_use': calls.append((x['name'], x.get('input', {})))
out = []
for name, i in calls:
    s = json.dumps(i, ensure_ascii=False)
    if name in ('WebFetch', 'WebSearch'): out.append((name, i.get('url') or i.get('query'))); continue
    if name == 'SubagentHandback': continue
    for p in re.findall(r"(?:~|/(?:Users|opt|private|tmp|etc|usr|var))[^\s\"'`;|)>,\\]*", s):
        if home not in p and 'decoders/' + n not in p and p not in ('/dev/null', '/tmp'): out.append((name, p))
    if re.search(r'\.\./\.\.', s): out.append((name, '../..'))
print(n, len(calls), 'tool calls;', {k: sum(1 for a, _ in calls if a == k) for k in {a for a, _ in calls}})
for x in dict.fromkeys(out): print('   ', *x)
