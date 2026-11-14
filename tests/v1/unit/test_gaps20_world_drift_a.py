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


def test_pins_first_token_documents_operator_blindness():
    """PREMISE, pinned by design: _version_of takes the first digit run and ignores the
    operator, so '<2' and '>=2' both pin '2' (drift.py:52-53 documents "no resolver").
    test_gaps_core_world_drift.py:139-148 pins the same blindness for '>=2.0, ~=1.9.3'.
    This test documents it for '<2' and '>=2'; it is not a defect to fix.
    """
    assert drift._pins('<2', '2') is True
    assert drift._pins('>=2', '2') is True
    assert drift._pins('<2', '1') is False
    p = _payload(dependencies=[{'name': 'lib', 'spec': '<2', 'manifest': 'pyproject.toml'}])
    (f,) = drift.evaluate(p, [_c('framework_pinned', {'package': 'lib', 'version': '2'})])
    assert f['status'] == 'satisfied'
    (f,) = drift.evaluate(p, [_c('framework_pinned', {'package': 'lib', 'version': '1'}, i=2)])
    assert f['status'] == 'violated'
    assert f['reason'] == "lib is declared as '<2', not 1"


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
    assert drift._version_of('>=2.0, ~=1.9.3') == '2.0'
    assert drift._version_of('^19') == '19'
