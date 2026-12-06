"""T-1936 (P20 probe): the V1 application layer's authorization, automation rules, resource
accounting and lifecycle transitions, probed at their edges.

Seams only: fake transactions over in-memory rows, `rows.get` / `rows.where` monkeypatched (the
expiry sweep and the ledger totals read a real database, fyq784),
`paths.stop_sentinel` pointed at tmp_path, the events and commands the code calls replaced where
they would write. No processes, no sockets, no real home directory.

Each strict xfail names the source line that is wrong. Every other test pins behaviour that is
correct today; a probe that found a deliberate choice (for example D8 in `expire_due`) pins it.
"""

from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace

import hashlib

import pytest

from archeus.core.application import authorization as AZ
from archeus.core.application import automations as A
from archeus.core.application import lifecycle
from archeus.core.application import resources
from archeus.core.automation import matcher
from archeus.core.domain import entities, events as ev, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import rows
from archeus.infra.db.writer import NotFound, VersionConflict
from archeus.node import local, staging
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig

NOW = '2026-11-14T12:00:00.000Z'
PAST = '2026-11-14T11:00:00.000Z'
NOW_EPOCH = datetime(2026, 11, 14, 12, 0, tzinfo=timezone.utc).timestamp()
TODAY = '2026-11-14T00:00:00.000Z'
DEV = ids.new_id('principal')
AUTO = ids.new_id('principal')
GHOST = ids.new_id('principal')


def _row(entity, version=1, created_at=NOW):
    return rows.Row(entity, version, created_at, created_at, 'p', 'p')


def _owner(store_id=DEV, scopes=('admin',)):
    return _row(entities.Principal(id=store_id, kind='user_device', scopes=scopes))


def _automation(state='ENABLED', **kw):
    base = dict(id=ids.new_id('automation'), workspace_id=ids.GLOBAL_WORKSPACE, name='a',
                project_id=None, trigger={'kind': 'event', 'type': 'mission.state_changed',
                                          'where': {}},
                template={'title': 't', 'objective': 'o', 'success_criteria': []},
                max_depth=3, rate_limit=6, principal_id=ids.new_id('principal'),
                armed_seq=0, state=state)
    base.update(kw)
    return entities.Automation(**base)


def _event(type_='mission.state_changed', payload=None, seq=20, subject=('mission', 'm1')):
    return SimpleNamespace(type=type_, payload=payload or {}, seq=seq, subject=Ref(*subject),
                           workspace=ids.GLOBAL_WORKSPACE, project=None,
                           actor=Ref('user_device', DEV), id=ids.new_ulid(), cause_chain=(),
                           to_envelope=lambda: {})


class FakeTx:
    """The writer Tx seams the application commands touch: get, where, insert, append,
    transition. Rows are kept in a list and never reach a database."""

    def __init__(self, stored=(), conn=None, now=NOW):
        self.conn, self.now, self.live = conn, now, None
        self.stored = list(stored)
        self.transitions = []
        self.inserted = []

    def get(self, cls, entity_id):
        return next((r for r in self.stored
                     if type(r.entity) is cls and r.entity.id == entity_id), None)

    def where(self, cls, **eq):
        return [r for r in self.stored if type(r.entity) is cls
                and all(getattr(r.entity, k) == v for k, v in eq.items())]

    def insert(self, entity, actor=None):
        self.inserted.append(entity)
        row = _row(entity)
        self.stored.append(row)
        return row

    def append(self, event):
        return SimpleNamespace(seq=len(self.inserted) + 1, type=event.type)

    def transition(self, cls, entity_id, to, **kw):
        self.transitions.append((cls, entity_id, to, kw))
        row = self.get(cls, entity_id)
        if row is not None:
            moved = _row(replace(row.entity, state=to), row.version + 1)
            self.stored = [moved if r is row else r for r in self.stored]
        return ('ROW', 'EVENT')


def _patch_rows(monkeypatch, store):
    """rows.get / rows.where over an in-memory list of Row objects."""
    def get(conn, cls, entity_id):
        return next((r for r in store if type(r.entity) is cls and r.entity.id == entity_id),
                    None)

    def where(conn, cls, **eq):
        return [r for r in store if type(r.entity) is cls
                and all(getattr(r.entity, k) == v for k, v in eq.items())]
    def listed(conn, cls, *, after_rowid=None, **eq):
        return where(conn, cls, **eq)
    monkeypatch.setattr(rows, 'get', get)
    monkeypatch.setattr(rows, 'where', where)
    monkeypatch.setattr(rows, 'listed', listed)


