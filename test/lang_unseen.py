# Readers by somebody else: readers_*.py were written from the published formats and recordings of the wires, by AI sessions that never saw our programs.
# Each file has READERS = {setup: (reader, what it has to read)}. A reader only gets the edges on the wires. See docs/VERIFICATION.md, section 3.
import functools as _ft, glob as _g, os as _o, runpy as _r
def _judge(f, want, b, w):
    try: got = f(b, w)
    except Exception as e: return f'unseen reader: {type(e).__name__}: {e}'
    return None if got == want else f'unseen reader: got {got}, want {want}'
for _p in sorted(_g.glob(_o.path.join(_o.path.dirname(_o.path.abspath(__file__)), 'readers_*.py'))) if '__file__' in globals() else ():
    for _n, (_f, _w) in _r.run_path(_p)['READERS'].items():
        _l = next(x for x in ALL if x['name'] == _n); assert not _l.get('check'), _n; _l['check'] = _ft.partial(_judge, _f, _w)
