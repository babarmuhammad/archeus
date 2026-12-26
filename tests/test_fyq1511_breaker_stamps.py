"""fyq1511 (triage T-2735 rows 1 to 5 and 12): the spawn breaker and the start wait
read a refused stamp (out of window, or not a time) without raising, count the
failure (owner Q200, option A; a refused failure is placed at now, fyq1569 Q302 A)
and log one line per row.

Each test drives a real entry point on a temp database: the spawn-failure path
through refuse(), the breaker read through resources.breaker, the streak through
X._newest and X.spawn_wait. Nothing is a helper in isolation.
"""

import dataclasses
import logging
import time

import pytest

from archeus.core.application import executions as X, resources
from archeus.core.domain import entities, events, ids, instants
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from archeus.harnesses import base
from archeus.node.local import LocalNode
from v1.integration.test_execution import Rig
from v1.integration.test_policy import task

#: a stamp past the platform window (instants: 1970 to 3000)
BAD = '9999-12-31T23:59:59.000Z'


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def x(db):
    rig = Rig(db)
    yield rig
    rig.cleanup()
    LocalNode.clear_estop()


def _no_popen(monkeypatch):
    monkeypatch.setattr(base.proc, 'spawn_detached', lambda *a, **k: (None, 'no process'))


def _tripped(x, monkeypatch):
    """Three tasks fail to start, one after another: the breaker opens."""
    _no_popen(monkeypatch)
    mid = x.ready(*(task('t%d' % i, 'write_repo') for i in range(1, 4)))
    x.drive(mid, lambda: len(x.all(entities.Execution)) == 3)
    return mid


def test_a_refused_spawn_stamp_never_raises_and_still_trips_the_breaker(x, monkeypatch, caplog):
    monkeypatch.setattr(X, '_now_iso', lambda: BAD)           # refuse() stamps ended_at out of window
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        _tripped(x, monkeypatch)
    rows_ = x.all(entities.Execution)
    assert [(r.state, r.stop_reason, r.ended_at) for r in rows_] == [('ABANDONED', 'spawn', BAD)] * 3
    (ev,) = x.events('harness.state_changed')
    assert ev['payload']['breaker'] == 'open'
    with x.db.read() as r:
        assert resources.breaker(r, 'fake', time.time())['state'] == 'open'
    assert 'placed at now' in caplog.text          # fyq1569 (Q302 A): a failure is placed at tx.now
    assert all(r.id in caplog.text for r in rows_)


def test_a_refused_start_stamp_still_counts_in_the_start_wait(x, monkeypatch):
    _no_popen(monkeypatch)
    mid = x.ready(task('t1', 'write_repo'))
    x.drive(mid, lambda: len(x.all(entities.Execution)) == 1)
    (a,) = x.all(entities.Execution)

    def add_later_start(tx, actor):
        # a later start of the same task, its started_at out of window: newest in the streak
        b = dataclasses.replace(a, id=ids.new_id('execution'), attempt=a.attempt + 1,
                                stop_reason=None, charged=None, started_at=BAD, ended_at=None)
        tx.insert(b, actor=actor)
        tx.append(events.new_event('mission.updated', Ref('mission', a.mission_id), actor,
                                   payload={}, workspace=ids.GLOBAL_WORKSPACE))
    x.do(add_later_start)
    with x.db.read() as r:
        assert X.spawn_wait(r, a.task_id, time.time()) is None


def test_an_execution_row_that_will_not_decode_holds_its_harness_and_is_logged(x, monkeypatch, caplog):
    # fyq1523: fail closed. The row may be one of the three failed starts, so the harness is held
    # open for the wait (it is not skipped: two counted rows would leave the breaker closed)
    _tripped(x, monkeypatch)
    bad = x.all(entities.Execution)[0].id
    orig = entities.Execution._check

    def check(self):
        if self.id == bad:
            raise ValueError('stored stamp refused')
        orig(self)
    monkeypatch.setattr(entities.Execution, '_check', check)
    with caplog.at_level(logging.WARNING, logger='archeus.core'), x.db.read() as r:
        held = resources.breaker(r, 'fake', time.time())
    assert held is not None and held['state'] == 'open'
    assert bad in held['error']
    assert bad in caplog.text


def test_the_streak_reads_each_stamp_once(x, monkeypatch):
    _tripped(x, monkeypatch)
    calls = []
    real = instants.instant
    monkeypatch.setattr(instants, 'instant', lambda s: (calls.append(s), real(s))[1])
    with x.db.read() as r:
        found = list(X._newest(r, 'fake', time.time()))
    assert len(found) == 3 and len(calls) == 3


def test_accounts_tick_and_spawn_wait_hold_a_row_that_will_not_decode(x, monkeypatch, caplog):
    _no_popen(monkeypatch)
    mid = x.ready(task('t1', 'write_repo'))
    x.drive(mid, lambda: len(x.all(entities.Execution)) == 1)
    (a,) = x.all(entities.Execution)

    def two_more_failed_starts(tx, actor):
        # two more failed starts of the same task: a streak of three, all decided
        for n in (2, 3):
            b = dataclasses.replace(a, id=ids.new_id('execution'), attempt=n, stop_reason='spawn',
                                    charged=None, started_at=None, ended_at=a.ended_at)
            tx.insert(b, actor=actor)
            tx.append(events.new_event('mission.updated', Ref('mission', a.mission_id), actor,
                                       payload={}, workspace=ids.GLOBAL_WORKSPACE))
    x.do(two_more_failed_starts)
    same = sorted(x.all(entities.Execution), key=lambda r: r.attempt)
    bad = same[0].id                                 # the oldest row will not decode
    orig = entities.Execution._check

    def check(self):
        if self.id == bad:
            raise ValueError('stored stamp refused')
        orig(self)
    monkeypatch.setattr(entities.Execution, '_check', check)
    now = time.time()
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        caplog.clear()                               # the failed starts above log too
        x.do(lambda tx, actor: X.accounts_tick(tx, actor=actor, now=now))
        assert caplog.text.count(bad) == 2      # the skip line, and the accounts-held line (Q318)
        caplog.clear()
        with x.db.read() as r:
            until = X.spawn_wait(r, a.task_id, now)
        assert caplog.text.count(bad) == 1
    # fyq1523, fail closed: the task waits one wait while its row will not decode (not a
    # streak of the two good starts, which the old skip allowed)
    assert until == now + X.SPAWN_WAIT_S