def _no_stop(monkeypatch, tmp_path):
    stop = tmp_path / 'stop'
    monkeypatch.setattr(AZ.paths, 'stop_sentinel', lambda: str(stop))
    return stop


# ── lifecycle: the state machine and the optimistic-concurrency check ───────────────────

def _run_row(state, version=1):
    run = entities.AutomationRun(id=ids.new_id('automation_run'),
                                 automation_id=ids.new_id('automation'),
                                 triggering_event_seq=1, state=state)
    return _row(run, version)


def test_a_trigger_with_no_edge_from_the_current_state_is_refused_and_writes_nothing():
    # lifecycle.py:65 resolve: a finished run has no edge out, so a second claim is refused
    row = _run_row('SUCCEEDED')
    tx = FakeTx([row])
    with pytest.raises(lifecycle.IllegalTrigger) as exc:
        lifecycle.fire(tx, entities.AutomationRun, row.entity.id, 'conditions_met',
                       actor=Ref('user_device', DEV), reason='again')
    assert exc.value.trigger == 'conditions_met'
    assert tx.transitions == []


def test_a_matching_integer_version_is_accepted_and_the_move_is_written():
    # control for the bool probe below: the fixture does reach tx.transition when the version is an int
    row = _run_row('CLAIMED', version=1)
    tx = FakeTx([row])
    lifecycle.fire(tx, entities.AutomationRun, row.entity.id, 'conditions_met',
                   actor=Ref('user_device', DEV), reason='matched', expected_version=1)
    assert [t[2] for t in tx.transitions] == ['POLICY_CHECK']


def test_a_stale_expected_version_is_a_conflict_and_nothing_is_written():
    row = _run_row('CLAIMED', version=3)
    tx = FakeTx([row])
    with pytest.raises(VersionConflict):
        lifecycle.fire(tx, entities.AutomationRun, row.entity.id, 'conditions_met',
                       actor=Ref('user_device', DEV), reason='r', expected_version=2)
    assert tx.transitions == []


def test_a_transition_on_an_unknown_id_is_not_found():
    tx = FakeTx([])
    with pytest.raises(NotFound):
        lifecycle.fire(tx, entities.AutomationRun, ids.new_id('automation_run'),
                       'conditions_met', actor=Ref('user_device', DEV), reason='r')


@pytest.mark.parametrize('reason', ['', '   ', None])
def test_a_transition_without_a_reason_is_refused_because_the_audit_trail_needs_one(reason):
    row = _run_row('CLAIMED')
    tx = FakeTx([row])
    with pytest.raises(ValueError, match='a transition needs a reason'):
        lifecycle.fire(tx, entities.AutomationRun, row.entity.id, 'conditions_met',
                       actor=Ref('user_device', DEV), reason=reason)
    assert tx.transitions == []


def test_a_bool_expected_version_is_refused_not_read_as_version_one():
    row = _run_row('CLAIMED', version=1)
    tx = FakeTx([row])
    with pytest.raises(ValueError, match='expected_version is an integer'):
        lifecycle.fire(tx, entities.AutomationRun, row.entity.id, 'conditions_met',
                       actor=Ref('user_device', DEV), reason='r', expected_version=True)
    assert tx.transitions == []


# ── automations: writing a rule, validating its trigger ─────────────────────────────────

@pytest.mark.parametrize('every, want', [('60s', '60s'), ('15', '15m'), ('7d', '7d'),
                                         ('90m', '90m'), ('000001h', '1h')])
def test_a_schedule_period_in_the_grammar_is_stored_in_its_normal_form(every, want):
    got = matcher.validate_trigger({'kind': 'schedule', 'every': every}, ev.REGISTRY)
    assert got == {'kind': 'schedule', 'every': want}


@pytest.mark.parametrize('every', ['0m', '59s', '8d', '-5m', '', '15 minutes', '1' * 400,
                                   10 ** 400, True, float('nan'), None])
