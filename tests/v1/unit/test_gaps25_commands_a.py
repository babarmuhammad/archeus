"""T-1755: uncovered branches of `archeus/core/application/commands.py`, probed
over a real database through `db.writer.execute(command, kwargs)`.

Probes (branch: file:line):
  1. a client minted by an unknown device is refused and writes nothing (commands.py:137-140)
  2. a client minted by a revoked device is refused and writes nothing (commands.py:139-140)
  3. a client minted by an active device is issued and the minter is left alone (commands.py:137-141, 148-160)
  4. `understand` names the idea or the explicit title it came from (commands.py:395-398)
  5. `reasoned` takes success criteria only when given (commands.py:406-407)
  6. `pause` refuses a stale expected_version and writes nothing (commands.py:418-422)

Every probe here is a branch no test in tests/v1 reaches: `minted_by_device` has
no pin at all, and the others are reached only through the engine, which never
passes the arguments these probes set. No probe found a source defect, so none
is xfailed. Nothing spawns a process or touches the network; the database is
under the test's own ARCHEUS_HOME (tests/v1/conftest.py).
"""

import hashlib
import json

import pytest

from archeus.core import ports
from archeus.core.application import commands, lifecycle
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows


def who(kind='user_device'):
    return Ref(kind, ids.new_id('principal'))


def missions():
    return commands.Missions(policy=ports.AllowAllPolicy())


def _seed(db, actor, **over):
    f = dict(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
             title='M', objective='o', origin='api')
    f.update(over)
    m = entities.Mission(**f)

    def run(tx, **_):
        tx.insert(m, actor=actor)
        tx.append(new_event('mission.created', Ref('mission', m.id), actor,
                            payload={'title': m.title}, workspace=m.workspace_id,
                            project=m.project_id))
    db.writer.execute(run, {})
    return m.id


def _register(db, actor, **over):
    token = over.pop('token_hash', None) or hashlib.sha256(
        ids.new_id('device').encode()).hexdigest()
    kw = dict(name='client', platform='web', token_hash=token, scopes=('observe',))
    kw.update(over)
    return db.writer.execute(commands.register_device, dict(actor=actor, **kw))


def _row(db, cls, entity_id):
    with db.read() as c:
        r = rows.get(c, cls, entity_id)
    return None if r is None else r


def _all(db, cls):
    with db.read() as c:
        return [r.entity for r in rows.where(c, cls)]


def _events(db, type_):
    with db.read() as c:
        return [json.loads(p) for (p,) in c.execute(
            'SELECT payload FROM events WHERE type = ? ORDER BY seq', (type_,))]


def _n_events(db):
    with db.read() as c:
        return c.execute('SELECT COUNT(*) FROM events').fetchone()[0]


def _tokens(db):
    with db.read() as c:
        return [dict(r) for r in c.execute('SELECT * FROM tokens ORDER BY rowid')]


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _snapshot(db):
    return (_n_events(db), _tokens(db), len(_all(db, entities.Device)),
            len(_all(db, entities.Principal)))


# ── minted_by_device: a client redeemed by a device that must still be ACTIVE ──

def test_minted_by_an_unknown_device_is_refused_and_writes_nothing(db):
    """commands.py:137-140: a minter that names no device raises NotFound
    before any row is inserted."""
    actor = who('system')
    before = _snapshot(db)
    with pytest.raises(lifecycle.NotFound):
        _register(db, actor, minted_by_device=ids.new_id('device'))
    assert _snapshot(db) == before


def test_minted_by_a_revoked_device_is_refused_and_writes_nothing(db):
    """commands.py:139-140: a launch or pairing code whose minter was revoked
    after the route looked must not redeem; the minter stays REVOKED."""
    actor = who('system')
    minter = _register(db, actor)['device_id']
    db.writer.execute(commands.revoke_device, dict(actor=actor, device_id=minter))
    assert _row(db, entities.Device, minter).entity.state == 'REVOKED'
    before = _snapshot(db)
    tokens_before = _tokens(db)
    with pytest.raises(lifecycle.NotFound):
        _register(db, actor, minted_by_device=minter)
    assert _snapshot(db) == before and _tokens(db) == tokens_before
    assert _row(db, entities.Device, minter).entity.state == 'REVOKED'


