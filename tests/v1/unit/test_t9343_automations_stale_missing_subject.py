"""T-3260: `automations.stale` fails open when the subject of a `*.state_changed`
event has no row any more (archeus/core/application/automations.py:101-123, the
freshness check called from the claim at :307).

`_current` (automations.py:101-112) answers None for three different situations
— the subject's kind is not a known entity, the row behind its id is gone, and
the machine field for the trigger's prefix cannot be read — and `stale`
(:115-123) calls all three "fresh". The second is the dangerous one: between
the event and the claim (the worker's own transaction, `automations.py:307`;
`react` can also be driven by a stored/replayed seq long after the fact) the
subject can be gone — retention pruning, a deletion by Control, a cascade — and
an automation then creates a follow-up mission for an object that no longer
exists, exactly what the E22 rule exists to stop: the E22 test,
tests/v1/integration/test_automation.py `test_E22_a_stale_state_event_does_not_ask_for_work`,
asserts that a state event which no longer describes its subject is
('SKIPPED', 'condition_false') and never asks for work. The module already
treats "the row behind an id is gone" as a recorded refusal everywhere else
(`:183-192` a seq the log does not hold claims nothing; `:302-304` a gone or
archived project is a condition_false). The guard belongs in `stale`, the one
freshness authority; `_current` keeps its "cannot be read" contract so the
unreadable-field case never becomes a false stale.

The rig is copied from tests/v1/unit/test_gaps_core_application_automations.py
(the frozen clock, the Rig surface, the prose names): no worker thread, no
engine, no process — one command per transaction, submitted straight to the
writer. Raw writes go through the writer (`tx.execute` inside `rig.do`), the
behind-the-back idiom of tests/v1/integration/
test_gaps3_core_application_authorization_a.py `_drop_row`.
"""

from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.application import automations as A, commands, lifecycle
from archeus.core.domain import entities, events, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

FOLLOW = {'title': 'follow up {subject.id}', 'objective': 'look at {event.type} #{event.seq}'}
SEED = {'type': 'mission.created', 'where': {'title': 'seed'}}
STALE_TO = {'type': 'mission.state_changed', 'where': {'to': 'UNDERSTANDING'}}
NO_MACHINE = {'type': 'node.state_changed', 'where': {'to': 'ONLINE'}}

T0 = datetime(2026, 10, 21, 9, 0, tzinfo=timezone.utc)


def iso(minutes):
    return (T0 + timedelta(minutes=minutes)).isoformat(timespec='milliseconds').replace(
        '+00:00', 'Z')


@pytest.fixture
def frozen(monkeypatch):
    now = [iso(0)]

    def at(minutes):
        now[0] = iso(minutes)
    monkeypatch.setattr(events, 'now_iso', lambda: now[0])
    return at


@pytest.fixture
def rig(frozen):
    r = Rig()
    yield r
    r.close()


# ── commands run straight on the writer, as the worker runs them ─────────────

def _fire(tx, *, actor, mission_id, trigger):
    """The mission takes its machine edge for real: the state change and its
    `mission.state_changed` event, committed in this transaction."""
    row, e = lifecycle.fire(tx, entities.Mission, mission_id, trigger, actor=actor,
                            reason='moved one step by the test')
    return e.seq


def _drop(tx, *, actor, mid):
    """Behind the back: the subject row is gone (retention pruning, a deletion
    by Control, a cascade) — the raw write of the `_drop_row` idiom."""
    tx.execute('DELETE FROM missions WHERE id = ?', (mid,))


def _raw(tx, *, actor, type_, subject, payload, project=None):
    """An event appended as a producer would, with whatever envelope."""
    return tx.append(new_event(type_, subject, actor, payload=payload, project=project)).seq


class Rig:
    """test_automation.Rig shrunk to what these commands need: a real archeus.db
    on the test's ARCHEUS_HOME, three devices, and commands submitted directly.
    No engine, no consumer thread, no process."""

    def __init__(self):
        self.db = Database.open()
        self.system = self._principal('system', ('system',))
        self.user = self._principal('user_device', ('observe', 'control', 'approve'))
        self.admin = self._principal('user_device', ('observe', 'control', 'approve', 'admin'))

    def _principal(self, kind, scopes):
        return Ref(kind, self.db.writer.execute(commands.register_principal, {
            'kind': kind, 'scopes': scopes})['id'])

    def do(self, command, **kw):
        return self.db.writer.execute(command, dict(kw, actor=kw.pop('actor', self.user)))

    def automation(self, trigger=None, template=FOLLOW, enable=True, **kw):
        aid = self.do(A.create, actor=self.admin, name='rule', trigger=trigger or SEED,
                      template=template, **kw)['id']
        if enable:
            self.do(A.set_state, actor=self.admin, automation_id=aid, action='enable')
        return aid

    def seed(self, title='seed', project_id=None):
        return self.do(commands.create_mission, title=title, objective='o',
                       project_id=project_id)

    def react(self, seq):
        return self.do(A.react, actor=self.system, seq=seq)

    def row(self, cls, eid):
        with self.db.read() as r:
            return rows.get(r, cls, eid)

    def run(self, run_id):
        return self.row(entities.AutomationRun, run_id).entity

    def all(self, cls, **eq):
        with self.db.read() as r:
            return [x.entity for x in rows.where(r, cls, **eq)]

    def made(self):
        return [m for m in self.all(entities.Mission) if m.origin == 'automation']

    def close(self):
        self.db.close()


# ── the gone subject (T-3260) ─────────────────────────────────────────────────