def test_a_schedule_period_outside_the_grammar_is_refused_without_overflow(every):
    # matcher.py _schedule: the type check and the \d{1,6} bound come first, so 10 ** 400 and NaN
    # never reach math or int()
    with pytest.raises(matcher.Invalid):
        matcher.validate_trigger({'kind': 'schedule', 'every': every}, ev.REGISTRY)


def test_a_schedule_trigger_with_an_extra_key_is_refused():
    with pytest.raises(matcher.Invalid, match='a schedule trigger has no'):
        matcher.validate_trigger({'kind': 'schedule', 'every': '15m', 'where': {}}, ev.REGISTRY)


@pytest.mark.parametrize('type_', ['automation.created', 'automation_run.created'])
def test_an_automation_cannot_be_triggered_by_its_own_bookkeeping_events(type_):
    # matcher.py:63 FORBIDDEN_PREFIXES: a rule reacting to its own events is a loop by construction
    with pytest.raises(matcher.Invalid, match='loop by construction'):
        matcher.validate_trigger({'kind': 'event', 'type': type_, 'where': {}}, ev.REGISTRY)


@pytest.mark.parametrize('trigger, why', [
    ({'kind': 'event', 'type': 'no.such', 'where': {}}, 'not a registered event type'),
    ({'kind': 'event', 'type': 'mission.state_changed', 'where': {'a b': 1}}, 'top-level payload'),
    ({'kind': 'event', 'type': 'mission.state_changed', 'where': {'to': {'regex': 'x'}}},
     'where test is a value'),
    ({'kind': 'event', 'type': 'mission.state_changed', 'where': {'to': [1]}}, 'where value is'),
    ({'kind': 'event', 'type': 'mission.state_changed', 'where': {'to': {'glob': 'a',
                                                                         'not_glob': 'b'}}},
     'where test is a value'),
    ({'kind': 'event', 'type': 'mission.state_changed', 'where': {'to': {'glob': 'x' * 201}}},
     'at most 200'),
    ({'kind': 'event', 'type': 'mission.state_changed', 'where': {}, 'extra': 1}, 'has no'),
    ({'kind': 'condition', 'type': 'mission.state_changed'}, 'condition triggers'),
])
def test_a_malformed_event_trigger_is_refused(trigger, why):
    with pytest.raises(matcher.Invalid, match=why):
        matcher.validate_trigger(trigger, ev.REGISTRY)


@pytest.mark.xfail(strict=True, reason="matcher.py:79-80 a NaN where value passes the scalar "
                   "check; NaN equals nothing, so the rule is accepted and can never fire")
def test_a_nan_where_value_is_refused_at_write_time():
    with pytest.raises(matcher.Invalid):
        matcher.validate_trigger({'kind': 'event', 'type': 'mission.state_changed',
                                  'where': {'to': float('nan')}}, ev.REGISTRY)


def test_a_bool_and_an_int_in_a_where_test_never_match_each_other():
    # matcher.py:144 `type(want) is type(got)`: True must not satisfy 1, nor 1 satisfy True
    as_int = {'kind': 'event', 'type': 'x.y', 'where': {'n': 1}}
    as_bool = {'kind': 'event', 'type': 'x.y', 'where': {'n': True}}
    assert matcher.matches(as_int, 'x.y', {'n': True})[0] is False
    assert matcher.matches(as_bool, 'x.y', {'n': 1})[0] is False
    assert matcher.matches(as_int, 'x.y', {'n': 1})[0] is True


def test_a_glob_is_case_sensitive_and_only_matches_a_string():
    t = {'kind': 'event', 'type': 'x.y', 'where': {'p': {'glob': 'a*'}}}
    assert matcher.matches(t, 'x.y', {'p': 'abc'})[0] is True
    assert matcher.matches(t, 'x.y', {'p': 'Abc'})[0] is False
    assert matcher.matches(t, 'x.y', {'p': 5})[0] is False


def test_a_template_that_asks_for_more_than_a_mission_is_refused():
    base = {'title': 'T', 'objective': 'o'}
    with pytest.raises(matcher.Invalid, match='asks for a mission and nothing else'):
        matcher.validate_template(dict(base, model='opus'))
    with pytest.raises(matcher.Invalid, match='is not a placeholder'):
        matcher.validate_template(dict(base, objective='run {env.HOME}'))
    with pytest.raises(matcher.Invalid, match='success_criteria is a list'):
        matcher.validate_template(dict(base, success_criteria=[{'text': 'x', 'check': 'bot'}]))