def test_minted_by_an_active_device_issues_the_client_and_leaves_the_minter_alone(db):
    """commands.py:137-141 pass through, then 148-160: the new client is ACTIVE
    with its own token, created by the actor, and the minter keeps its state
    and version."""
    actor = who('system')
    minter = _register(db, actor)
    minter_before = _row(db, entities.Device, minter['device_id'])
    out = _register(db, actor, minted_by_device=minter['device_id'], scopes=('observe',))
    new = _row(db, entities.Device, out['device_id']).entity
    assert (new.state, out['state'], out['version']) == ('ACTIVE', 'ACTIVE', 2)
    minter_after = _row(db, entities.Device, minter['device_id'])
    assert (minter_after.entity.state, minter_after.version) == (
        minter_before.entity.state, minter_before.version) == ('ACTIVE', 2)
    tokens = _tokens(db)
    assert len(tokens) == 2
    mine = [t for t in tokens if t['principal_id'] == out['principal_id']]
    assert len(mine) == 1 and mine[0]['created_by'] == actor.id and mine[0]['revoked_at'] is None


# ── understand: the reason names where the understanding came from ──

def test_understand_says_where_the_understanding_came_from(db):
    """commands.py:395-398: an idea-made mission and a plain one each record
    their own source in the transition's reason."""
    actor = who()
    idea = ids.new_id('idea')
    reason = 'understood from idea %s, which you made into this mission' % idea
    mid = _seed(db, actor, state='UNDERSTANDING', origin='idea', origin_ref=idea)
    db.writer.execute(missions().understand, dict(actor=actor, mission_id=mid))
    assert [p['reason'] for p in _events(db, 'mission.state_changed')] == [reason]

    plain = _seed(db, actor, state='UNDERSTANDING')
    out = db.writer.execute(missions().understand, dict(actor=actor, mission_id=plain))
    assert (out['state'], [t['trigger'] for t in out['transitions']]) == (
        'CONTEXT_GATHERING', ['understood'])
    assert [p['reason'] for p in _events(db, 'mission.state_changed')][-1] == (
        'understood from its explicit title and objective')


# ── reasoned: success criteria land in the same move only when given ──

def test_reasoned_takes_success_criteria_only_when_they_are_given(db):
    """commands.py:406-407: given criteria are written in the REASONING ->
    PLANNING move; absent ones (None) leave the mission's own criteria alone."""
    actor = who()
    given = _seed(db, actor, state='REASONING')
    out = db.writer.execute(missions().reasoned,
                            dict(actor=actor, mission_id=given, reason='planned',
                                 success_criteria=[{'text': 'tests pass', 'check': 'automatic'}]))
    assert out['state'] == 'PLANNING'
    assert [c['text'] for c in _row(db, entities.Mission, given).entity.success_criteria] == [
        'tests pass']

    kept = _seed(db, actor, state='REASONING',
                 success_criteria=({'text': 'lint clean', 'check': 'automatic'},))
    out = db.writer.execute(missions().reasoned,
                            dict(actor=actor, mission_id=kept, reason='planned'))
    assert out['state'] == 'PLANNING'
    assert [c['text'] for c in _row(db, entities.Mission, kept).entity.success_criteria] == [
        'lint clean']


# ── pause: a stale version is refused and the mission is left untouched ──

def test_pause_refuses_a_stale_version_and_writes_nothing(db):
    """commands.py:418-422: `pause` passes expected_version to the move; a
    stale one raises VersionConflict, and no pause batch or event is written."""
    actor = who()
    mid = _seed(db, actor, state='EXECUTING')
    before_row = _row(db, entities.Mission, mid)
    before_events = _n_events(db)
    with pytest.raises(lifecycle.VersionConflict):
        db.writer.execute(missions().pause,
                          dict(actor=actor, mission_id=mid, expected_version=99))
    row = _row(db, entities.Mission, mid)
    assert (row.entity.state, row.version, row.entity.held_from,
            row.entity.pause_batch_id) == (
        'EXECUTING', before_row.version, None, None)
    assert _n_events(db) == before_events
    assert _all(db, entities.PauseBatch) == []
