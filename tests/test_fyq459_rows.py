"""fyq459: the expiry sweep and the provider probe timeout.

- expire_due must skip settled approvals in the table read, as the worker's
  discovery does, so one undecodable settled row cannot abort a due expiry.
- provider_probe must refuse an explicit timeout of 0 before a job starts; an
  absent timeout keeps the default of 15.
"""

from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.application import authorization
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.policy.worker import Expiry
from archeus.infra.db import Database, rows
from claude_sessions import gui_api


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


def _approval(db, actor, mid, pid, n, state):
    a = entities.Approval(id=ids.new_id('approval'), kind='action',
                          subject=Ref('plan', pid), action_hash='%064x' % n,
                          requested_by=ids.new_id('principal'), mission_id=mid,
                          plan_id=pid, state=state, expires_at=_stamp(-3600))

    def put(tx, *, actor):
        tx.insert(a, actor=actor)
        tx.append(new_event('approval.requested', Ref('approval', a.id), actor,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(put, {'actor': actor})
    return a


def test_sweep_skips_an_undecodable_settled_approval(monkeypatch):
    db = Database.open()
    try:
        actor, mid, pid = _seed(db)
        settled = _approval(db, actor, mid, pid, 1, 'EXPIRED')
        due = _approval(db, actor, mid, pid, 2, 'PENDING')
        real = rows.decode

        def corrupt_settled(cls, record):
            if cls is entities.Approval and record['id'] == settled.id:
                raise ValueError('corrupt settled row')
            return real(cls, record)
        monkeypatch.setattr(rows, 'decode', corrupt_settled)

        assert Expiry(db, actor=actor).pass_once() == {'changed': True}
        monkeypatch.setattr(rows, 'decode', real)
        with db.read() as conn:
            assert rows.get(conn, entities.Approval, due.id).entity.state == 'EXPIRED'
    finally:
        db.close()


def test_provider_probe_refuses_an_explicit_zero_timeout_before_any_job(monkeypatch):
    started = []
    monkeypatch.setattr(gui_api, 'start_job', lambda *a, **k: started.append(a) or 'jid')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_job_start({}, {'kind': 'provider_probe', 'timeout': 0})
    assert started == []


def test_provider_probe_absent_timeout_still_starts(monkeypatch):
    started = []
    monkeypatch.setattr(gui_api, 'start_job', lambda *a, **k: started.append(a) or 'jid')
    gui_api.api_job_start({}, {'kind': 'provider_probe'})
    assert len(started) == 1