def test_a_rendered_payload_value_is_one_clean_line_capped_at_200_characters():
    tpl = {'title': 'T', 'objective': 'o {payload.x}', 'success_criteria': []}
    out = matcher.render(tpl, 'mission.state_changed', 3, ('mission', 'm1'),
                         {'x': 'a\x07b\n' + 'z' * 500})
    assert out['objective'] == 'o ' + ('a b ' + 'z' * 500)[:200]
    assert '\n' not in out['objective'] and '\x07' not in out['objective']


@pytest.mark.parametrize('due, every, now, want', [(100, 60, 100, 160), (100, 60, 130, 160),
                                                   (100, 60, 50, 100), (100, 60, 220, 280)])
def test_the_next_schedule_time_is_on_the_due_grid_and_after_now(due, every, now, want):
    assert matcher.next_due(due, every, now) == want


def test_a_rule_missing_a_required_field_is_refused_at_create(monkeypatch):
    _patch_rows(monkeypatch, [_owner()])
    tx = FakeTx()
    with pytest.raises(matcher.Invalid, match='needs a objective'):
        A.create(tx, actor=Ref('user_device', DEV), name='n',
                 trigger={'kind': 'event', 'type': 'mission.state_changed', 'where': {}},
                 template={'title': 't'})


def test_an_automation_principal_cannot_create_a_rule(monkeypatch):
    _patch_rows(monkeypatch, [_row(entities.Principal(id=AUTO, kind='automation',
                                                       scopes=('create_mission',)))])
    with pytest.raises(AZ.NotPermitted):
        A.create(FakeTx(), actor=Ref('automation', AUTO), name='n',
                 trigger={'kind': 'event', 'type': 'mission.state_changed', 'where': {}},
                 template={'title': 't', 'objective': 'o'})


def test_set_state_on_an_unknown_rule_is_not_found_and_an_unknown_action_is_refused(monkeypatch):
    _patch_rows(monkeypatch, [_owner()])
    with pytest.raises(NotFound):
        A.set_state(FakeTx(), actor=Ref('user_device', DEV),
                    automation_id=ids.new_id('automation'), action='enable')
    with pytest.raises(ValueError, match='action is enable, disable or archive'):
        A.set_state(FakeTx(), actor=Ref('user_device', DEV),
                    automation_id=ids.new_id('automation'), action='delete')


def test_set_state_with_a_stale_version_is_a_conflict(monkeypatch):
    _patch_rows(monkeypatch, [_owner()])
    a = _automation(state='ENABLED')
    tx = FakeTx([_row(a, version=3)])
    with pytest.raises(VersionConflict):
        A.set_state(tx, actor=Ref('user_device', DEV), automation_id=a.id, action='disable',
                    expected_version=2)
    assert tx.transitions == []


# ── automations: which rules fire, and when a schedule is due ───────────────────────────

def test_a_disabled_rule_does_not_fire_and_an_enabled_one_does(monkeypatch):
    on, off = _automation(), _automation(state='DISABLED')
    _patch_rows(monkeypatch, [_row(on), _row(off)])
    got = [a.id for a, _why in A.candidates(None, _event())]
    assert got == [on.id]


def test_a_rule_does_not_fire_for_an_event_at_or_before_its_arming(monkeypatch):
    a = _automation(armed_seq=20)
    _patch_rows(monkeypatch, [_row(a)])
    assert A.candidates(None, _event(seq=20)) == []
    assert [x.id for x, _ in A.candidates(None, _event(seq=21))] == [a.id]


def test_a_disabled_or_suspended_schedule_is_never_due(monkeypatch):
    sched = {'kind': 'schedule', 'every': '15m'}
    on = _automation(trigger=sched, next_run_at=PAST)
    off = _automation(state='DISABLED', trigger=sched, next_run_at=PAST)
    held = _automation(state='SUSPENDED', trigger=sched, next_run_at=PAST)
    _patch_rows(monkeypatch, [_row(on), _row(off), _row(held)])
    assert [a.id for a in A.due(None, NOW)] == [on.id]


