"""R52 probes for the Qwen T-2213 review of archeus/core/domain (verified on pv20-int25).

The three findings verified as real are strict xfails naming their file:line; F4 is already
fixed on this branch and is pinned as a passing test.
"""

import pytest

from archeus.core.domain import entities, ids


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


def test_qwen2213_f8_an_iterator_argv_is_refused_not_drained():
    # 16fb7b00 (9080-6): argv and paths accept only list or tuple, so an iterator
    # is refused before anything reads it; the approval digest then never depends
    # on how far a generator was consumed
    from archeus.core.domain.actions import Action
    with pytest.raises(ValueError):
        Action(action_class='exec', target='sh', argv=iter(['rm', 'f']))


def test_qwen2213_f6_a_relation_end_id_of_another_kind_is_refused():
    with pytest.raises(ValueError):
        entities.Relation(id=ids.new_id('relation'), src_kind='mission', src_id=ids.new_id('user'),
                          rel='owns', dst_kind='knowledge_item', dst_id=ids.new_id('knowledge_item'))


def test_r53_105_a_stored_relation_with_a_mixed_end_still_loads():
    token = entities.DECODED.set(True)
    try:
        r = entities.Relation(id=ids.new_id('relation'), src_kind='mission', src_id=ids.new_id('user'),
                              rel='owns', dst_kind='knowledge_item', dst_id=ids.new_id('knowledge_item'))
    finally:
        entities.DECODED.reset(token)
    assert r.src_kind == 'mission'
