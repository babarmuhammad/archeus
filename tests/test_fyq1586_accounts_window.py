"""fyq1586 (owner Q318, 2026-12-12; Qwen T-2769 F3b, T-2772 F3):

- an execution row that will not decode holds the accounts check (accounts_tick) only while
  it is among the newest 600 executions, the window the spawn breaker uses (Q259); a row
  outside the window holds nothing, and a row inside it is named in a WARNING;
- a row that will not decode counts for the breaker of its own harness only (T-2769 F3b):
  its top-level harness_id is read from the body; a row of another harness is not held;
- an account_id of None or '' names no account: the row holds no account (T-2772 F3).
"""

import dataclasses
import json
import logging
import time

import pytest

from archeus.core.application import executions as X
from archeus.core.domain import entities, events, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from archeus.harnesses import base
from archeus.node.local import LocalNode
from v1.integration.test_execution import Rig
from v1.integration.test_policy import task

LIMIT_PASSED = '2000-01-01T00:00:00.000Z'
ACCOUNT_A, ACCOUNT_B = ids.new_id('account'), ids.new_id('account')
HARNESS_A = 'harness_A_fyq1586'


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


def _break(monkeypatch, row_id):
    """Decoding the execution row *row_id* raises, as a stored value that will not load does."""
    orig = entities.Execution._check

    def check(self):
        if self.id == row_id:
            raise ValueError('stored stamp refused')
        orig(self)
    monkeypatch.setattr(entities.Execution, '_check', check)


def _event(tx, mission_id, actor):
    tx.append(events.new_event('mission.updated', Ref("mission", mission_id), actor,
                               payload={}, workspace=ids.GLOBAL_WORKSPACE))


def _set_body(tx, actor, mission_id, row_id, body):
    # harness_id is not a column of executions: it lives in the body only
    tx.conn.execute('UPDATE executions SET body = ? WHERE id = ?', (body, row_id))
    _event(tx, mission_id, actor)


def _warned(caplog, *parts):
    return [r for r in caplog.records if r.levelno == logging.WARNING
            and all(p in r.getMessage() for p in parts)]


def _scene(x, monkeypatch, newer):
    """Subject A's undecodable failed start is the OLDEST execution row, then *newer* good
    copies follow it, so it is the (newer + 1)-th newest. Accounts A and B are LIMITED past
    their reset, so an account the tick does not hold moves to AVAILABLE."""
    _no_popen(monkeypatch)
    mid_a = x.ready(task('tA', 'write_repo'))
    a_task = next(t.id for t in x.all(entities.Task) if t.mission_id == mid_a)
    mid = x.ready(task('t1', 'write_repo'), task('t2', 'write_repo'))
    x.drive(mid, lambda: len(x.all(entities.Execution)) == 2)
    sample = sorted(x.all(entities.Execution), key=lambda e: e.task_id)[0]
    bad = dataclasses.replace(sample, id=ids.new_id('execution'), task_id=a_task,
                              attempt=1, harness_id=HARNESS_A, account_id=ACCOUNT_A)
    accounts = [entities.Account(id=a, harness_id='fake', label=a, auth_kind='api_key',
                                 health='LIMITED', limited_until=LIMIT_PASSED)
                for a in (ACCOUNT_A, ACCOUNT_B)]

    def add(tx, actor):
        tx.insert(bad, actor=actor)
        for a in accounts:
            tx.insert(a, actor=actor)
        for i in range(newer):
            tx.insert(dataclasses.replace(sample, id=ids.new_id('execution'), attempt=100 + i),
                      actor=actor)
        _event(tx, sample.mission_id, actor)
    x.do(add)
    _break(monkeypatch, bad.id)
    return bad


def _tick(x, caplog):
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        x.do(lambda tx, actor: X.accounts_tick(tx, actor=actor, now=time.time()))
    return {a.id: a.health for a in x.all(entities.Account)}


def test_a_row_past_the_newest_600_holds_no_account(x, monkeypatch, caplog):
    # Q318: 600 newer executions push the bad row out of the window (the 601st newest)
    _scene(x, monkeypatch, newer=600)
    health = _tick(x, caplog)
    assert health[ACCOUNT_A] == 'AVAILABLE'
    assert health[ACCOUNT_B] == 'AVAILABLE'


def test_a_row_inside_the_newest_600_holds_its_account_and_is_named(x, monkeypatch, caplog):
    # Q318: 599 newer rows keep the bad row the 600th newest, so it is inside the window
    bad = _scene(x, monkeypatch, newer=599)
    health = _tick(x, caplog)
    assert health[ACCOUNT_A] == 'LIMITED'
    assert health[ACCOUNT_B] == 'AVAILABLE'
    named = _warned(caplog, 'held', bad.id, ACCOUNT_A)
    assert len(named) == 1, [r.getMessage() for r in caplog.records]


def test_breaker_of_a_harness_ignores_an_undecodable_row_of_another_harness(x, monkeypatch):
    # T-2769 F3b: the body is of harness 'fake' (top level), but its nested object names
    # harness hA, so the LIKE pre-filter finds it for hA. It is not hA's row: no hold.
    _no_popen(monkeypatch)
    mid = x.ready(task('t1', 'write_repo'), task('t2', 'write_repo'))
    x.drive(mid, lambda: len(x.all(entities.Execution)) == 2)
    gid = sorted(x.all(entities.Execution), key=lambda e: e.task_id)[0].id
    body = json.dumps({'harness_id': 'fake', 'stop_reason': 'spawn', 'started_at': '2000-01-01',
                       'nested': {'harness_id': 'hA_fyq1586'}})     # unknown key: will not decode
    x.do(lambda tx, actor: _set_body(tx, actor, mid, gid, body))
    with x.db.read() as r:
        assert X.spawn_breaker(r, 'hA_fyq1586', time.time()) is None


def test_breaker_holds_for_an_undecodable_row_of_its_own_harness(x, monkeypatch):
    # T-2769 F3b, control: the same undecodable body with top-level harness hA is held
    _no_popen(monkeypatch)
    mid = x.ready(task('t1', 'write_repo'), task('t2', 'write_repo'))
    x.drive(mid, lambda: len(x.all(entities.Execution)) == 2)
    gid = sorted(x.all(entities.Execution), key=lambda e: e.task_id)[0].id
    body = json.dumps({'harness_id': 'hA_fyq1586', 'stop_reason': 'spawn',
                       'started_at': '2000-01-01', 'nested': {}})     # unknown key: will not decode
    x.do(lambda tx, actor: _set_body(tx, actor, mid, gid, body))
    with x.db.read() as r:
        held = X.spawn_breaker(r, 'hA_fyq1586', time.time())
    assert held is not None and held['state'] == 'open'


@pytest.mark.parametrize('account', [None, ''])
def test_an_unreadable_row_without_an_account_holds_no_account(account):
    # T-2772 F3 (rule): None and '' both name no account, so such a row holds nothing;
    # the rule is pinned here, the comment in _held_accounts states it
    assert X._held_accounts([{'body': json.dumps({'account_id': account})}]) == set()