def test_the_e_stop_holds_a_due_schedule_with_a_reason(monkeypatch, tmp_path):
    stop = _no_stop(monkeypatch, tmp_path)
    a = _automation(trigger={'kind': 'schedule', 'every': '15m'}, next_run_at=PAST)
    assert A._waiting(None, a) is None
    stop.write_text('', encoding='utf-8')
    assert A._waiting(None, a) == 'Core disarmed'


@pytest.mark.parametrize('depth, escalated', [(2, False), (3, True)])
def test_a_rule_reacting_at_its_depth_cap_escalates_instead_of_creating_another_mission(
        db, monkeypatch, tmp_path, depth, escalated):
    # automations.py:305 `depth >= a.max_depth`: a rule that fires on its own output runs out
    # of depth and escalates; one level below the cap still creates its mission
    _no_stop(monkeypatch, tmp_path)
    parent = SimpleNamespace(depth=depth)
    monkeypatch.setattr(rows, 'get', lambda conn, cls, eid: _row(parent)
                        if cls is entities.AutomationRun else None)
    calls = []
    monkeypatch.setattr(A.commands, 'create_mission',
                        lambda tx, **kw: calls.append(kw) or {'id': 'mis_1'})
    monkeypatch.setattr(resources, 'bound_homes', lambda conn, live: {})
    monkeypatch.setattr(A, 'public_event', lambda env, shown: {'payload': {}})
    a = _automation(max_depth=3)
    e = _event('mission.created', seq=40, subject=('automation_run', 'run_parent'))
    with db.read() as conn:
        tx = FakeTx(conn=conn)
        A._claim(tx, Ref('automation', a.principal_id), a, e, {'type': e.type, 'where': {}})
    states_seen = [t[2] for t in tx.transitions]
    if escalated:
        assert states_seen == ['ESCALATED']
        assert calls == []
    else:
        assert states_seen == ['POLICY_CHECK', 'MISSION_CREATED']
        assert len(calls) == 1


# ── authorization: who may do what ──────────────────────────────────────────────────────

@pytest.mark.parametrize('scope', [' admin', 'Admin', 'admin ', 'ADMIN'])
def test_a_scope_spelled_with_case_or_space_does_not_match_admin(monkeypatch, scope):
    _patch_rows(monkeypatch, [_owner()])
    with pytest.raises(AZ.NotPermitted):
        AZ._principal(FakeTx(), Ref('user_device', DEV), scope)


@pytest.mark.parametrize('scope', ['Admin', ' admin', 'admin '])
def test_the_principal_entity_refuses_a_scope_spelled_with_case_or_space(scope):
    with pytest.raises(ValueError):
        entities.Principal(id=DEV, kind='user_device', scopes=(scope,))


@pytest.mark.parametrize('principal_id', ['', None, GHOST])
def test_an_empty_none_or_unknown_principal_is_not_permitted(monkeypatch, principal_id):
    _patch_rows(monkeypatch, [_owner()])
    with pytest.raises(AZ.NotPermitted):
        AZ._principal(FakeTx(), SimpleNamespace(kind='user_device', id=principal_id), 'admin')


def test_a_user_device_without_admin_is_not_permitted(monkeypatch):
    _patch_rows(monkeypatch, [_owner(scopes=())])
    with pytest.raises(AZ.NotPermitted):
        AZ.create_rule(FakeTx(), actor=Ref('user_device', DEV), scope_level='GLOBAL',
                       action_class='read', decision='ALLOW')


def test_an_automation_principal_cannot_write_a_policy_rule(monkeypatch):
    _patch_rows(monkeypatch, [_row(entities.Principal(id=AUTO, kind='automation',
                                                       scopes=('create_mission',)))])
    with pytest.raises(AZ.NotPermitted):
        AZ.create_rule(FakeTx(), actor=Ref('automation', AUTO), scope_level='GLOBAL',
                       action_class='read', decision='ALLOW')


def test_a_rule_expiry_needs_a_timezone_and_is_kept_in_utc():
    assert AZ._expiry(None) is None
    assert AZ._expiry('2026-11-14T14:00:00+02:00') == NOW
    for bad in ('2026-11-14T12:00:00', 'tomorrow', 12345):
        with pytest.raises(ValueError):
            AZ._expiry(bad)


