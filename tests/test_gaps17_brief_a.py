"""brief.py local signal helpers (_dedupe, _stale_items, _todo_items, _debt_items,
_untested_items, stored_scan, scan_age). Git and workspace checks are faked; the
only files touched are under tmp_path.

Probe outcomes: the root-level vendor/ TODO filter is a strict xfail (defect at
brief.py:152). The unknown-tag cap and the substring test-name match were
dropped: each rests on a comment or docstring, not on code that contradicts
the code's own intent.
"""

import pytest

from claude_sessions import brief, repos, workspace


@pytest.fixture(autouse=True)
def _no_real_git(monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: None)


def _git_returns(monkeypatch, out):
    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: out)


def test_dedupe_order_case_and_cap():
    items = [('idea', 'Alpha'), ('todo', 'Beta'), ('bogus', 'Gamma'),
             ('vuln', 'Delta'), ('todo', 'beta'), ('fix', '   '),
             ('debt', None), ('info', 'Epsilon')]
    assert brief._dedupe(items) == [
        ('vuln', 'Delta'), ('todo', 'Beta'), ('idea', 'Alpha'),
        ('info', 'Epsilon'), ('bogus', 'Gamma')]
    many = [('todo', f'item {i}') for i in range(30)]
    kept = brief._dedupe(many)
    assert len(kept) == brief.MAX_SUGGESTIONS
    assert kept[0] == ('todo', 'item 0')
    assert kept[-1] == ('todo', 'item 23')


def test_stale_items_filters_and_formats(monkeypatch):
    checks = [
        {'name': 'docs', 'state': 'stale', 'detail': 'Docs are old'},
        {'name': 'map', 'state': 'stale', 'detail': 'Map is old'},
        {'name': 'fresh', 'state': 'fresh', 'detail': 'ok'},
        {'name': 'docs', 'state': 'stale', 'detail': 'Off here',
         'applicable': False},
        {'name': 'unweighted', 'state': 'stale', 'detail': 'Ignored'},
    ]
    monkeypatch.setattr(workspace, 'compute_status',
                        lambda project_path, proj_folder=None:
                        (None, None, checks, 0, None))
    monkeypatch.setattr(workspace, '_WEIGHTS',
                        {'docs': 10, 'map': 5, 'fresh': 3})
    monkeypatch.setattr(workspace, '_FIXES', {'docs': 'run the doc refresh'})
    assert brief._stale_items('proj', None) == [
        ('stale', 'Docs are old — run the doc refresh (+10% freshness)'),
        ('stale', 'Map is old (+5% freshness)')]


def test_stale_items_when_status_raises(monkeypatch):
    def boom(project_path, proj_folder=None):
        raise OSError('workspace unreadable')
    monkeypatch.setattr(workspace, 'compute_status', boom)
    assert brief._stale_items('proj', None) == []


@pytest.mark.parametrize('out', [None, ''])
def test_todo_items_empty_git_output(monkeypatch, out):
    _git_returns(monkeypatch, out)
    assert brief._todo_items('proj') == []


def test_todo_items_cap_tail_row(monkeypatch):
    lines = '\n'.join(f'src/m{i}.py:{i + 1}:# TODO fix {i}' for i in range(6))
    _git_returns(monkeypatch, lines)
    assert brief._todo_items('proj') == (
        [('todo', f'src/m{i}.py:{i + 1} — TODO fix {i}') for i in range(4)]
        + [('todo', '…and 2 more TODO/FIXME marker(s)')])


def test_todo_items_skips_nested_vendor(monkeypatch):
    _git_returns(monkeypatch,
                 'pkg/vendor/x.js:1:// TODO hidden\n'
                 'src/a.py:5:# TODO real')
    assert brief._todo_items('proj') == [('todo', 'src/a.py:5 — TODO real')]


@pytest.mark.xfail(strict=True, reason=(
    "brief.py:152 tests '/vendor/' in the path, which needs a leading slash, "
    "so a tracked root-level vendor/lib.js is not skipped"))
def test_todo_items_skips_root_vendor(monkeypatch):
    _git_returns(monkeypatch,
                 'vendor/lib.js:3:// TODO fix\n'
                 'src/a.py:5:# TODO real')
    assert brief._todo_items('proj') == [('todo', 'src/a.py:5 — TODO real')]


def test_debt_items_split_and_cap(monkeypatch):
    _git_returns(monkeypatch, '\n'.join([
        'src/a.py:3:# ponytail: skip the cache, add when slow',
        'src/b.py:9:# ponytail: flat file, add a db later',
        'src/c.py:12:x = 1  # ponytail: hardcoded, add config later',
        'src/d.py:20:# ponytail: dropped by the cap',
        'src/e.py:2',
    ]))
    assert brief._debt_items('proj') == [
        ('debt', 'src/a.py:3 — deferred: skip the cache, add when slow'),
        ('debt', 'src/b.py:9 — deferred: flat file, add a db later'),
        ('debt', 'src/c.py:12 — deferred: hardcoded, add config later'),
    ]


def _project(tmp_path, modules, tests):
    proj = tmp_path / 'proj'
    (proj / 'pkg').mkdir(parents=True)
    (proj / 'pkg' / '__init__.py').write_text('', encoding='utf-8')
    for m in modules:
        (proj / 'pkg' / f'{m}.py').write_text('', encoding='utf-8')
    if tests is not None:
        (proj / 'tests').mkdir()
        for t in tests:
            (proj / 'tests' / f'test_{t}.py').write_text('', encoding='utf-8')
    return str(proj)


def test_untested_items_convention_guard(tmp_path):
    assert brief._untested_items(
        _project(tmp_path / 'none', ['alpha'], None)) == []
    assert brief._untested_items(
        _project(tmp_path / 'empty', ['alpha'], [])) == []
    assert brief._untested_items(
        _project(tmp_path / 'mostly', ['alpha', 'bravo', 'charlie'],
                 ['alpha'])) == []
    assert brief._untested_items(
        _project(tmp_path / 'few', ['alpha', 'bravo'], ['alpha', 'zulu'])) == [
        ('test', 'no test file for: bravo')]
    assert brief._untested_items(
        _project(tmp_path / 'capped',
                 ['alpha', 'bravo', 'charlie', 'delta', 'echo', '_private'],
                 ['golf', 'hotel', 'india', 'juliet', 'kilo'])) == [
        ('test', 'no test file for: alpha, bravo, charlie (+2 more)')]


def test_stored_scan_filters_dismissed_and_age():
    mem = {brief.SCAN_KEY: {
        'at': '2026-07-05T10:00',
        'dismissed': ['gone'],
        'items': [{'kind': 'idea', 'text': 'keep'},
                  {'kind': 'fix', 'text': 'gone'},
                  {'kind': 'fix'},
                  {'kind': 'fix', 'text': ''}]}}
    assert brief.stored_scan(mem) == [{'kind': 'idea', 'text': 'keep'}]
    assert brief.scan_age(mem) == '2026-07-05T10:00'
    assert brief.stored_scan(None) == []
    assert brief.scan_age({}) == ''
