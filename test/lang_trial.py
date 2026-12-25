# The five languages of the blind trial (docs/TRIAL.md): programs and test entries as the sessions left them, nothing changed.
for _n in ('parallel', 'sda2506', 't55xx', 'em4305', 'dsi'):
    _p = _o.path.join(_o.path.dirname(_o.path.abspath(__file__)), 'trial', _n + '.py'); _d = {}
    exec(compile(open(_p).read(), _p, 'exec'), _d); ALL.append(_d['ALL'][0])