def test_a_rule_scoped_to_a_project_that_does_not_exist_is_refused(monkeypatch):
    _patch_rows(monkeypatch, [_owner()])
    with pytest.raises(ValueError, match='names no project'):
        AZ.create_rule(FakeTx(), actor=Ref('user_device', DEV), scope_level='PROJECT',
                       scope_ref='prj_missing', action_class='read', decision='ALLOW')


def test_a_rule_with_a_naive_expiry_is_refused_before_anything_is_written(monkeypatch):
    _patch_rows(monkeypatch, [_owner()])
    tx = FakeTx()
    with pytest.raises(ValueError, match='ISO timestamp with a timezone'):
        AZ.create_rule(tx, actor=Ref('user_device', DEV), scope_level='GLOBAL',
                       action_class='read', decision='ALLOW', expires_at='2026-12-01T00:00:00')
    assert tx.inserted == []


def test_an_approval_at_or_past_its_expiry_is_not_eligible_whatever_the_mission_says():
    a = SimpleNamespace(id='apr_1', kind='action', expires_at=NOW)
    assert AZ.ineligible(None, a, now=NOW) == ('expired', 'expired at ' + NOW)


def test_an_approved_plan_approval_is_not_swept_at_expiry_because_d8_says_so(db, monkeypatch):
    # authorization.py:875 documents D8: an APPROVED plan or task approval does not expire; the
    # sweep moves only PENDING approvals and APPROVED action approvals
    r = Rig(db)
    mid = r.mission()
    made, names = [('pl_ok', 'plan', 'APPROVED'), ('tk_ok', 'task', 'APPROVED'),
                   ('pl_pend', 'plan', 'PENDING'), ('ac_ok', 'action', 'APPROVED')], {}

    def put(tx, actor):
        for name, kind, state in made:
            a = entities.Approval(id=ids.new_id('approval'), subject=Ref('mission', mid),
                                  kind=kind, action_hash=hashlib.sha256(name.encode()).hexdigest(),
                                  requested_by=r.user.id, mission_id=mid, state=state,
                                  expires_at=PAST)
            names[a.id] = name
            tx.insert(a, actor=actor)
            tx.append(new_event('approval.requested', Ref('approval', a.id), actor))
    r.do(put)
    fired = []
    monkeypatch.setattr(lifecycle, 'fire', lambda tx, cls, eid, trig, **kw: fired.append(eid))
    out = db.writer.execute(AZ.expire_due, {'actor': r.user})
    assert sorted(names[i] for i in out['expired']) == ['ac_ok', 'pl_pend']
    assert sorted(names[i] for i in fired) == ['ac_ok', 'pl_pend']


def test_the_e_stop_flag_is_a_file_check_on_the_stop_sentinel(monkeypatch, tmp_path):
    stop = _no_stop(monkeypatch, tmp_path)
    assert AZ.estop_armed() is False
    stop.write_text('', encoding='utf-8')
    assert AZ.estop_armed() is True


# ── resources: accounting that must never report a number it does not have ─────────────

def _call(outcome=None, result='selected', max_run_s=60, created='2026-11-14T11:59:00.000Z'):
    return SimpleNamespace(entity=SimpleNamespace(outcome=outcome, result=result,
                                                  requirements={'max_run_s': max_run_s}),
                           created_at=created)


def test_an_own_call_is_live_until_its_bound_or_its_outcome_ends_it():
    assert resources.own_call_live(_call(), NOW_EPOCH) is True
    assert resources.own_call_live(_call(created='2026-11-14T11:58:00.000Z'), NOW_EPOCH) is False
    assert resources.own_call_live(_call(outcome='OK'), NOW_EPOCH) is False
    assert resources.own_call_live(_call(result='ask'), NOW_EPOCH) is False


def _account(db, actor):
    return db.writer.execute(resources.register_account, {
        'actor': actor, 'harness_id': 'fake', 'label': 'A', 'auth_kind': 'api_key',
        'auth': {'ok': True, 'detail': 'the probe said so'}})['id']


def _usage(db, actor, acc, created_at, **figures):
    rd = entities.RouteDecision(id=ids.new_id('route_decision'),
                                subject=Ref('archeus_call', 'brain'), result='selected',
                                decided_by='router', requirements={}, input_snapshot={})
    led = entities.UsageLedger(id=ids.new_id('usage_ledger'), route_decision_id=rd.id,
                               account_id=acc, **figures)

    def run(tx, actor):
        tx.insert(rd, actor=actor)
        tx.append(new_event('route.decided', Ref('route_decision', rd.id), actor))
        tx.now = created_at
        tx.insert(led, actor=actor)
        tx.append(new_event('usage.observed', Ref('account', acc), actor))
    db.writer.execute(run, {'actor': actor})


