"""fyq212 probes for round 52 owner decisions 99 (outcomes.by_model takes the public mapper)
and 135 (provider prompts scrub a generic user-profile path). Strict xfail: each probe fails
under `--runxfail` for the reason in its marker. The path is synthetic and built from fragments."""

from types import SimpleNamespace

import pytest

from archeus.core.application import outcomes
from archeus.core.brain import intent as brain
from archeus.core.domain import entities
from archeus.core.homes import Homes, scrub_text
from archeus.core.planning import planner
from archeus.core.redact import redact
from archeus.core.verification import reviewer
from v1.integration.test_effort_routing import _finish, _rig

HOME = 'C:' + '\\Users\\' + 'zqpx' + '\\proj'
NO_HOMES = Homes()
USAGE = {'input_tokens': 10, 'output_tokens': 5, 'total_cost_usd': 0.25}


@pytest.mark.xfail(strict=True, reason='by_model takes no public mapper, so each route '
                   "decision's raw account_ref is emitted")
def test_by_model_takes_the_public_mapper(db):
    rig, _acct = _rig(db)
    _finish(rig, 'low', 'pass', USAGE)
    with rig.db.read() as conn:
        got = outcomes.by_model(conn, public=lambda key: 'PUBLIC-ID')
    assert {r['account_ref'] for g in got for r in g['by_route']} == {'PUBLIC-ID'}


@pytest.mark.xfail(strict=True, reason='planner.describe scrubs world text with the caller hook '
                   'only, so a generic C:\\Users\\<name> project root is kept')
def test_the_planner_prompt_scrubs_a_generic_profile_path(monkeypatch):
    project = SimpleNamespace(name='demo', root_paths=[HOME])
    monkeypatch.setattr(planner.rows, 'get', lambda conn, cls, i: SimpleNamespace(entity=project))
    pkg = {'subject_id': 'none', 'items': [
        {'ref': {'kind': 'project', 'id': 'P1'}, 'type': 'project', 'reason': 'r'}]}
    mission = SimpleNamespace(requirements=[], constraints=[])
    lines, _facts = planner.describe(None, pkg, mission,
                                     scrub=lambda t: scrub_text(redact(t), NO_HOMES))
    assert 'zqpx' not in '\n'.join(lines) and lines


@pytest.mark.xfail(strict=True, reason='brain.describe projects a knowledge text and a project '
                   'root with the registered homes only, so a generic profile path is kept')
def test_the_brain_prompt_scrubs_a_generic_profile_path(monkeypatch):
    def get(conn, cls, i):
        if cls is entities.Project:
            return SimpleNamespace(entity=SimpleNamespace(name='demo', root_paths=[HOME]))
        return SimpleNamespace(entity=SimpleNamespace(
            title='note', text='see ' + HOME, type='LESSON', state='CONFIRMED', source_kind='review'))
    monkeypatch.setattr(brain.rows, 'get', get)
    pkg = {'subject_id': 'none', 'items': [
        {'ref': {'kind': 'knowledge_item', 'id': 'K1'}, 'type': 'lesson', 'reason': 'r'},
        {'ref': {'kind': 'project', 'id': 'P1'}, 'type': 'project', 'reason': 'r'}]}
    lines, _facts = brain.describe(None, pkg, NO_HOMES)
    assert 'zqpx' not in '\n'.join(lines) and len(lines) == 2


@pytest.mark.xfail(strict=True, reason='reviewer.rules scrubs REVIEW.md text with the registered '
                   'homes only, so a generic profile path is kept')
def test_the_review_rules_prompt_scrubs_a_generic_profile_path(monkeypatch):
    monkeypatch.setattr(reviewer.rows, 'where', lambda conn, cls, **eq: [])
    m = SimpleNamespace(project_id='P1', integration_base='abc')
    out = reviewer.rules(None, m, 'Keep ' + HOME + ' out of it', NO_HOMES)
    assert out and 'zqpx' not in '\n'.join(out)


@pytest.mark.xfail(strict=True, reason='reviewer.prompt scrubs the agent claim with the registered '
                   'homes only, so a generic profile path in the claim is kept')
def test_the_review_prompt_scrubs_a_generic_profile_path_in_the_claim(monkeypatch):
    task = SimpleNamespace(id='T1', key='t1', title='x', state='DONE', objective='o', acceptance=[])
    ex = SimpleNamespace(summary='ran in ' + HOME, attempt=1)
    found = {entities.Task: [task], entities.Execution: [ex]}

    def where(conn, cls, **eq):
        return [SimpleNamespace(entity=x) for x in found.get(cls, [])]

    monkeypatch.setattr(reviewer.rows, 'where', where)
    monkeypatch.setattr(reviewer, 'active_plan', lambda conn, mid: SimpleNamespace(
        entity=SimpleNamespace(id='P1', plan_version=1)))
    mission = SimpleNamespace(id='M1', objective='goal', desired_outcome=None, requirements=[],
                              constraints=[], success_criteria=[], integration_head=None,
                              integration_base=None)
    text = reviewer.prompt(None, mission, None, NO_HOMES)
    assert 'CLAIM by the agent' in text and 'zqpx' not in text
