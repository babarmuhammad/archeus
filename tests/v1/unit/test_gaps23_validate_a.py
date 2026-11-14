"""T-1720: branches of `archeus/core/planning/validate.py` that the existing units leave
open: a lone self-dependency is one problem and not also a cycle, an empty or root glob
overlaps everything, `serialise` of no task and of one task adds no edge, and the digest
sees who last edited a plan.

One strict xfail: `problems` accepts an acceptance criterion whose `check` is not
automatic|human and one with keys beyond text and check. `entities.Task` refuses both
(entities.py:978), and `application/work.py:169` runs `problems` before building the
rows, so such a plan passes validation and then raises instead of being retried as
invalid output. The test asserts the entity refusal first, so the xfail is on the
validator half only.
"""

from dataclasses import replace

import pytest

from archeus.core.domain import entities
from archeus.core.planning import validate

PLAN_ID = 'pln_01J0000000000000000000000A'
MISSION_ID = 'msn_01J0000000000000000000000A'
OK = [{'text': 'works', 'check': 'automatic'}]


def t(key, **kw):
    return dict({'key': key, 'title': 'T %s' % key, 'objective': 'do %s' % key,
                 'kind': 'code_change', 'depends_on': (), 'action_classes': ('write_repo',),
                 'acceptance': OK}, **kw)


def plan(**kw):
    return entities.Plan(**dict({'id': PLAN_ID, 'mission_id': MISSION_ID, 'summary': 's',
                                 'estimated_cost': 'low', 'digest': 'a' * 64}, **kw))


def task(key, **kw):
    return entities.Task(**dict({'id': 'tsk_01J0000000000000000000000A',
                                 'plan_id': PLAN_ID, 'mission_id': MISSION_ID, 'key': key,
                                 'title': 'T %s' % key, 'kind': 'code_change',
                                 'objective': 'do %s' % key, 'acceptance': tuple(OK)}, **kw))


def test_a_self_dependency_alone_is_reported_once_and_not_as_a_cycle():
    """validate.py:197 reports `depends on itself`; the cycle check at 223 is skipped
    because that message contains 'depends on'. Dropping the skip would add a second,
    misleading `cycle: a -> a` line to the same refusal."""
    assert validate.problems([t('a', depends_on=('a',))]) == ['task a depends on itself']


@pytest.mark.parametrize('a', ['', '/', './'], ids=['empty', 'slash', 'dot-slash'])
def test_an_empty_or_root_glob_may_overlap_any_path(a):
    """`overlap` returns True when either side normalises to '' (validate.py:113-114): an
    empty or root glob names the whole tree. Only the bare `.` is pinned by
    test_planning_overlap_paths.py, so the other spellings are checked here in both
    orders."""
    assert validate.overlap(a, 'src/a.py') is True
    assert validate.overlap('src/a.py', a) is True


def test_serialise_of_no_task_and_of_one_task_adds_no_edge():
    """`serialise([])` returns two empty lists, and a single task comes back unchanged with
    no added dependency: there is no earlier task to clash with, so no D8 edge may
    appear."""
    assert validate.serialise([]) == ([], [])
    tasks = [t('a', touches=('src/a.py',))]
    out, added = validate.serialise(tasks)
    assert out == [dict(tasks[0], depends_on=())]
    assert added == []


def test_the_digest_sees_who_last_edited_the_plan():
    """`edited_by` is not in `_PLAN_SKIP` and is only dropped when it is None
    (validate.py:257-258). A plan edited by someone else is a different version, so the
    stored digest must no longer match it."""
    p, t1 = plan(), task('t1')
    base = validate.digest(p, [t1])
    assert validate.digest(replace(p, edited_by='prn_01J00000000000000000000ZZZ'), [t1]) != base


@pytest.mark.parametrize('acceptance', [
    pytest.param([{'text': 'works', 'check': 'telepathy'}], id='unknown-check',
                 marks=pytest.mark.xfail(
                     strict=True,
                     reason='validate.py:217-222 accepts any check value; '
                            'entities.py:978 requires automatic|human')),
    pytest.param([{'text': 'works', 'check': 'automatic', 'origin': 'user'}], id='extra-key',
                 marks=pytest.mark.xfail(
                     strict=True,
                     reason='validate.py:217-222 accepts extra keys; '
                            'entities.py:976 requires exactly {text, check}')),
])
def test_an_acceptance_criterion_the_task_entity_refuses_is_refused_here(acceptance):
    """Premise, checked first: the entity raises on this criterion, so a plan of it can
    never become a row. The validator must then refuse it too, so that work.py raises
    the 'the plan is not valid' message with the rest of the plan's defects, and the
    planner retries it as invalid output."""
    with pytest.raises(ValueError):
        task('a', acceptance=tuple(acceptance))
    assert validate.problems([t('a', acceptance=acceptance)]) != []