def test_unreported_usage_marks_the_total_incomplete_and_is_never_read_as_zero(db):
    # ADR-0048 §3 (resources.py:270-275): an estimate, a missing figure or a missing cost makes
    # its measure incomplete; the sum of what was reported is still returned
    r = Rig(db)
    acc = _account(db, r.user)
    _usage(db, r.system, acc, NOW, basis='reported_total', tokens_in=10, tokens_out=5,
           cost_usd=None)
    _usage(db, r.system, acc, NOW, basis='partial', tokens_in=None, tokens_out=7, cost_usd=0.5)
    _usage(db, r.system, acc, '2026-11-13T23:00:00.000Z', basis='reported_total',
           tokens_in=999, tokens_out=999)
    with db.read() as conn:
        got = resources.ledger_totals(conn, acc, TODAY, now=NOW_EPOCH, counts={})
    assert got == {'tokens_today': 22, 'cost_today': 0.5, 'running': 0,
                   'complete': {'tokens': False, 'cost': False}}


def test_an_account_with_a_lapsed_own_call_reports_both_measures_incomplete(db):
    r = Rig(db)
    acc = _account(db, r.user)
    _usage(db, r.system, acc, NOW, basis='reported_total', tokens_in=1, tokens_out=1, cost_usd=0.1)
    counts = {acc: {'running': 1, 'lapsed': True}}
    with db.read() as conn:
        got = resources.ledger_totals(conn, acc, TODAY, now=NOW_EPOCH, counts=counts)
    assert got['running'] == 1
    assert got['complete'] == {'tokens': False, 'cost': False}


@pytest.mark.parametrize('kw', [{'tokens_in': True}, {'tokens_out': -1},
                                {'cost_usd': True}, {'cost_usd': float('inf')}])
def test_a_ledger_figure_that_is_a_bool_negative_or_infinite_is_refused(kw):
    base = dict(id=ids.new_id('usage_ledger'), account_id='acc', basis='reported_total')
    with pytest.raises(ValueError):
        entities.UsageLedger(**dict(base, **kw))


def test_a_resource_policy_with_an_unknown_field_is_refused_before_it_is_written(monkeypatch):
    row = SimpleNamespace(entity=SimpleNamespace(id='rp_1', to_dict=lambda: {}))
    tx = SimpleNamespace(where=lambda cls, **eq: [row])
    monkeypatch.setattr(lifecycle, 'load', lambda tx, cls, eid: None)
    with pytest.raises(ValueError, match='a resource policy has only'):
        resources.set_resource_policy(tx, actor=Ref('user_device', DEV), account_id='acc',
                                      colour='red')


def test_a_resource_policy_with_a_negative_allocation_is_refused_by_the_entity():
    with pytest.raises(ValueError):
        entities.ResourcePolicy(id='rp_1', account_id='acc', allocation_pct=-1)


def test_a_non_user_device_cannot_change_a_resource_policy_or_mission_resources():
    with pytest.raises(AZ.NotPermitted):
        resources.set_resource_policy(SimpleNamespace(), actor=Ref('automation', 'a'),
                                      account_id='acc')
    with pytest.raises(AZ.NotPermitted):
        resources.set_mission_resources(SimpleNamespace(), actor=Ref('automation', 'a'),
                                        mission_id='m1', preferences={})


# ── node/local.py: an int too big for a float is no clock and no bound ─────────────────

def test_an_int_past_float_range_is_refused_as_a_quiescence_bound():
    with pytest.raises(staging.StageError):
        local.MxcLaunch(sdk_root=None, outcome=None, workspace=None, cwd=None,
                        command_line=None, timeout_ms=1, quiescence_wait=10 ** 400)


def test_an_int_past_float_range_is_no_clock_reading():
    launch = local.MxcLaunch.__new__(local.MxcLaunch)
    launch.clock = lambda: 10 ** 400
    with pytest.raises(OSError, match='no usable reading'):
        launch._now()
