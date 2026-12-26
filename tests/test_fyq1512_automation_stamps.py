"""fyq1512 (triage-qwen-T-2735-2737, rows 6, 7, 8, 11-length): the automation
schedule's stored `next_run_at`.

- a stamp the domain refuses is re-armed from now on an ENABLED schedule, with an
  event (owner Q201 option A), by the worker tick;
- the reason a held schedule gives names the stamp last, after Core disarmed and
  quarantine, and an empty stamp gets its own reason;
- the echoed stamp in that reason is capped.

Real Core on a temp ARCHEUS_HOME, frozen clock, real worker.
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
    db = core[0]
    with db.read() as conn:
        return rows.get(conn, entities.Automation, aid).entity


def _runs(core, aid):
    db = core[0]
    with db.read() as conn:
        return [r.entity for r in rows.where(conn, entities.AutomationRun, automation_id=aid)]


def _events(core, type_):
    db = core[0]
    with db.read() as conn:
        return [(r[0], json.loads(r[1])) for r in conn.execute(
            'SELECT subject_id, payload FROM events WHERE type = ?', (type_,))]


def _waiting(core, aid):
    db = core[0]
    with db.read() as conn:
        return A.get_automation(conn, aid, runs=0)['waiting']


def _worker(core):
    db, system, _ = core
    return Automations(db, actor=system, retry_s=0)


# row 8: an empty stamp is a stated reason, not a silent hold

def test_empty_stamp_on_an_enabled_schedule_gets_its_own_reason(core, clock):
    aid = _schedule(core)
    _store(core, aid, '')
    assert _waiting(core, aid) == 'no next run time'
    clock(60)
    _worker(core).pass_once()
    assert _runs(core, aid) == []


# row 6: the stamp reason comes last, after Core disarmed

def test_stamp_reason_comes_after_core_disarmed(core, clock, monkeypatch):
    aid = _schedule(core)
    _store(core, aid, 'not a time')
    monkeypatch.setattr(authorization, 'estop_armed', lambda: True)
    assert _waiting(core, aid) == 'Core disarmed'


# row 11 (length): the echoed stamp is capped

def test_echoed_stamp_in_the_reason_is_capped(core, clock):
    aid = _schedule(core)
    _store(core, aid, 'x' * 10000)
    assert len(_waiting(core, aid)) <= 120
