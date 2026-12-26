"""R52 probes for the five core top-level modules not probed in the earlier round:
`archeus/core/engine.py` (the synchronous driver's step cap, timeout and settle
report; the conflict rule; the stop reasons), `archeus/core/runtime.py` (the disarm
switch), `archeus/core/metrics.py` (rates, missing days, the daily read, the worker's
pass), `archeus/core/calls.py` (attempt figure sums and the answer checks) and
`archeus/core/doctor.py` (the printable filter and the no-database finding).

No real engine loop runs here. Every fake that could loop counts its calls and raises
`Runaway`, a BaseException, past a bound, so a defect that spins fails fast and cannot
grow memory. Time-based waits use millisecond timeouts. In-memory SQLite only.
"""

import contextlib
import json
import math
import sqlite3
from types import SimpleNamespace

import pytest

from archeus.core import calls, doctor, engine, metrics, runtime


class Runaway(BaseException):
    """A fake was called past its bound: the code under test is looping."""


def _bounded(limit, answer):
    calls_made = [0]

    def fake(*_a, **_k):
        calls_made[0] += 1
        if calls_made[0] > limit:
            raise Runaway('called %d times' % calls_made[0])
        return answer(calls_made[0]) if callable(answer) else answer
    fake.count = calls_made
    return fake


def _engine(step, tick, busy, poll=0.001):
    eng = object.__new__(engine.Engine)
    eng.step = step
    eng._busy = busy
    eng._handing_off = lambda _m: frozenset()
    eng.manager = SimpleNamespace(tick=tick)
    eng.poll = poll
    return eng


# ── engine: the synchronous driver ──────────────────────────────────────────

def test_run_returns_the_settled_report_of_the_first_step_that_changes_nothing():
    report = {'changed': False, 'did': None, 'state': 'BLOCKED', 'stop': 'blocked'}
    eng = _engine(_bounded(10, report), _bounded(10, False), _bounded(10, False))
    assert eng.run('msn_x') == report


def test_run_gives_up_after_exactly_max_steps_changes_and_says_so():
    step = _bounded(50, {'changed': True, 'did': 'advance', 'state': 'EXECUTING'})
    eng = _engine(step, _bounded(50, False), _bounded(50, False))
    with pytest.raises(RuntimeError, match='did not settle in 5 steps'):
        eng.run('msn_x', max_steps=5)
    assert step.count[0] == 5


def test_run_stops_at_its_timeout_while_a_process_of_the_mission_keeps_running():
    eng = _engine(_bounded(10_000, {'changed': False, 'did': None, 'state': 'EXECUTING'}),
                  _bounded(100_000, False), _bounded(100_000, True))
    with pytest.raises(RuntimeError, match='ran past'):
        eng.run('msn_x', timeout=0.05)


def test_run_is_bounded_by_its_timeout_when_the_manager_keeps_reporting_work():
    eng = _engine(_bounded(5_000_000, {'changed': False, 'did': None, 'state': 'EXECUTING'}),
                  _bounded(5_000_000, 1), _bounded(10, False))
    with pytest.raises(RuntimeError):
        eng.run('msn_x', timeout=0.05)


def test_the_stop_reason_names_every_settled_state_and_waits_otherwise():
    assert engine.STOPS['BLOCKED'] == 'blocked'
    assert engine.STOPS['REVIEWING'] == 'review_rejected'
    assert engine.STOPS['EXECUTING'] == 'task_blocked'
    assert engine.STOPS['VERIFYING'] == 'unverifiable'
    assert all(s in engine.STOPS for s in engine.SETTLED)
    assert engine.STOPS.get('REPLANNING', 'waiting') == 'waiting'


def test_two_tasks_may_not_run_at_once_when_either_is_in_place_or_untouched(monkeypatch):
    monkeypatch.setattr(engine, 'overlap', lambda a, b: False)
    free = SimpleNamespace(workspace_mode='worktree', touches=('src/a/*',))
    other = SimpleNamespace(workspace_mode='worktree', touches=('src/b/*',))
    assert engine._conflict(free, other) is False
    assert engine._conflict(SimpleNamespace(workspace_mode='in_place', touches=('a',)), other)
    assert engine._conflict(SimpleNamespace(workspace_mode='worktree', touches=()), other)


def test_two_tasks_that_touch_overlapping_paths_conflict(monkeypatch):
    monkeypatch.setattr(engine, 'overlap', lambda a, b: a == b)
    t = SimpleNamespace(workspace_mode='worktree', touches=('src/a.py',))
    assert engine._conflict(t, SimpleNamespace(workspace_mode='worktree', touches=('src/a.py',)))


# ── runtime: the disarm switch ──────────────────────────────────────────────

def test_the_node_is_disarmed_exactly_while_the_stop_sentinel_exists(tmp_path, monkeypatch):
    sentinel = tmp_path / 'STOP'
    monkeypatch.setattr(runtime.paths, 'stop_sentinel', lambda: str(sentinel))
    assert runtime.paths_disarmed() is False
    sentinel.write_text('', encoding='utf-8')
    assert runtime.paths_disarmed() is True


