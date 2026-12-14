"""T-1617: the uncovered branches of archeus/core/execution/manager.py, the billed-model
attribution, the DECISION and last-error facts, the isolated end's facts, the
workspace containment check and the fake agent's default script (lines 1252-1294).

test_execution_units.py already pins the one-billed-model fallback for a missing served
model and the ambiguous case; test_pins_core_execution_manager.py pins the DECISION
cap, the non-string text, the error kinds and the basic unmeasured end. This file adds
the rest. Plain dicts only; the containment cases use tmp_path, and the symlink case
is skipped where symlinks need a privilege.
"""

import os

import pytest

from archeus.core.execution import manager as M


def test_billed_takes_the_only_billed_model_when_the_served_one_is_unknown():
    assert M._billed({'model': 'c'}, ['a']) == {'level': 'BILLED', 'model': 'a'}
    assert M._billed({}, ['a']) == {'level': 'BILLED', 'model': 'a'}


def test_billed_is_none_without_usage_or_when_the_served_model_is_ambiguous():
    assert M._billed(None, []) is None
    assert M._billed({'model': 'a'}, []) is None
    assert M._billed({'model': None}, ['a', 'b']) is None


def test_a_non_string_text_is_no_fact_and_sets_no_error():
    p = {'decisions': []}
    M._facts_from({'type': 'assistant', 'text': ['DECISION: x']}, p)
    M._facts_from({'type': 'assistant', 'text': None}, p)
    assert p['decisions'] == [] and 'last_error' not in p


def test_each_decision_line_is_redacted_and_capped_and_only_real_prefixes_count():
    p = {'decisions': []}
    text = 'DECISION: ' + 'x' * (M.FACT_CAP + 50) + '\n  DECISION: keep\nnot a DECISION: line'
    M._facts_from({'type': 'assistant', 'text': text}, p)
    assert [len(d) for d in p['decisions']] == [M.FACT_CAP, 4]


def test_the_decisions_list_keeps_only_the_last_thirty_as_it_grows():
    p = {'decisions': []}
    for n in range(40):
        M._facts_from({'type': 'assistant', 'text': 'DECISION: d%d' % n}, p)
    assert len(p['decisions']) == 30
    unmeasured = M._unmeasured(p)
    assert unmeasured['decisions'] == ['d%d' % n for n in range(10, 40)]
    assert unmeasured['files_changed'] == [M.UNMEASURED] and unmeasured['end_state'] is None


def test_the_last_error_wins_and_falls_back_from_text_to_error_to_kind_to_type():
    p = {}
    M._facts_from({'type': 'error', 'text': 'first'}, p)
    M._facts_from({'type': 'stderr', 'error': 'second'}, p)
    assert p['last_error'] == 'second'
    M._facts_from({'type': 'limit', 'kind': 'rate'}, p)
    assert p['last_error'] == 'rate'
    M._facts_from({'type': 'error'}, p)
    assert p['last_error'] == 'error'


def test_inside_is_false_when_the_paths_cannot_be_compared(tmp_path, monkeypatch):
    def cannot_compare(paths):
        raise ValueError("Paths don't have the same drive")

    monkeypatch.setattr(os.path, 'commonpath', cannot_compare)
    assert M._inside(os.path.join(str(tmp_path), 'sub'), str(tmp_path)) is False


def test_inside_follows_a_symlink_out_of_the_root(tmp_path):
    root, outside = tmp_path / 'root', tmp_path / 'outside'
    root.mkdir()
    outside.mkdir()
    try:
        (root / 'link').symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip('creating a symlink needs a privilege on this platform')
    assert M._inside(str(root / 'sub'), str(root)) is True
    assert M._inside(str(root / 'link' / 'f.txt'), str(root)) is False


def test_the_default_fake_script_is_one_result():
    assert M._DEFAULT == [{'emit': {'type': 'result',
                                    'summary': 'Goal: done\nDecisions taken: none\nNext steps: none'}}]
