"""T-3495 (F1 of .collab/QWEN-REVIEW-T-9618-qwen.md, first half): `_sweep_loops`
builds a `schtasks /tn` task name straight from `archeus-loops.json` rows without
ever asking whether the row's `id` is an id, while the house shape check
(`checkpoints._PLAIN_SID`, the one launch.py:95 applies before an id reaches a
child) sits unused. A foreign id means a wrong `schtasks /delete`; an id starting
with `-` or `/` is read as another switch. The filter sits on `rows` above the
`proc.WINDOWS` branch, so the crontab half reports the same refusal.

Every probe is faked: `loops.proc.run` is patched for the whole test, so no real
`schtasks`, no real `crontab`, no thread, no sleep, no socket; the registry is
written with `loops._save` into the test's own `tmp_path`, and the "hostile" ids
are strings in a fixture, not payloads.

Rig copied from tests/test_fyq539_rows.py (the `_Cron`/`_posix` helpers)."""

import re
from types import SimpleNamespace

import pytest

from claude_sessions import loops


@pytest.fixture(autouse=True)
def _isolated_homes(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def _res(rc=0, out='', err=''):
    return SimpleNamespace(returncode=rc, stdout=out, stderr=err)


def _win(monkeypatch, calls):
    """Windows rig: every schtasks verb 'succeeds', every argv is recorded."""
    def fake(args, **kw):
        calls.append(list(args))
        return _res(0, '', '')
    monkeypatch.setattr(loops.proc, 'WINDOWS', True)
    monkeypatch.setattr(loops.proc, 'run', fake)


class _Cron:
    def __init__(self, text=''):
        self.text = text

    def run(self, args, **kw):
        if args[:2] == ['crontab', '-l']:
            if not self.text:
                return _res(1, '', 'no crontab for user')
            return _res(0, self.text, '')
        if args[:2] == ['crontab', '-']:
            self.text = kw.get('stdin') or ''
            return _res(0)
        raise AssertionError(args)


def _posix(monkeypatch, cron):
    monkeypatch.setattr(loops.proc, 'WINDOWS', False)
    monkeypatch.setattr(loops.proc, 'run', cron.run)


def tnames(calls):
    """What byte string went to `schtasks` as the task name — one line per probe."""
    return [c[i + 1] for c in calls if c[:1] == ['schtasks']
            for i, a in enumerate(c) if a == '/tn']


# ── 1: a registry id that is not an id never becomes a task name ──

def test_a_registry_id_that_is_not_an_id_never_becomes_a_task_name(tmp_path, monkeypatch):
    from claude_sessions import migrate
    loops._save([{'id': 'x /f & calc', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    calls = []
    _win(monkeypatch, calls)
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert tnames(calls) == [], calls
    assert any('not a loop id' in m for _c, m in failed), failed


# ── 2: an id beginning like a switch is refused too (the omniroute.py:645 concern) ──

def test_an_id_beginning_like_a_switch_is_refused_too(tmp_path, monkeypatch):
    from claude_sessions import migrate
    loops._save([{'id': '-admin', 'kind': 'session', 'interval': '5m'},
                 {'id': '/fo', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    calls = []
    _win(monkeypatch, calls)
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    for v in tnames(calls):
        assert re.fullmatch(r'claudectl-loop-[A-Za-z0-9][A-Za-z0-9_-]*', v), v
    assert any('-admin' in m and 'not a loop id' in m for _c, m in failed), failed
    assert any('/fo' in m and 'not a loop id' in m for _c, m in failed), failed


# ── 3: 'abc\n' must not slip through the shape check ($ vs \Z) ──

def test_a_trailing_newline_in_the_id_is_not_a_wildcard_for_the_shape_check(tmp_path, monkeypatch):
    from claude_sessions import migrate
    loops._save([{'id': 'abc\n', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    calls = []
    _win(monkeypatch, calls)
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert tnames(calls) == [], calls
    assert any('abc\n' in m and 'not a loop id' in m for _c, m in failed), failed


# ── 4: the POSIX half reports the same refusal and touches no crontab ──

def test_the_posix_half_reports_the_same_refusal_and_touches_no_crontab(tmp_path, monkeypatch):
    from claude_sessions import migrate
    loops._save([{'id': 'x /f & calc', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    old = '*/5 * * * * x # %sx /f & calc' % migrate.OLD_TASK_PREFIX
    cron = _Cron(old + '\n')
    _posix(monkeypatch, cron)
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert cron.text == old + '\n', cron.text
    assert any('not a loop id' in m for _c, m in failed), failed


# ── 5 (GREEN keeper): a plain id still has its old task replaced ──

def test_a_plain_id_still_has_its_old_task_replaced(tmp_path, monkeypatch):
    from claude_sessions import migrate
    loops._save([{'id': 'abc123', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    calls = []
    _win(monkeypatch, calls)
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert [c[:4] for c in calls] == [
        ['schtasks', '/query', '/tn', 'claudectl-loop-abc123'],
        ['schtasks', '/create', '/tn', 'archeus-loop-abc123'],
        ['schtasks', '/delete', '/tn', 'claudectl-loop-abc123'],
    ], calls
    assert calls[2] == ['schtasks', '/delete', '/tn', 'claudectl-loop-abc123', '/f'], calls
    assert fixed == [(str(tmp_path), 'loop abc123: Scheduled every 5 min')], fixed
    assert failed == [], failed


# ── 6 (GREEN keeper): the id shapes the registry actually uses are all plain enough ──

def test_the_id_shapes_the_registry_actually_uses_are_all_plain_enough(tmp_path, monkeypatch):
    from claude_sessions import migrate
    for lid in ('1', 'live', 'abc123', 'loop-2', 'A_b'):
        loops._save([{'id': lid, 'kind': 'session', 'interval': '5m'}], str(tmp_path))
        calls = []
        _win(monkeypatch, calls)
        fixed, failed = [], []
        migrate._sweep_loops(str(tmp_path), fixed, failed)
        assert tnames(calls) == ['claudectl-loop-%s' % lid, 'archeus-loop-%s' % lid,
                                 'claudectl-loop-%s' % lid], (lid, calls)
        assert failed == [], (lid, failed)
        assert len(fixed) == 1, (lid, fixed)


# ── 7 (GREEN keeper): an empty registry returns before any process runs ──

def test_an_empty_registry_still_returns_before_any_process_runs(tmp_path, monkeypatch):
    from claude_sessions import migrate
    loops._save([], str(tmp_path))
    calls = []
    _win(monkeypatch, calls)
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert calls == [], calls
    assert fixed == [] and failed == [], (fixed, failed)

    loops._save([{'id': 'x /f & calc', 'kind': 'session', 'interval': '5m'}], str(tmp_path))
    calls = []
    _win(monkeypatch, calls)
    fixed, failed = [], []
    migrate._sweep_loops(str(tmp_path), fixed, failed)
    assert calls == [], calls
