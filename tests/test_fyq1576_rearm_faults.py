"""fyq1576 (owner Q311; Qwen T-2768 F2, F3, F4): a schedule whose re-arm keeps failing
is counted and quarantined like a claim that keeps failing (fire_due, worker.py), a
malformed or out-of-range `every` is refused as a re-arm failure, and a null trigger
does not stop the other due schedules in the same pass.

Real Core on a temp ARCHEUS_HOME, frozen clock, real worker pass.
"""

from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.application import authorization, automations as A, commands
from archeus.core.automation import worker as W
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


def _schedule(core, name='rule'):
    db, system, admin = core
    aid = db.writer.execute(A.create, {'actor': admin, 'name': name, 'trigger': EVERY,
                                       'template': FOLLOW})['id']
    db.writer.execute(A.set_state, {'actor': admin, 'automation_id': aid, 'action': 'enable'})
    return aid


def _break(core, aid, *, trigger, next_run_at):
    """Store a trigger and a next_run_at the domain would never write (test only)."""
    db, system, _ = core

    def cmd(tx, *, actor):
        tx.update(entities.Automation, aid, {'trigger': trigger, 'next_run_at': next_run_at},
                  actor=actor, bump=False)
        tx.append(new_event('automation.created', Ref('automation', aid), actor,
                            payload={'name': 'stored by the test'}))
    db.writer.execute(cmd, {'actor': system})


def _row(core, aid):
    with core[0].read() as conn:
        return rows.get(conn, entities.Automation, aid).entity


def _runs(core, aid):
    with core[0].read() as conn:
        return [r.entity for r in rows.where(conn, entities.AutomationRun, automation_id=aid)]


def _worker(core):
    db, system, _ = core
    return Automations(db, actor=system, retry_s=0)


def test_rearm_that_keeps_failing_quarantines_after_max_attempts(core, clock):
    # every='999999d' is past MAX_EVERY_S: the re-arm refuses it on each pass
    aid = _schedule(core)
    _break(core, aid, trigger={'kind': 'schedule', 'every': '999999d'}, next_run_at='not a time')
    worker = _worker(core)
    for minute in range(1, W.MAX_ATTEMPTS):
        clock(minute)
        worker.pass_once()
    assert aid not in worker.schedule_faults          # fewer failures: not quarantined
    assert worker.schedules_held[aid][0] == W.MAX_ATTEMPTS - 1
    clock(W.MAX_ATTEMPTS)
    worker.pass_once()
    assert 'quarantined after %d failures' % W.MAX_ATTEMPTS in worker.schedule_faults[aid]
    assert _row(core, aid).next_run_at == 'not a time'  # refused every time: nothing written
    assert worker.quarantined_schedules() == worker.schedule_faults


def test_rearm_with_missing_every_is_refused_without_writing(core, clock):
    aid = _schedule(core)
    _break(core, aid, trigger={'kind': 'schedule'}, next_run_at='not a time')
    clock(1)
    _worker(core).pass_once()                          # must not raise out of the pass
    assert _row(core, aid).next_run_at == 'not a time'


def test_rearm_with_below_minimum_every_is_refused(core, clock):
    aid = _schedule(core)
    _break(core, aid, trigger={'kind': 'schedule', 'every': '30s'}, next_run_at='not a time')
    clock(1)
    worker = _worker(core)
    worker.pass_once()
    assert _row(core, aid).next_run_at == 'not a time'
    assert worker.schedules_held[aid][0] == 1


def test_null_trigger_does_not_stop_a_due_schedule_in_the_same_pass(core, clock):
    broken = _schedule(core, 'broken')
    due = _schedule(core, 'due')
    _break(core, broken, trigger=None, next_run_at=iso(0))
    clock(20)                                          # `due` is 15 minutes after enabling
    _worker(core).pass_once()                          # the null trigger must not raise here
    assert len(_runs(core, due)) == 1
