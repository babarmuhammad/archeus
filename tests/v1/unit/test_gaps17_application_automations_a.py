"""Gap probes for archeus/core/application/automations.py run explanation (explain and
its helpers _event, _mine, _rationale, _run_view). rows.get/where/columns/table and
_event are patched with dict-backed fakes; no database, clock, network or subprocess.
Each test names the source branch it catches."""

from types import SimpleNamespace

import pytest

from archeus.core.application import automations, lifecycle
from archeus.core.domain import entities
from archeus.core.homes import Homes

STORE = {}
EVENTS = {}


def _ent(**kw):
    return SimpleNamespace(to_dict=lambda: dict(kw), **kw)


def _put(cls, ent):
    STORE.setdefault(cls, {})[ent.id] = ent


def _sub(kind, eid):
    return SimpleNamespace(kind=kind, id=eid)


@pytest.fixture
def world(monkeypatch):
    STORE.clear()
    EVENTS.clear()

    def get(conn, cls, eid):
        ent = STORE.get(cls, {}).get(eid)
        return None if ent is None else _row(ent)

    def where(conn, cls, **eq):
        return [_row(e) for e in STORE.get(cls, {}).values()
                if all(getattr(e, k) == v for k, v in eq.items())]

    monkeypatch.setattr(automations.rows, 'get', get)
    monkeypatch.setattr(automations.rows, 'where', where)
    monkeypatch.setattr(automations.rows, 'columns', lambda conn, table: ['id', 'mission_id'])
    monkeypatch.setattr(automations.rows, 'table', lambda cls: cls.__name__)
    monkeypatch.setattr(automations, '_event', lambda conn, seq: EVENTS.get(seq))

    _put(entities.Automation, _ent(id='auto1', name='nightly', trigger='mission.created',
                                   project_id='p1', principal_id='u1', state='ACTIVE',
                                   max_depth=3))
    _put(entities.AutomationRun, _ent(
        id='run1', automation_id='auto1', triggering_event_seq=7, mission_id='m1',
        rationale={'where': {'kind': {'test': 'kind == "x"', 'value': 'plain'}}},
        depth=1, state='DONE', reason_code='ok', reason='fine'))
    _put(entities.AutomationRun, _ent(
        id='run2', automation_id='auto1', triggering_event_seq=7, mission_id=None,
        rationale=None, depth=0, state='SKIPPED', reason_code='x', reason='y'))
    EVENTS[7] = SimpleNamespace(
        seq=7, id='evt7', type='mission.created', at='2026-01-01T00:00:00Z',
        actor=_sub('user', 'u1'), subject=_sub('mission', 'm1'), workspace='w1',
        project='p1', cause_chain=('c0',))

    _put(entities.Mission, _ent(id='m1', state='ACTIVE', origin='user', origin_ref='ref1',
                                integration_head='h1'))
    _put(entities.Mission, _ent(id='m2', state='ACTIVE', origin='user', origin_ref='ref2',
                                integration_head='h2'))
    _put(entities.Plan, _ent(id='plan1', mission_id='m1', plan_version=1, state='ACTIVE'))
    _put(entities.Plan, _ent(id='plan2', mission_id='m2', plan_version=1, state='ACTIVE'))
    _put(entities.Task, _ent(id='task1', mission_id='m1'))
    _put(entities.Task, _ent(id='task9', mission_id='m2'))
    _put(entities.Execution, _ent(id='ex1', mission_id='m1', task_id='task1', state='DONE',
                                  harness_id='h1', account_id='a1', model='mod',
                                  route_decision_id='gone'))
    _put(entities.Execution, _ent(id='ex2', mission_id='m1', task_id='task1', state='RUNNING',
                                  harness_id='h1', account_id='a1', model='mod',
                                  route_decision_id='rd2'))
    _put(entities.Execution, _ent(id='ex3', mission_id='m2', task_id='task9', state='DONE',
                                  harness_id='h2', account_id='a2', model='mod',
                                  route_decision_id=None))
    _put(entities.RouteDecision, _ent(id='rd1', mission_id='m1', subject=_sub('task', 'task1'),
                                      selected=True, harness_id='h1', account_id='a1',
                                      model='mod', result='ok'))
    _put(entities.RouteDecision, _ent(id='rd2', mission_id=None, subject=_sub('task', 'task1'),
                                      selected=True, harness_id='h1', account_id='a1',
                                      model='mod', result='ok'))
    _put(entities.PolicyDecision, _ent(id='pd1', mission_id='m1', stage='plan',
                                       decision='allow', outcome='ok'))
    _put(entities.PolicyDecision, _ent(id='pd2', mission_id='m2', stage='plan',
                                       decision='deny', outcome='no'))
    _put(entities.Approval, _ent(id='ap1', mission_id='m1', kind='plan', state='PENDING'))
    _put(entities.Approval, _ent(id='ap2', mission_id='m2', kind='plan', state='PENDING'))
    _put(entities.Review, _ent(id='rv1', mission_id='m1', state='DONE', verdict='pass',
                               reviewer='rev1', independent=True, summary='secret summary'))
    _put(entities.Review, _ent(id='rv2', mission_id='m2', state='DONE', verdict='fail',
                               reviewer='rev2', independent=False, summary='other'))
    _put(entities.Verification, _ent(id='v1', plan_id='plan1', subject=_sub('task', 'task9'),
                                     state='PASSED', verifier='code'))
    _put(entities.Verification, _ent(id='v2', plan_id='plan2', subject=_sub('task', 'task1'),
                                     state='PASSED', verifier='code'))
    _put(entities.Verification, _ent(id='v3', plan_id='plan2', subject=_sub('mission', 'm1'),
                                     state='FAILED', verifier='research'))
    _put(entities.Verification, _ent(id='v4', plan_id='plan2', subject=_sub('task', 'task9'),
                                     state='PASSED', verifier='code'))


