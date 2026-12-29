"""T-1586: the base an execution's seed is built from (`seed_base`, executions.py
320-340) and the refusal of an execution with no process (`refuse`, 342-378, its
stop_reason branches only). A real database under the test's ARCHEUS_HOME; the
recording seams are the module's own helpers, patched in place.
"""

import pytest

from archeus.core.application import executions as X
from archeus.core.application import queries
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

SEED = '1' * 40
SEED2 = '2' * 40
IMPORTED = '3' * 40
SYSTEM = ids.new_id('principal')


def _db(*specs):
    """One RUNNING task with an execution per spec: (attempt, state, seed, import,
    handoff) where *handoff* is the index of the predecessor spec or None. Returns
    the database, the actor, the mission id and the execution ids in spec order."""
    db = Database.open()
    who = Ref('user_device', ids.new_id('principal'))
    mid, pid, tid = (ids.new_id(k) for k in ('mission', 'plan', 'task'))
    eids = [ids.new_id('execution') for _ in specs]

    def run(tx, **_):
        tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                   objective='o', state='EXECUTING'), actor=who)
        tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=who)
        tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                                kind='code_change', state='RUNNING', max_attempts=9),
                  actor=who)
        for eid, (attempt, state, seed, imported, handoff) in zip(eids, specs):
            tx.insert(entities.Execution(
                id=eid, task_id=tid, mission_id=mid, plan_id=pid, attempt=attempt,
                state=state, seed_revision=seed, import_revision=imported,
                handoff_from=None if handoff is None else eids[handoff]), actor=who)
        tx.append(new_event('mission.updated', Ref('mission', mid), who, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))

    db.writer.execute(run, {})
    return db, who, mid, eids


def _get(db, eid):
    with db.read() as r:
        return rows.get(r, entities.Execution, eid).entity


@pytest.fixture
def seams(monkeypatch):
    """What refuse hands its side effects to: each call is logged in order."""
    log = []

    def respond(tx, actor, e, why, failure_class='execution', no_import=False):
        log.append(('respond', why, failure_class))
        return {'state': e.state}

    def finish(tx, actor, e, facts, session_actor=None):
        log.append(('finish', session_actor))
        return e

    monkeypatch.setattr(X, '_respond', respond)
    monkeypatch.setattr(X, '_finish', finish)
    monkeypatch.setattr(X, '_ledger', lambda tx, actor, e, usage, total=False: log.append(
        ('ledger',)))
    monkeypatch.setattr(X, '_block', lambda tx, actor, missions, mission_id, why: log.append(
        ('block', missions, mission_id, why)))
    monkeypatch.setattr(X, '_spawn_failed', lambda tx, actor, e, reason: log.append(
        ('spawn_failed', reason)))
    monkeypatch.setattr(queries, 'system_principal', lambda conn: SYSTEM)
    return log


def _refuse(db, actor, eid, stop_reason, reason='no process', missions='MISSIONS'):
    return db.writer.execute(X.refuse, dict(actor=actor, execution_id=eid, reason=reason,
                                            stop_reason=stop_reason, missions=missions))


def test_seed_base_handoff_continues_import():
    db, _, _, (pred_bare, cont_bare, pred_imp, cont_imp) = _db(
        (1, 'ENDED_OK', SEED, None, None),
        (2, 'INTENT', None, None, 0),
        (3, 'ENDED_OK', SEED, IMPORTED, None),
        (4, 'INTENT', None, None, 2))
    try:
        with db.read() as r:
            with pytest.raises(X.SeedRefused) as refused:
                X.seed_base(r, _get(db, cont_bare))
            assert refused.value.failure_class == 'import'
            assert X.seed_base(r, _get(db, cont_imp)) == IMPORTED
    finally:
        db.close()


def test_seed_base_first_attempt_and_unseeded_earlier():
    db, _, _, (first, second, _later) = _db((1, 'ENDED_ERROR', None, None, None),
                                           (2, 'INTENT', None, None, None),
                                           (3, 'ENDED_ERROR', SEED, None, None))
    try:
        with db.read() as r:
            assert X.seed_base(r, _get(db, first)) is None
            assert X.seed_base(r, _get(db, second)) is None
    finally:
        db.close()


def test_seed_base_retry_prefers_latest_then_seed():
    db, _, _, (a1, a2, a3) = _db((1, 'ENDED_ERROR', SEED, IMPORTED, None),
                                 (2, 'ENDED_ERROR', SEED2, None, None),
                                 (3, 'INTENT', None, None, None))
    try:
        with db.read() as r:
            assert X.seed_base(r, _get(db, a3)) == SEED2
    finally:
        db.close()


def test_refuse_intent_versus_running_paths(seams):
    db, who, _, (intent, paused, intent_ws) = _db(
        (1, 'INTENT', None, None, None),
        (2, 'PAUSED', None, None, None),
        (3, 'INTENT', None, None, None))
    try:
        _refuse(db, who, intent, 'user')
        got = _get(db, intent)
        assert (got.state, got.exit_reason, got.charged) == ('ABANDONED', 'abandoned', False)
        assert ('ledger',) not in seams and not any(s[0] == 'finish' for s in seams)

        _refuse(db, who, paused, 'cancel')
        got = _get(db, paused)
        assert (got.exit_reason, got.charged) == ('killed', False)
        assert ('ledger',) in seams and ('finish', Ref('system', SYSTEM)) in seams

        _refuse(db, who, intent_ws, 'workspace')
        assert _get(db, intent_ws).charged is True
    finally:
        db.close()


def test_refuse_blocking_and_spawn_side_effects(seams):
    db, who, mid, (blocked, spawned, plain) = _db(
        (1, 'INTENT', None, None, None),
        (2, 'INTENT', None, None, None),
        (3, 'INTENT', None, None, None))
    try:
        _refuse(db, who, blocked, 'path_too_long', reason='too long')
        assert ('block', 'MISSIONS', mid, 'too long') in seams
        assert not any(s[0] == 'spawn_failed' for s in seams)

        seams.clear()
        _refuse(db, who, spawned, 'spawn', reason='no process')
        assert ('spawn_failed', 'no process') in seams
        assert not any(s[0] == 'block' for s in seams)
        assert _get(db, spawned).summary == 'no process'

        seams.clear()
        _refuse(db, who, plain, 'workspace', reason='cannot make it')
        assert not any(s[0] in ('block', 'spawn_failed') for s in seams)
        assert _get(db, plain).summary == ''
    finally:
        db.close()


def test_refuse_session_actor_choice(seams):
    db, who, _, (by_user, by_system) = _db((1, 'PAUSED', None, None, None),
                                           (2, 'PAUSED', None, None, None))
    system_actor = Ref('system', ids.new_id('principal'))
    try:
        _refuse(db, who, by_user, 'cancel')
        assert ('finish', Ref('system', SYSTEM)) in seams
        seams.clear()
        _refuse(db, system_actor, by_system, 'cancel')
        assert ('finish', system_actor) in seams
    finally:
        db.close()
