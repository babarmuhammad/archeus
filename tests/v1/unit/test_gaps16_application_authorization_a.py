"""Gap probes for archeus/core/application/authorization.py decision record and start
presentation (record, _overall, _presented_start, _presented). Fake tx and fake
mission/plan/task; no database, no clock. Each test names the source branch it
catches."""

from types import SimpleNamespace

import pytest

from archeus.core.application import authorization as A
from archeus.core.domain import ids
from archeus.core.domain.values import Ref


class FakeTx:

    def __init__(self):
        self.conn = None
        self.inserted, self.events = [], []

    def insert(self, entity, *, actor):
        self.inserted.append(entity)
        return entity

    def append(self, event):
        self.events.append(event)


def mission(**kw):
    return SimpleNamespace(id=ids.new_id('mission'), title='Ship it', objective='Make it work',
                           workspace_id=ids.GLOBAL_WORKSPACE, project_id=None, **kw)


def plan():
    return SimpleNamespace(id=ids.new_id('plan'), plan_version=3, digest='d' * 64,
                           summary='a plan')


def item(cls='fs.write', decision='ALLOW', matched=(), task=None, implied_by=None):
    return {'class': cls, 'action': {'target': 'x.py', 'paths': ['x.py']},
            'decision': decision, 'reason': 'because', 'matched': list(matched),
            'task': task, 'implied_by': implied_by}


def rec(tx, items, **kw):
    kw.setdefault('actor', Ref('user_device', ids.new_id('principal')))
    kw.setdefault('stage', 'start')
    kw.setdefault('outcome', 'recorded')
    kw.setdefault('reason', 'r')
    return A.record(tx, mission=kw.pop('mission', mission()), decision=kw.pop(
        'decision', 'ALLOW'), items=items, **kw)


@pytest.mark.parametrize('asks, text', [
    (True, 'the mission stays as it is, idle'),
    (False, 'the mission is cancelled'),
])
def test_start_reject_text_follows_whether_the_mission_asks_before_start(monkeypatch, asks,
                                                                         text):
    """authorization.py:324-327 the reject consequence depends on asks_before_start."""
    monkeypatch.setattr(A, 'asks_before_start', lambda conn, m: asks)
    out = A._presented_start(None, mission(), [item()], 'why')
    assert text in out['consequences']['reject']


def test_start_what_rows_copy_class_target_decision_and_why_only(monkeypatch):
    """authorization.py:315-317 task, title, paths and implied_by are None on a start."""
    monkeypatch.setattr(A, 'asks_before_start', lambda conn, m: False)
    out = A._presented_start(None, mission(), [item('net', 'ASK')], 'why')
    assert out['what'] == [{'task': None, 'title': None, 'class': 'net', 'target': 'x.py',
                            'paths': None, 'implied_by': None, 'decision': 'ASK',
                            'why': 'because'}]


def test_start_against_names_the_mission_only_and_resources_are_distinct_sorted_classes(
        monkeypatch):
    """authorization.py:319-322 plan and task None; resources deduped and sorted."""
    monkeypatch.setattr(A, 'asks_before_start', lambda conn, m: False)
    m = mission()
    out = A._presented_start(None, m, [item('net'), item('fs.write'), item('net')], 'why')
    assert out['against'] == {'mission': {'id': m.id, 'title': 'Ship it',
                                          'objective': 'Make it work'},
                              'plan': None, 'task': None}
    assert out['resources'] == ['fs.write', 'net']


def test_a_start_presentation_never_reads_tasks_and_never_reflects_step_up(monkeypatch):
    """authorization.py:333-336 kind 'start' returns before _tasks, so plan None is safe;
    step_up is hard False in the start consequences."""
    def boom(conn, plan):
        raise AssertionError('_tasks must not run for a start')
    monkeypatch.setattr(A, '_tasks', boom)
    monkeypatch.setattr(A, 'asks_before_start', lambda conn, m: False)
    out = A._presented(FakeTx(), 'start', mission(), None, None, [item()], 'why', True)
    assert out['consequences']['step_up'] is False


def test_overall_is_the_strictest_decision_and_allow_for_no_items():
    """authorization.py:309-310 max by R.STRICTNESS; an empty item list is ALLOW."""
    items = [item(decision='ALLOW'), item(decision='DENY'), item(decision='ASK')]
    assert A._overall(items) == 'DENY'
    assert A._overall([]) == 'ALLOW'


def test_record_dedupes_matched_rules_by_id_in_first_seen_order():
    """authorization.py:278-283 a rule matched by two items is kept once, first-seen."""
    r1, r2 = {'id': 'r1'}, {'id': 'r2'}
    tx = FakeTx()
    d = rec(tx, [item(matched=[r2, r1]), item(matched=[r1])])
    assert [r['id'] for r in d.matched_rules] == ['r2', 'r1']


def test_record_subject_falls_back_task_then_plan_then_mission_and_an_explicit_one_wins():
    """authorization.py:287-289 subject fallback order; a given subject is used as is."""
    m, p = mission(), plan()
    task = SimpleNamespace(id=ids.new_id('task'))
    tx = FakeTx()
    assert rec(tx, [item()], mission=m, plan=p, task=task).subject == Ref('task', task.id)
    assert rec(tx, [item()], mission=m, plan=p).subject == Ref('plan', p.id)
    assert rec(tx, [item()], mission=m).subject == Ref('mission', m.id)
    explicit = Ref('mission', m.id)
    assert rec(tx, [item()], mission=m, plan=p, subject=explicit).subject == explicit


def test_record_plan_fields_are_none_without_a_plan_and_copied_with_one():
    """authorization.py:290-292 plan_id, plan_version and plan_digest follow the plan."""
    p = plan()
    tx = FakeTx()
    bare = rec(tx, [item()])
    assert (bare.plan_id, bare.plan_version, bare.plan_digest) == (None, None, None)
    d = rec(tx, [item()], plan=p)
    assert (d.plan_id, d.plan_version, d.plan_digest) == (p.id, 3, 'd' * 64)


@pytest.mark.parametrize('decision, visibility', [
    ('ASK', 'user'), ('DENY', 'user'), ('ALLOW', 'system'),
])
def test_policy_decision_event_visibility_follows_the_decision(decision, visibility):
    """authorization.py:300-305 ASK and DENY are shown to the user, the rest is system."""
    tx = FakeTx()
    d = rec(tx, [item(decision=decision)], decision=decision)
    ev = tx.events[-1]
    assert ev.visibility == visibility
    assert ev.type == 'policy_decision.created'
    assert set(ev.payload) == {'stage', 'decision', 'outcome', 'mission_id', 'plan_id',
                               'task_id'}
    assert ev.payload['mission_id'] == d.mission_id


def test_record_stores_principal_approval_and_engine_version():
    """authorization.py:296-298 principal is {kind, id}; approval_id and str engine version
    are stored as given."""
    actor = Ref('user_device', ids.new_id('principal'))
    tx = FakeTx()
    approval = ids.new_id('approval')
    d = rec(tx, [item()], actor=actor, approval_id=approval)
    assert d.principal == {'kind': 'user_device', 'id': actor.id}
    assert d.approval_id == approval
    assert d.engine_version == str(A.R.ENGINE_VERSION)
