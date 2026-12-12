"""fyq1523 (triage codex delta48b/49, row 49-1; owner answer 95): an execution row that
will not decode holds only its own subject, it does not vanish from the policy read.

Subject A has one undecodable execution row (task A, harness A, account A). Subject B has
two good failed starts (one task each, harness 'fake', so the breaker of 'fake' stays
closed). Each read runs through its real entry point on a temp database:
  - the spawn breaker of harness A is held open (resources.breaker, through X._newest);
  - spawn_wait of task A holds the task (it waits), task B still gets its usual wait;
  - accounts_tick does not move account A, and still moves account B;
  - every read logs one WARNING that names the bad row.
"""

import dataclasses
import logging
import time

import pytest

from archeus.core.application import executions as X, resources
from archeus.core.domain import entities, events, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from archeus.harnesses import base
from archeus.node.local import LocalNode
from v1.integration.test_execution import Rig
from v1.integration.test_policy import task

LIMIT_PASSED = '2000-01-01T00:00:00.000Z'
ACCOUNT_A, ACCOUNT_B = ids.new_id('account'), ids.new_id('account')
HARNESS_A = 'harness_A_fyq1523'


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


def _scene(x, monkeypatch):
    """Two good failed starts (subject B) and one undecodable failed start (subject A)."""
    _no_popen(monkeypatch)
    mid_a = x.ready(task('tA', 'write_repo'))        # subject A's task: its mission is never stepped
    a_task = next(t.id for t in x.all(entities.Task) if t.mission_id == mid_a)
    mid = x.ready(task('t1', 'write_repo'), task('t2', 'write_repo'))
    x.drive(mid, lambda: len(x.all(entities.Execution)) == 2)
    good = sorted(x.all(entities.Execution), key=lambda e: e.task_id)
    sample = good[0]
    bad = dataclasses.replace(sample, id=ids.new_id('execution'), task_id=a_task,
                              attempt=1, harness_id=HARNESS_A, account_id=ACCOUNT_A)
    accounts = [entities.Account(id=a, harness_id='fake', label=a, auth_kind='api_key',
                                 health='LIMITED', limited_until=LIMIT_PASSED)
                for a in (ACCOUNT_A, ACCOUNT_B)]

    def add(tx, actor):
        tx.insert(bad, actor=actor)
        for a in accounts:
            tx.insert(a, actor=actor)
        tx.append(events.new_event('mission.updated', Ref('mission', sample.mission_id), actor,
                                   payload={}, workspace=ids.GLOBAL_WORKSPACE))
    x.do(add)
    good_rows = {e.task_id: e for e in good}
    _break(monkeypatch, bad.id)                      # from here on the bad row will not decode
    return {'bad': bad, 'good': good_rows, 'mid': mid}


def _warned(caplog, row_id):
    return [r for r in caplog.records if r.levelno == logging.WARNING and row_id in r.getMessage()]


def test_the_breaker_of_a_harness_with_an_undecodable_row_is_held_open(x, monkeypatch, caplog):
    s = _scene(x, monkeypatch)
    now = time.time()
    with caplog.at_level(logging.WARNING, logger='archeus.core'), x.db.read() as r:
        held = resources.breaker(r, HARNESS_A, now)
        assert held is not None and held['state'] == 'open'      # fail closed for harness A
        assert resources.breaker(r, 'fake', now) is None         # two failures: harness B proceeds
    assert len(_warned(caplog, s['bad'].id)) == 1


def test_spawn_wait_holds_the_task_with_an_undecodable_row_and_not_the_others(x, monkeypatch, caplog):
    s = _scene(x, monkeypatch)
    bad, good = s['bad'], s['good']
    now = time.time()
    with caplog.at_level(logging.WARNING, logger='archeus.core'), x.db.read() as r:
        assert X.spawn_wait(r, bad.task_id, now) == now + X.SPAWN_WAIT_S   # task A waits
        b_task = next(t for t in good)
        assert X.spawn_wait(r, b_task, now) == (
            X._epoch(good[b_task].ended_at) + X.spawn_wait_s(1))            # task B: usual wait
    assert len(_warned(caplog, bad.id)) == 1


def test_accounts_tick_does_not_move_the_account_of_an_undecodable_row(x, monkeypatch, caplog):
    s = _scene(x, monkeypatch)
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        x.do(lambda tx, actor: X.accounts_tick(tx, actor=actor, now=time.time()))
    health = {a.id: a.health for a in x.all(entities.Account)}
    assert health[ACCOUNT_A] == 'LIMITED'                # held this pass
    assert health[ACCOUNT_B] == 'AVAILABLE'              # the rest of the tick goes on
    # the skip line of the read, and (fyq1586, Q318) the accounts-held line naming the row
    assert len(_warned(caplog, s['bad'].id)) == 2
    held = [r for r in caplog.records if 'accounts held' in r.getMessage()
            and s['bad'].id in r.getMessage()]
    assert len(held) == 1


@pytest.mark.parametrize('account', [['account_x'], {'a': 1}, 7])
def test_an_unreadable_row_with_a_malformed_account_id_holds_every_account(account):
    # fyq1534 (Codex delta50): a non-string account_id raised TypeError in held.add and
    # stopped accounts_tick for every account; its account is unknown, so all are held
    import json
    assert X._held_accounts([{'body': json.dumps({'account_id': account})}]) is None
