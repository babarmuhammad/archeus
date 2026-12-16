"""fyq839: the expiry scan must not be blocked by a row it never needed.

- The worker's due scan reads only the rows expiry can touch: an undecodable
  APPROVED plan approval must not stop a due PENDING one from expiring.
- expire_due and next_expiry treat an approval with no expiry as already due (Q363).
- OWNER pin: an undecodable PENDING row that is due still blocks the scan.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from archeus.core.application import authorization
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.policy.worker import Expiry
from archeus.infra.db import Database, rows

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


def _stamp(offset_s):
    t = datetime.now(timezone.utc) + timedelta(seconds=offset_s)
    return t.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def _seed(db):
    actor = Ref('system', ids.new_id('principal'))
    mid, pid = ids.new_id('mission'), ids.new_id('plan')

    def seed(tx, *, actor):
        tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                   objective='o', state='EXECUTING'), actor=actor)
        tx.insert(entities.Plan(id=pid, mission_id=mid, plan_version=1, summary='s',
                                state='APPROVED'), actor=actor)
        tx.append(new_event('mission.created', Ref('mission', mid), actor,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(seed, {'actor': actor})
    return actor, mid, pid


def _approval(db, actor, mid, pid, n, kind, state):
    a = entities.Approval(id=ids.new_id('approval'), kind=kind,
                          subject=Ref('plan', pid), action_hash='%064x' % n,
                          requested_by=ids.new_id('principal'), mission_id=mid,
                          plan_id=pid, state=state, expires_at=_stamp(-3600))

    def put(tx, *, actor):
        tx.insert(a, actor=actor)
        tx.append(new_event('approval.requested', Ref('approval', a.id), actor,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(put, {'actor': actor})
    return a


def _garble_body(db, actor, approval_id):
    def garble(tx, *, actor):
        tx.conn.execute('UPDATE approvals SET body = ? WHERE id = ?', ('{not json', approval_id))
        tx.append(new_event('approval.requested', Ref('approval', approval_id), actor,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(garble, {'actor': actor})


def test_an_undecodable_approved_plan_row_does_not_block_a_due_expiry(_isolated_home):
    db = Database.open()
    try:
        actor, mid, pid = _seed(db)
        due = _approval(db, actor, mid, pid, 1, 'action', 'PENDING')
        bad = _approval(db, actor, mid, pid, 2, 'plan', 'APPROVED')
        _garble_body(db, actor, bad.id)
        with db.read() as conn:
            with pytest.raises(ValueError):
                rows.get(conn, entities.Approval, bad.id)

        expiry = Expiry(db, actor=actor)
        assert expiry.pending() == 1
        assert expiry.pass_once() == {'changed': True}
        with db.read() as conn:
            assert rows.get(conn, entities.Approval, due.id).entity.state == 'EXPIRED'
    finally:
        db.close()


def test_expire_due_ends_an_approval_with_no_expiry_as_already_due(monkeypatch):
    """Q363: a NULL expiry is no deadline the clock has not reached, so the sweep ends it
    EXPIRED, the way the readers (ineligible, _usable) already refuse it."""
    late, none = '2026-12-06T11:00:00.000Z', None
    stamped = SimpleNamespace(id='ap_stamped', kind='action', state='PENDING', expires_at=late)
    nothing = SimpleNamespace(id='ap_none', kind='action', state='PENDING', expires_at=none)
    fired = []
    monkeypatch.setattr(authorization, '_expirable',
                        lambda conn: [SimpleNamespace(entity=nothing), SimpleNamespace(entity=stamped)])
    monkeypatch.setattr(authorization.lifecycle, 'fire',
                        lambda tx, cls, id_, trigger, **kw: fired.append((id_, kw['reason'])))
    assert authorization.expire_due(SimpleNamespace(conn=None, now='2026-12-06T12:00:00.000Z'),
                                    actor=None) == {'expired': ['ap_none', 'ap_stamped']}
    assert fired == [('ap_none', 'no expiry recorded'),
                     ('ap_stamped', 'expired at 2026-12-06T11:00:00.000Z')]


def test_next_expiry_treats_an_approval_with_no_expiry_as_due_now(monkeypatch):
    stamp = '2026-12-06T14:00:00.000Z'
    monkeypatch.setattr(authorization, '_expirable', lambda conn: [
        SimpleNamespace(entity=SimpleNamespace(state='PENDING', kind='action', expires_at=None)),
        SimpleNamespace(entity=SimpleNamespace(state='PENDING', kind='action', expires_at=stamp))])
    assert authorization.next_expiry(None) < stamp


@pytest.mark.xfail(strict=True, reason='OWNER: an undecodable PENDING approval that is due blocks '
                   'the whole expiry scan (rows.where / _expirable raise on it; rows.listed skips and '
                   'logs). Recommendation: read _expirable through rows.listed so a PENDING row that '
                   'will not decode is logged and skipped while the other due rows still expire.')
def test_an_undecodable_pending_row_does_not_block_the_other_due_expiries(_isolated_home):
    db = Database.open()
    try:
        actor, mid, pid = _seed(db)
        due = _approval(db, actor, mid, pid, 1, 'action', 'PENDING')
        bad = _approval(db, actor, mid, pid, 2, 'action', 'PENDING')
        _garble_body(db, actor, bad.id)
        assert Expiry(db, actor=actor).pass_once() == {'changed': True}
        with db.read() as conn:
            assert rows.get(conn, entities.Approval, due.id).entity.state == 'EXPIRED'
    finally:
        db.close()
