"""Codex design review of 22 December: where a mission lost its plan, its review or its turn."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archeus.core.domain import entities, guards, ids  # noqa: E402
from archeus.core.domain.events import new_event  # noqa: E402
from archeus.core.domain.guards import MissionFacts, TaskFact  # noqa: E402
from archeus.core.domain.values import Ref  # noqa: E402
from archeus.core.planning import worker as planning_worker  # noqa: E402
from archeus.core.verification import reviewer  # noqa: E402
from v1.unit import test_gaps_core_planning_worker as P  # noqa: E402
from v1.unit.test_gaps_core_verification_worker import rig as review_rig  # noqa: E402,F401
from v1.unit.test_guards import _mission  # noqa: E402

plan_rig = P.rig


@pytest.fixture(autouse=True)
def own_home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))


@pytest.mark.parametrize('failure_class,ok', [('rejected', True), ('execution', False)])
def test_a_rejected_task_replans_with_attempts_left(failure_class, ok):
    t = TaskFact(key='t1', kind='code_change', state='FAILED', attempts=1, max_attempts=3,
                 failure_class=failure_class)
    assert guards.task_failed_retryable(_mission(), MissionFacts(tasks=(t,))).passed is ok


@pytest.mark.parametrize('field', ['requirements', 'constraints'])
def test_a_review_of_what_the_mission_no_longer_asks_is_dropped(
        review_rig, monkeypatch, field):  # noqa: F811
    monkeypatch.setattr(reviewer, 'executions_of', lambda conn, m: [])
    monkeypatch.setattr(reviewer, 'prompt', lambda *a, **kw: 'PROMPT')
    monkeypatch.setattr(reviewer, 'resource_of', lambda conn, rd: {
        'harness_id': 'h', 'account': 'a', 'model': 'm'})
    monkeypatch.setattr(reviewer, 'independent', lambda res, executed: True)
    rd, change = ids.new_id('route_decision'), [True]

    def grow(tx, *, actor):
        tx.update(entities.Mission, r.mid, {field: ({'text': 'new', 'origin': 'explicit'},)},
                  actor=actor)
        tx.append(new_event('mission.updated', Ref('mission', r.mid), actor,
                            payload={'fields': [field]}))

    def run(**_kw):
        if change.pop() if change else False:
            r.db.writer.execute(grow, {'actor': Ref('system', ids.new_id('principal'))})
        r.drow(id=rd, outcome=None)
        return SimpleNamespace(state='ok', parsed={'verdict': 'accept', 'risks': []},
                               route_decision_id=rd, attempts=1, account_ref='a', usage=None)
    r = review_rig(mission_state='REVIEWING', task_state='SUCCEEDED',
                   calls=SimpleNamespace(run=run))
    r.worker._review(r.mid)
    assert r.where(entities.Review) == []
    assert not [f for f in r.missions.fired if f[1] == 'accept']
    assert 'superseded' in r.get(entities.RouteDecision, rd).outcome['reason']
    assert ('review', r.mid) in r.plan()            # asked again, over what it asks now


def _in_a_project(rig):
    mid, seq = P.started(rig)
    pid = ids.new_id('project')

    def link(tx, *, actor):
        tx.insert(entities.Project(id=pid, workspace_id=P.WS, name='p'), actor=actor)
        tx.update(entities.Mission, mid, {'project_id': pid}, actor=actor)
        tx.append(new_event('mission.updated', Ref('mission', mid), actor,
                            payload={'fields': []}, workspace=P.WS))
    rig._do(link)

    def head_moved(tx, *, actor):
        tx.append(new_event('project.changed', Ref('project', pid), actor, payload={},
                            workspace=P.WS, project=pid))
    return mid, seq, head_moved


@pytest.mark.parametrize('moves,planned', [(1, True), (2, True), (99, False)])
def test_a_project_that_moves_during_planning_does_not_lose_the_plan(plan_rig, moves, planned):
    rig = plan_rig
    mid, seq, head_moved = _in_a_project(rig)

    def run(**kw):
        rig.calls.seen.append(kw)
        rig.rdid = ids.new_id('route_decision')
        rig.call_row()
        if len(rig.calls.seen) <= moves:
            rig._do(head_moved)
        return P.call_result('ok', P.task_answer(), rig.rdid)
    rig.calls.run = run
    did = rig.worker.plan(mid, seq, 'the mission needs a plan')
    assert len(rig.calls.seen) == (moves + 1 if planned else planning_worker.STALE_TRIES)
    assert len(rig.where(entities.Plan)) == (1 if planned else 0)
    if planned:
        assert did == 'plan:1'
    else:                           # said on the mission, not left waiting in silence
        blocked = rig.mission().planning_blocked
        assert blocked['outcome'] == 'failed' and 'the context changed' in blocked['detail']
