"""R52 probes for the Qwen T-2213 review of archeus/core/domain (verified on pv20-int25).

The three findings verified as real are strict xfails naming their file:line; F4 is already
fixed on this branch and is pinned as a passing test.
"""

import pytest

from archeus.core.domain import entities, ids


@pytest.mark.xfail(strict=True, reason='entities.py Task._CHOICES has no failure_class and '
                   'Task.failure_class (entities.py:1014) takes any text, so a typo decides replan or '
                   'block silently (guards.py:231 NOT_RETRYABLE). Owner question: which values may '
                   'Task.failure_class take?')
def test_qwen2213_f1_a_task_failure_class_typo_is_refused():
    with pytest.raises(ValueError):
        entities.Task(id=ids.new_id('task'), plan_id=ids.new_id('plan'),
                      mission_id=ids.new_id('mission'), key='t1', title='t', kind='research',
                      failure_class='credetial')


def test_qwen2213_f3_a_nan_execution_pressure_is_refused():
    with pytest.raises(ValueError):
        entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                           mission_id=ids.new_id('mission'), pressure=float('nan'))


def test_qwen2213_f10_a_bool_random_part_is_refused():
    with pytest.raises(TypeError):
        ids.encode(0, True)


def test_qwen2213_f4_a_naive_stamp_is_read_as_utc_on_every_host():
    """entities.py:_instant now reads through instants.instant: a naive stamp is UTC, so the
    order check of started_at and ended_at does not depend on the server's timezone."""
    from archeus.core.domain.entities import _instant
    assert _instant('2026-11-01T01:30:00') == _instant('2026-11-01T01:30:00Z')


@pytest.mark.xfail(strict=True, reason='actions.py:70-78 Action consumes an iterable argv twice: the '
                   'member check drains it, so the stored argv is () and the approval hash loses the command')
def test_qwen2213_f8_an_iterator_argv_keeps_its_members():
    from archeus.core.domain.actions import Action
    got = Action(action_class='exec', target='sh', argv=iter(['rm', 'f']))
    assert got.argv == ('rm', 'f')


@pytest.mark.xfail(strict=True, reason='entities.py:601 Relation._check checks only source_kind; a '
                   'relation whose src_id is an id of another kind is stored, and kind_of disagrees with '
                   'the row. Owner question: refuse mismatched ends of existing rows?')
def test_qwen2213_f6_a_relation_end_id_of_another_kind_is_refused():
    with pytest.raises(ValueError):
        entities.Relation(id=ids.new_id('relation'), src_kind='mission', src_id=ids.new_id('user'),
                          rel='owns', dst_kind='knowledge_item', dst_id=ids.new_id('knowledge_item'))
