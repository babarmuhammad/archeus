"""T-2100 probes: edge behaviour of archeus/core/planning/planner.py, validate.py and
worker.py that test_gaps_core_planning_planner.py, test_gaps_core_planning_validate.py,
test_gaps_core_planning_worker.py, test_gaps23_planner_a.py, test_gaps23_validate_a.py,
test_planning_units.py, test_planning_overlap_paths.py and test_gaps27_core_context_planning_b.py
do not already pin.

Strict xfails name a source defect at file:line; each one asserts the premise the defect
breaks, so it starts passing when the defect is fixed. Pure functions and in-memory fakes
only: no database, no harness, no process, no Core.
"""

import contextlib
from types import SimpleNamespace

import pytest

from archeus.core.planning import planner, validate
from archeus.core.planning import worker as W

FACTS = {'r1': {'kind': 'requirement', 'origin': 'explicit', 'text': 'a flag'},
         'p1': {'kind': 'project', 'id': 'prj_x'}}


def _task(key, **kw):
    """A task as the model writes it (`id`, not `key`)."""
    return dict({'id': key, 'title': 'T ' + key, 'kind': 'code_change', 'objective': 'do ' + key,
                 'expected_output': 'x', 'boundaries': [], 'depends_on': [],
                 'action_classes': ['read'], 'serves': ['r1'],
                 'acceptance': [{'text': 'tests pass', 'check': 'automatic'}]}, **kw)


def test_resolve_gives_the_same_spec_every_time_for_the_same_answer():
    parsed = {'summary': 's', 'tasks': [
        _task('b', depends_on=['a'], refs=['p1']), _task('a', serves=['r1']),
        _task('c', serves=['r1'], inputs=[{'from_task': 'a', 'what': 'the out'}])],
        'assumptions': [{'text': 'x', 'about': 'p1'}]}
    assert planner.check(parsed, FACTS) == []
    first = planner.resolve(parsed, FACTS)
    assert all(planner.resolve(parsed, FACTS) == first for _ in range(3))


@pytest.mark.parametrize('dep', ['ghost', {'a': 1}, ['a']], ids=['label', 'object', 'list'])
def test_a_dependency_that_is_not_a_label_is_reported_and_never_raises(dep):
    tasks = [dict(_task('a'), key='a', depends_on=(dep,)),
             dict(_task('b'), key='b', depends_on=())]
    found = validate.problems(tasks)
    assert any('depends on' in p for p in found), found


@pytest.mark.xfail(strict=True, reason='planning/planner.py:240 an input may name its own task '
                   'as producer: the label is in the plan, so check passes it; a task cannot '
                   'wait on its own output, as it cannot depend on itself (planner.py:226-236)')
def test_a_task_cannot_take_an_input_from_itself():
    parsed = {'summary': 's', 'tasks': [_task('a', inputs=[{'from_task': 'a', 'what': 'own'}])]}
    assert planner.check(parsed, FACTS) != []


@pytest.mark.xfail(strict=True, reason='planning/planner.py:299-300 resolve replaces the handles '
                   'of an assumption about a world item by {kind, id} but keeps the bare handle '
                   'of a question about the same item (planner.py:263 says every handle is '
                   'replaced)')
def test_a_question_about_a_world_handle_is_resolved_like_an_assumption():
    parsed = {'summary': 's', 'tasks': [_task('a')],
              'questions': [{'question': 'which project?', 'blocking': False, 'about': 'p1'}]}
    assert planner.check(parsed, FACTS) == []
    spec, _explicit, _asked = planner.resolve(parsed, FACTS)
    assert spec['questions'] == [{'question': 'which project?',
                                  'about': {'kind': 'project', 'id': 'prj_x'}}]


@pytest.mark.xfail(strict=True, reason='planning/validate.py:188 a label is only checked for '
                   'being non-blank, so one with a newline or NUL passes; the raw label then '
                   'reaches the problem text that calls.py _end stores as the call reason '
                   '(validate.py:201, 203)')
@pytest.mark.parametrize('label', ['a\nb', 'a\x00b'], ids=['newline', 'nul'])
def test_a_label_with_a_control_character_is_refused(label):
    tasks = [dict(_task(label), key=label, depends_on=())]
    assert any('label' in p for p in validate.problems(tasks))


class _Db:
    def read(self):
        return contextlib.nullcontext(None)


@pytest.mark.xfail(strict=True, reason='planning/worker.py:106 _retry_gated plans the waiting '
               'missions in one list comprehension, so the first round that raises ends the pass '
               'and the missions after it are not planned for this event (worker.py:101-106)')
def test_one_missions_failed_round_does_not_starve_the_others_waiting_on_the_same_event(
        monkeypatch):
    state = W.PLANNING_STATES[0]
    waiting = [SimpleNamespace(entity=SimpleNamespace(id=mid, state=state,
                                                      planning_blocked={'kind': 'call'}))
               for mid in ('m1', 'm2')]
    monkeypatch.setattr(W.rows, 'where', lambda conn, kind, **kw: waiting)
    planned = []

    def plan(mission_id, round_seq, why):
        planned.append(mission_id)
        if mission_id == 'm1':
            raise RuntimeError('boom')
        return 'plan:1'

    p = W.Planner(_Db(), actor=None, calls=None, planning=None)
    p.plan = plan
    event = SimpleNamespace(type='provider_terms.decided', seq=7,
                            subject=SimpleNamespace(id=None), payload=None)
    p._handle(event)
    assert planned == ['m1', 'm2']
