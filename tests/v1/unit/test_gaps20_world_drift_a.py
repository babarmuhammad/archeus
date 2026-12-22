"""T-1644: gap probes for archeus/core/world/drift.py token, _finding, _edges_finding,
_version_of and _pins (24-105). drift.py is a pure function of plain dicts: no seam, no
database, no subprocess, nothing platform-dependent.

Probes already pinned by test_gaps_core_world_drift.py and not repeated here: the
20-entry violation cap (line 39), the token digest and its order and version
sensitivity (line 99), the unknown-kind reason (line 68).
"""

from archeus.core.world import drift


def _c(kind, spec, i=1, v=1, statement='do not look both ways'):
    return {'id': 'kno_%026d' % i, 'version': v, 'statement': statement,
            'constraint': None if kind is None else {'kind': kind, 'spec': spec}}


def _payload(files=(), edges=(), dependencies=(), truncated=False):
    return {'files': list(files), 'edges': [list(e) for e in edges],
            'dependencies': [dict(d) for d in dependencies],
            'truncated': truncated}


def test_pins_read_the_operator_so_a_range_pins_nothing():
    """fyq1696 replaced the earlier premise that the first digit run is the pin whatever
    the operator: '<2' is not a pin on 2, and not a wrong version either."""
    assert drift._pins('<2', '2') is False
    assert drift._pins('>=2', '2') is False
    assert drift._pins('==2', '2') is True
    p = _payload(dependencies=[{'name': 'lib', 'spec': '<2', 'manifest': 'pyproject.toml'}])
    (f,) = drift.evaluate(p, [_c('framework_pinned', {'package': 'lib', 'version': '2'})])
    assert (f['status'], f['reason']) == (
        'unchecked', "lib is declared as the range '<2', which pins no version")


def test_edges_finding_precedence_bad_then_truncated():
    c = _c('forbid_dependency', {'from': 'app/*', 'to': 'bad/*'})
    bad = [['app/a.py', 'bad/x.py']]
    (f,) = drift.evaluate(_payload(edges=bad, truncated=True), [c])
    assert (f['status'], f['reason']) == ('violated', '1 import(s) break it')
    (f,) = drift.evaluate(_payload(edges=[], truncated=True), [c])
    assert (f['status'], f['reason']) == ('unchecked', 'graph_truncated')
    (f,) = drift.evaluate(_payload(edges=[], truncated=False), [c])
    assert (f['status'], f['reason']) == ('satisfied', None)


def test_version_of_first_digit_run_or_none():
    assert drift._version_of(None) is None
    assert drift._version_of('') is None
    assert drift._version_of('latest') is None
    assert drift._version_of('1.2.3-rc1') == '1.2.3'
    assert drift._version_of('>=2.0, ~=1.9.3') is None
    assert drift._version_of('^19') == '19'
