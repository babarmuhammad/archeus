"""fyq1512b (owner Q201, option A): an ENABLED schedule whose stored next_run_at
is refused (not a time) is re-armed from now by the worker tick, with one
`automation.schedule_rearmed` event. Quarantined and disabled schedules are not.

Real Core on a temp ARCHEUS_HOME, frozen clock, real worker pass.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.application import authorization, automations as A, commands
from archeus.core.automation.worker import Automations
from archeus.core.domain import entities, events
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

T0 = datetime(2026, 10, 21, 9, 0, tzinfo=timezone.utc)
EVERY = {'kind': 'schedule', 'every': '15m'}
FOLLOW = {'title': 'follow up {subject.id}', 'objective': 'look at {event.type} #{event.seq}'}


def iso(minutes):
    return (T0 + timedelta(minutes=minutes)).isoformat(timespec='milliseconds').replace(
        '+00:00', 'Z')


@pytest.fixture
def clock(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    now = [iso(0)]
    monkeypatch.setattr(events, 'now_iso', lambda: now[0])
    monkeypatch.setattr(authorization, 'estop_armed', lambda: False)

    def at(minutes):
        now[0] = iso(minutes)
    return at


@pytest.fixture
def core(clock):
    db = Database.open()
    system = Ref('system', db.writer.execute(commands.register_principal, {
        'kind': 'system', 'scopes': ('system',)})['id'])
    admin = Ref('user_device', db.writer.execute(commands.register_principal, {
        'kind': 'user_device', 'scopes': ('observe', 'control', 'approve', 'admin')})['id'])
    yield db, system, admin
    db.close()


def _schedule(core):
    db, system, admin = core
    aid = db.writer.execute(A.create, {'actor': admin, 'name': 'rule', 'trigger': EVERY,
                                       'template': FOLLOW})['id']
    db.writer.execute(A.set_state, {'actor': admin, 'automation_id': aid, 'action': 'enable'})
    return aid


def _store(core, aid, value):
    db, system, admin = core

    def cmd(tx, *, actor):
        tx.update(entities.Automation, aid, {'next_run_at': value}, actor=actor, bump=False)
        # the writer refuses a mutation with no event: a setup event, of a type no rule matches
        tx.append(new_event('automation.created', Ref('automation', aid), actor,
                            payload={'name': 'stored stamp for the test'}))
    db.writer.execute(cmd, {'actor': system})


def _row(core, aid):
    with core[0].read() as conn:
        return rows.get(conn, entities.Automation, aid).entity


def _runs(core, aid):
    with core[0].read() as conn:
        return [r.entity for r in rows.where(conn, entities.AutomationRun, automation_id=aid)]


def _rearmed(core, aid):
    with core[0].read() as conn:
        return [json.loads(r[0]) for r in conn.execute(
            "SELECT payload FROM events WHERE type = 'automation.schedule_rearmed' "
            "AND subject_id = ?", (aid,))]


def _worker(core):
    db, system, _ = core
    return Automations(db, actor=system, retry_s=0)


def test_refused_stamp_on_enabled_schedule_is_rearmed_by_the_tick(core, clock):
    aid = _schedule(core)
    _store(core, aid, 'not a time')
    clock(5)
    _worker(core).pass_once()
    assert _row(core, aid).next_run_at == iso(20)
    assert len(_rearmed(core, aid)) == 1
    assert _rearmed(core, aid)[0]['next_run_at'] == iso(20)
    assert _runs(core, aid) == []
    clock(20)
    _worker(core).pass_once()
    assert len(_runs(core, aid)) == 1


def test_second_pass_does_not_rearm_again(core, clock):
    aid = _schedule(core)
    _store(core, aid, 'not a time')
    clock(5)
    _worker(core).pass_once()
    clock(6)
    _worker(core).pass_once()
    assert len(_rearmed(core, aid)) == 1
    assert _row(core, aid).next_run_at == iso(20)


def test_quarantined_schedule_is_not_rearmed(core, clock):
    aid = _schedule(core)
    _store(core, aid, 'not a time')
    clock(5)
    worker = _worker(core)
    worker.schedule_faults[aid] = 'quarantined after 3 failures: test'
    worker.pass_once()
    assert _row(core, aid).next_run_at == 'not a time'
    assert _rearmed(core, aid) == []


def test_disabled_schedule_is_not_rearmed(core, clock):
    db, system, admin = core
    aid = _schedule(core)
    _store(core, aid, 'not a time')
    db.writer.execute(A.set_state, {'actor': admin, 'automation_id': aid, 'action': 'disable'})
    clock(5)
    _worker(core).pass_once()
    assert _row(core, aid).next_run_at == 'not a time'
    assert _rearmed(core, aid) == []
