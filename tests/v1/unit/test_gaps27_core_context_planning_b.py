"""T-2001 probes: edge behaviour of archeus/core/context/assemble.py and
archeus/core/planning/validate.py that test_gaps_core_context_assemble.py,
test_gaps14/16/21/26 context files, test_gaps_core_planning_validate.py,
test_gaps23_validate_a.py and test_gaps27_core_sessions_context_a.py do not already pin.

Strict xfails name a source defect at file:line; each one asserts the premise the defect
breaks, so it starts passing when the defect is fixed. Fake rows and pure functions only:
no database, no clock, no process, no socket.
"""

import pytest

from archeus.core.context import assemble as A
from archeus.core.planning import validate as V


def _gathered():
    return {'workspace_id': 'w', 'project_id': None, 'query': '', 'as_of_seq': 0,
            'as_of_at': None, 'candidates': [], 'excluded': [], 'missing_information': []}


def _task(key, **kw):
    return dict({'key': key, 'title': 'T ' + key, 'kind': 'code_change', 'objective': 'do ' + key,
                 'expected_output': 'x', 'depends_on': (), 'estimate': 1,
                 'acceptance': [{'text': 'tests pass', 'check': 'automatic'}]}, **kw)


@pytest.mark.xfail(strict=True, reason="archeus/core/context/assemble.py:502 levels=None "
                   "raises TypeError from set(levels), not the ValueError refusal "
                   "limit_tokens gets on the next line")
def test_assemble_refuses_non_iterable_levels_with_the_value_error_it_gives_other_bad_input():
    with pytest.raises(ValueError, match='levels are'):
        A.assemble(None, 'project', 'pid', levels=None)


@pytest.mark.xfail(strict=True, reason="archeus/core/context/assemble.py:504 accepts any int "
                   ">= 1, and select at assemble.py:396 then overflows in "
                   "int(limit_tokens * share) for a budget above about 1e308: OverflowError, "
                   "after the reads")
def test_assemble_refuses_a_budget_too_large_to_split_across_levels(monkeypatch):
    monkeypatch.setattr(A, 'gather', lambda conn, kind, sid, homes=None: _gathered())
    with pytest.raises(ValueError, match='limit_tokens'):
        A.assemble(None, 'project', 'pid', limit_tokens=10 ** 400)


@pytest.mark.xfail(strict=True, reason="archeus/core/planning/validate.py:186 a task that is "
                   "not an object raises AttributeError in problems() instead of being "
                   "reported as one problem sentence")
def test_problems_reports_a_task_that_is_not_an_object_instead_of_raising():
    out = V.problems(['not a task'])
    assert out and all(isinstance(p, str) for p in out)


@pytest.mark.xfail(strict=True, reason="archeus/core/planning/validate.py:220-222 an acceptance "
                   "that is null raises TypeError (iterating None) in problems() instead of "
                   "a problem sentence")
def test_problems_reports_a_null_acceptance_instead_of_raising():
    out = V.problems([_task('t1', acceptance=None)])
    assert any('acceptance' in p for p in out)


@pytest.mark.xfail(strict=True, reason="archeus/core/planning/validate.py:55-64 find_cycle "
                   "recurses once per task of a dependency chain: a 1500-task chain raises "
                   "RecursionError from problems() before the task-count problem is reported")
def test_problems_does_not_recurse_past_the_interpreter_limit_on_a_long_chain():
    n = 1500
    tasks = [_task('t%d' % i, depends_on=('t%d' % (i + 1),) if i < n - 1 else ())
             for i in range(n)]
    out = V.problems(tasks)
    assert 'a plan has at most 50 tasks' in out