# ── metrics ─────────────────────────────────────────────────────────────────

def _metrics_db():
    conn = sqlite3.connect(':memory:')
    conn.execute('CREATE TABLE events (seq INTEGER PRIMARY KEY, at TEXT)')
    conn.execute('CREATE TABLE metrics_daily (day TEXT PRIMARY KEY, metrics TEXT, '
                 'computed_at TEXT)')
    return conn


def test_a_rate_is_none_for_an_empty_base_and_rounded_to_four_places():
    assert metrics._rate(0, 0) is None
    assert metrics._rate(1, 3) == 0.3333
    assert metrics._rate(0, 5) == 0.0


def test_the_missing_days_are_the_finished_days_with_no_row_oldest_first():
    conn = _metrics_db()
    assert metrics.missing_days(conn, metrics.dt.date(2026, 5, 4)) == []
    conn.execute("INSERT INTO events (at) VALUES ('2026-05-01T10:00:00.000Z')")
    conn.execute("INSERT INTO metrics_daily VALUES ('2026-05-02', '{}', 'x')")
    got = metrics.missing_days(conn, metrics.dt.date(2026, 5, 4))
    assert got == ['2026-05-01', '2026-05-03']


def test_the_daily_read_is_newest_first_and_keeps_an_unknown_figure_as_none():
    conn = _metrics_db()
    for day in ('2026-05-01', '2026-05-02', '2026-05-03'):
        conn.execute('INSERT INTO metrics_daily VALUES (?, ?, ?)',
                     (day, json.dumps({'missions': None}), 'at'))
    got = metrics.daily(conn, 2)['days']
    assert [d['day'] for d in got] == ['2026-05-03', '2026-05-02']
    assert got[0]['metrics'] == {'missions': None}


class _Tx:
    def __init__(self, conn):
        self.conn, self.now = conn, '2026-05-04T00:00:00.000Z'

    def execute(self, sql, params=()):
        return self.conn.execute(sql, params)


class _Writer:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, command, kwargs):
        return command(_Tx(self.conn), **kwargs)


class _Db:
    def __init__(self, conn):
        self.conn, self.writer = conn, _Writer(conn)

    def read(self):
        return contextlib.nullcontext(self.conn)


def test_the_worker_fills_one_finished_day_per_pass_and_then_goes_quiet(monkeypatch):
    conn = _metrics_db()
    conn.execute("INSERT INTO events (at) VALUES ('2026-05-01T10:00:00.000Z')")
    conn.execute("INSERT INTO events (at) VALUES ('2026-05-02T10:00:00.000Z')")
    monkeypatch.setattr(metrics, 'compute', lambda c, day: {'day': day})
    worker = metrics.Metrics(_Db(conn), today=lambda: metrics.dt.date(2026, 5, 4))
    assert worker.pending() == 3
    assert [worker.pass_once() for _ in range(3)] == [{'changed': True}] * 3
    assert worker.pass_once() == {'changed': False}
    assert worker.pending() == 0
    assert [r[0] for r in conn.execute('SELECT day FROM metrics_daily ORDER BY day')] == [
        '2026-05-01', '2026-05-02', '2026-05-03']


# ── calls: figures and answer checks ────────────────────────────────────────

def test_the_first_attempts_figures_keep_only_finite_non_bool_numbers():
    got = calls._add({}, {'a': 1, 'b': 'x', 'c': True, 'd': -1, 'e': math.inf,
                          'f': float('nan'), 'g': 2.5}, first=True)
    assert got == {'a': 1, 'g': 2.5}


def test_a_figure_one_attempt_did_not_report_is_dropped_from_the_total():
    assert calls._add({'a': 1, 'b': 2}, {'a': 3}, first=False) == {'a': 4}


def test_an_attempt_with_no_figures_erases_nothing():
    assert calls._add({'a': 1}, {}, first=False) == {'a': 1}


def test_an_answer_with_no_json_is_a_problem_and_a_checked_one_reports_its_problems():
    assert calls._problems(None, None, lambda p: []) == ['the answer carried no JSON']
    assert calls._problems({'x': 1}, None, lambda p: ['bad x'] if p['x'] == 1 else []) == [
        'bad x']
    assert calls._problems({'x': 2}, None, lambda p: []) == []


def test_a_terms_state_nobody_recorded_is_unknown():
    assert calls._terms_state({}, 'claude_code') == 'unknown'


# ── doctor ──────────────────────────────────────────────────────────────────

def test_a_printed_finding_replaces_every_unprintable_character():
    assert doctor._plain('a\x07béc') == 'a?béc'


def test_with_no_database_the_doctor_reports_the_database_finding_and_exits_with_its_bit(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    code = doctor.doctor()
    out = capsys.readouterr().out
    assert code & doctor.DOCTOR_DB
    assert 'FINDING no database at' in out and 'Core has never run here' in out