def _row(ent):
    return SimpleNamespace(entity=ent, version=3, created_at='2026-01-01',
                           updated_at='2026-01-02')


def _explain(run_id):
    return automations.explain(object(), run_id, homes=Homes)


def test_explain_unknown_run_is_not_found(world):
    # automations.py:418-420
    with pytest.raises(lifecycle.NotFound):
        _explain('nope')


def test_explain_pruned_event_keeps_the_rest(world):
    # automations.py:423-425 and 429-434
    EVENTS.pop(7)
    out = _explain('run1')
    assert out['event'] is None
    assert out['run']['id'] == 'run1'
    assert out['automation']['id'] == 'auto1'
    assert out['why']['reason_code'] == 'ok'
    assert out['mission']['id'] == 'm1'


def test_explain_automation_block_keys(world):
    # automations.py:425-428
    assert _explain('run1')['automation'] == {
        'id': 'auto1', 'name': 'nightly', 'trigger': 'mission.created',
        'project_id': 'p1', 'principal_id': 'u1', 'state': 'ACTIVE'}


def test_explain_rationale_none_and_authored_tests(world):
    # automations.py:435 and 375-380
    assert _explain('run2')['why']['rationale'] is None
    out = _explain('run1')
    assert out['why']['rationale'] == {
        'where': {'kind': {'test': 'kind == "x"', 'value': 'plain'}}}
    assert out['why'] == {
        'rationale': out['why']['rationale'], 'depth': 1, 'max_depth': 3,
        'outcome': 'DONE', 'reason_code': 'ok', 'reason': 'fine'}


def test_explain_run_without_mission(world):
    # automations.py:438-439
    assert _explain('run2')['mission'] is None


def test_explain_routes_follow_execution_links(world):
    # automations.py:446-452; the dangling route_decision_id 'gone' is skipped (451)
    routes = _explain('run1')['mission']['routes']
    assert routes == [
        {'id': 'rd1', 'subject': {'kind': 'task', 'id': 'task1'}, 'selected': True,
         'harness_id': 'h1', 'account_id': 'a1', 'model': 'mod', 'result': 'ok'},
        {'id': 'rd2', 'subject': {'kind': 'task', 'id': 'task1'}, 'selected': True,
         'harness_id': 'h1', 'account_id': 'a1', 'model': 'mod', 'result': 'ok'}]


def test_explain_verifications_by_plan_task_or_mission(world):
    # automations.py:469-472
    assert [v['id'] for v in _explain('run1')['mission']['verifications']] == [
        'v1', 'v2', 'v3']


def test_explain_mission_filters_and_review_fields(world):
    # automations.py:456-460 and 473-475
    mission = _explain('run1')['mission']
    assert mission['policy_decisions'] == [
        {'id': 'pd1', 'stage': 'plan', 'decision': 'allow', 'outcome': 'ok'}]
    assert mission['approvals'] == [{'id': 'ap1', 'kind': 'plan', 'state': 'PENDING'}]
    assert mission['reviews'] == [
        {'id': 'rv1', 'state': 'DONE', 'verdict': 'pass', 'reviewer': 'rev1',
         'independent': True}]


def test_explain_plan_and_task_scope(world):
    # automations.py:441 and 443-448
    mission = _explain('run1')['mission']
    assert mission['plans'] == [{'id': 'plan1', 'version': 1, 'state': 'ACTIVE'}]
    assert [x['id'] for x in mission['executions']] == ['ex1', 'ex2']


def test_explain_run_view_merges_row_fields(world):
    # automations.py:383-385
    run = _explain('run1')['run']
    assert run == {
        'id': 'run1', 'automation_id': 'auto1', 'triggering_event_seq': 7,
        'mission_id': 'm1', 'rationale': {'where': {'kind': {'test': 'kind == "x"',
                                                             'value': 'plain'}}},
        'depth': 1, 'state': 'DONE', 'reason_code': 'ok', 'reason': 'fine',
        'version': 3, 'created_at': '2026-01-01', 'updated_at': '2026-01-02'}
