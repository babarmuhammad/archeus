"""T-1731: gap probes for archeus/core/planning/planner.py, the branches no test pins yet.

Covered already, so not repeated here: the currency refusals and boundaries and the
planning-input fields (test_gaps_core_planning_planner.py), blocking, check, resolve,
coverage, handles, describe per kind, the prompt and replan text, the plan-size and
estimate bounds (test_gaps_core_planning_validate.py, test_planning_units.py), and the
schema limits core stores under.

Here: a state change that names no target still stales a package; a knowledge item
with no text is described without a stray word; a task that names no estimate is
estimated one and resolves; a mission that states no explicit requirement needs no
task to serve one; the schema refuses malformed model answers before the planner
reads them; a criterion with no origin is rendered as explicit.

The model is never called. Everything runs on the in-memory connection and the pure
functions, so nothing depends on the platform.
"""

import pytest

from archeus.core.domain import entities, shapes
from archeus.core.planning import planner
from v1.unit.test_gaps_core_planning_planner import (
    CONS, CRIT, CTX, KNO, MSN, PRJ, REQ, WS, Conn, currency, event_row, ref, world_pkg)

OK = [{'text': 'works', 'check': 'automatic'}]
FACTS_INFERRED_ONLY = {'r2': {'kind': 'requirement', 'origin': 'inferred', 'text': 'it prints'}}
FACTS = {'r1': {'kind': 'requirement', 'origin': 'explicit', 'text': 'a flag'},
         'r2': {'kind': 'requirement', 'origin': 'inferred', 'text': 'it prints'},
         'k1': {'kind': 'knowledge_item', 'id': 'kni_x', 'ktype': 'DECISION',
                'state': 'CONFIRMED'}}


@pytest.fixture(autouse=True)
def no_private_project(monkeypatch):
    # the fakes here hold no Project rows (fyq1837)
    monkeypatch.setattr('archeus.core.context.assemble._private', lambda conn: set())


def mission():
    return entities.Mission(id=MSN, workspace_id=WS, title='Ship v1',
                            objective='make the release', requirements=REQ,
                            constraints=CONS, success_criteria=CRIT, project_id=PRJ)


def pt(id_, **kw):
    return dict({'id': id_, 'title': 'T %s' % id_, 'kind': 'code_change',
                 'objective': 'do %s' % id_, 'expected_output': 'out', 'acceptance': OK}, **kw)


def test_a_cited_state_change_that_names_no_target_still_stales_the_package():
    ok, why = currency(event_row(11, 'knowledge_item.state_changed', ref('knowledge_item', KNO),
                                 payload={}))
    assert ok is False
    assert why.startswith('knowledge item %s it cites became' % KNO)
    assert why.endswith('(event 11)')


def test_a_knowledge_item_with_empty_text_is_described_without_a_stray_separator():
    conn = Conn()
    conn.put(entities.KnowledgeItem(id=KNO, workspace_id=WS, origin='explicit', type='DECISION', title='Ship it',
                                    text='', state='CONFIRMED'))
    lines, facts = planner.describe(conn, world_pkg(ref('knowledge_item', KNO)), mission())
    assert lines[-1] == '[k1] DECISION CONFIRMED: Ship it.'
    assert facts['k1']['ktype'] == 'DECISION'


def test_a_task_that_names_no_estimate_is_estimated_one_and_still_resolves():
    parsed = {'summary': 's', 'tasks': [pt('a', serves=['r1'])]}
    assert planner.check(parsed, FACTS) == []
    spec, explicit, asked = planner.resolve(parsed, FACTS)
    assert spec['tasks'][0]['estimate'] == 1
    assert spec['tasks'][0]['depends_on'] == []
    assert explicit == ['r1'] and asked == []


def test_a_plan_for_a_mission_with_no_explicit_requirement_needs_no_task_to_serve_one():
    parsed = {'summary': 's', 'tasks': [pt('a')]}
    assert planner.check(parsed, FACTS_INFERRED_ONLY) == []
    spec, explicit, _ = planner.resolve(parsed, FACTS_INFERRED_ONLY)
    assert explicit == []
    assert spec['coverage'] == [{'requirement': 'r2', 'origin': 'inferred', 'tasks': []}]


@pytest.mark.parametrize('answer', [
    {'summary': 's', 'tasks': [], 'questions': [{'question': 'which flag?'}]},
    {'summary': 's', 'tasks': [], 'missing': [{'name': 'a db', 'kind': 'bogus',
                                              'required': True}]},
    {'summary': 's', 'tasks': {'a': pt('a')}},
    {'tasks': []},
], ids=['question-without-blocking', 'missing-kind-outside-enum', 'tasks-as-object',
        'no-summary'])
def test_the_schema_refuses_a_malformed_answer_before_the_planner_reads_it(answer):
    with pytest.raises(shapes.Invalid):
        shapes.validate(answer, planner.SCHEMA)


def test_a_success_criterion_with_no_origin_is_rendered_as_explicit():
    m = entities.Mission(id=MSN, workspace_id=WS, title='Ship v1', objective='make the release',
                         requirements=REQ, constraints=CONS, project_id=PRJ,
                         success_criteria=({'text': 'it works', 'check': 'automatic'},))
    text = planner.prompt(m, [])
    assert 'Success criterion (automatic, explicit): it works' in text


def test_an_input_edge_orders_the_producer_first_and_is_emitted_as_a_dependency():
    """planner.resolve ordered and emitted only the model's own depends_on, so a
    consumer listed before its producer kept its place and was stored with no edge."""
    parsed = {'summary': 's', 'tasks': [
        pt('t2', serves=['r1'], inputs=[{'from_task': 't1', 'what': 'the build'}]),
        pt('t1', serves=['r1'])]}
    assert planner.check(parsed, FACTS) == []
    spec, _, _ = planner.resolve(parsed, FACTS)
    by_title = {t['title']: t for t in spec['tasks']}
    assert by_title['T t1']['key'] == 't1'
    assert by_title['T t2']['key'] == 't2'
    assert by_title['T t2']['depends_on'] == ['t1']
    assert by_title['T t2']['inputs'] == [{'what': 'the build', 'from_task': 't1'}]