def _gone_subject(rig):
    """An automation triggered by mission.state_changed to UNDERSTANDING, a
    mission that really moved there, then the row deleted behind the back.
    Returns (automation id, mission id, seq of the event now unverifiable)."""
    aid = rig.automation(trigger=STALE_TO)
    mid = rig.seed()['id']
    seq = rig.do(_fire, actor=rig.user, mission_id=mid, trigger='start')
    rig.do(_drop, actor=rig.user, mid=mid)
    return aid, mid, seq


def test_a_state_event_whose_subject_is_gone_asks_for_no_mission(rig):
    # automations.py:115-123 (stale) + :307 (_claim): the event matched, but the
    # mission row is gone; freshness cannot be confirmed, so the E22 rule decides
    # it: a recorded condition_false, never the mission this path asks for today.
    aid, mid, seq = _gone_subject(rig)
    (run_id,) = rig.react(seq)['runs']
    run = rig.run(run_id)
    assert (run.state, run.reason_code) == ('SKIPPED', 'condition_false')
    assert run.reason.startswith('stale: ')
    assert 'mission' in run.reason and mid in run.reason and str(seq) in run.reason
    assert run.mission_id is None
    assert rig.made() == []


def test_the_freshness_check_says_which_subject_it_could_not_read(rig):
    # The operator reads the reason: the gone-subject skip must be tellable apart
    # from the changed-state skip (E22's wording, automations.py:122-123) and from
    # 'its project is gone or archived' (automations.py:302-304). Exact text, so a
    # reason that merely starts with 'stale:' and names nothing fails here.
    aid, mid, seq = _gone_subject(rig)
    (run_id,) = rig.react(seq)['runs']
    run = rig.run(run_id)
    assert run.reason == ('stale: mission %s has no row any more, so event %d '
                          'cannot be confirmed fresh' % (mid, seq))
    assert run.reason != 'its project is gone or archived'
    assert 'now, not' not in run.reason                       # not the changed-state skip
    assert rig.made() == []


def test_a_state_event_for_a_live_subject_in_another_state_is_still_stale(rig):
    # E22's shape with this rig (automations.py:122, the now != said branch): the
    # row exists and says something else than the event did — the old verdict,
    # word for word, must survive the new lookup.
    aid = rig.automation(trigger=STALE_TO)
    mid = rig.seed()['id']
    seq = rig.do(_fire, actor=rig.user, mission_id=mid, trigger='start')
    rig.do(_fire, actor=rig.user, mission_id=mid, trigger='understood')   # -> CONTEXT_GATHERING
    (run_id,) = rig.react(seq)['runs']
    run = rig.run(run_id)
    assert (run.state, run.reason_code) == ('SKIPPED', 'condition_false')
    assert run.reason == ('stale: mission %s is CONTEXT_GATHERING now, not UNDERSTANDING '
                          'as event %d said' % (mid, seq))
    assert run.mission_id is None
    assert rig.made() == []


def test_a_live_subject_in_the_promised_state_is_fresh(rig):
    # The anti-over-correction probe (automations.py:119-121, now == said): a
    # guard written as "look the row up again and compare against the payload's
    # from" kills this run — the row says UNDERSTANDING, exactly as event seq
    # said, so the claim proceeds and the mission is asked for.
    aid = rig.automation(trigger=STALE_TO)
    mid = rig.seed()['id']
    seq = rig.do(_fire, actor=rig.user, mission_id=mid, trigger='start')   # -> UNDERSTANDING
    (run_id,) = rig.react(seq)['runs']
    run = rig.run(run_id)
    assert run.state == 'MISSION_CREATED'
    assert not run.reason.startswith('stale:')
    assert run.mission_id is not None
    (made,) = rig.made()
    assert made.id == run.mission_id


def test_a_state_event_of_a_kind_with_no_state_machine_is_still_not_stale(rig):
    # automations.py:104-105 and :108-110 (_current's other two None arms): a
    # `*.state_changed` whose subject kind is not a known entity — 'execution_node'
    # is no row class at all — must keep answering "not stale": the guard is "the
    # row of a KNOWN kind is gone", never "anything I cannot read is stale", which
    # would turn these legitimate automations into silent skips.
    aid = rig.automation(trigger=NO_MACHINE)
    seq = rig.do(_raw, actor=rig.user, type_='node.state_changed',
                 subject=Ref('execution_node', ids.new_id('execution_node')),
                 payload={'from': 'OFFLINE', 'to': 'ONLINE'})
    (run_id,) = rig.react(seq)['runs']
    run = rig.run(run_id)
    assert run.state == 'MISSION_CREATED'
    assert not run.reason.startswith('stale:')
    assert len(rig.made()) == 1


def test_the_run_is_claimed_once_even_when_the_subject_is_gone_twice(rig):
    # Idempotence control (the sibling pin at automations.py:183-192, a seq the
    # log does not hold claims nothing; UNIQUE (automation_id, triggering_event_seq)
    # at :220-222): a redelivered gone-subject event is decided once — one SKIPPED
    # run, no second claim, no mission.
    aid, mid, seq = _gone_subject(rig)
    (run_id,) = rig.react(seq)['runs']
    assert rig.react(seq) == {'runs': [], 'settled': None}
    run = rig.run(run_id)
    assert (run.state, run.reason_code) == ('SKIPPED', 'condition_false')
    assert run.reason.startswith('stale: ')
    assert len(rig.all(entities.AutomationRun)) == 1
    assert rig.made() == []
