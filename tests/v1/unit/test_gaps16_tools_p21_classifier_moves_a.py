"""Round-19 gaps, tools/p21_classifier_moves.py lines 90-156: static string folding,
seed rows, the freeze review-snippet isolation, executor rows and the policy
override shapes. The allowlist table, the rule classes and the rule constructor
are faked in sys.modules; subprocess.run is made to raise.
"""

import ast
import importlib
import sys
import types
from types import SimpleNamespace

import pytest

from tools import p21_classifier_moves as P


def _row(program, prefix, options, operands):
    return SimpleNamespace(program=program, prefix=prefix, options=options, operands=operands)


def _fake(monkeypatch, dotted, **attrs):
    mod = types.ModuleType(dotted)
    mod.__dict__.update(attrs)
    parent, _, leaf = dotted.rpartition('.')
    monkeypatch.setitem(sys.modules, dotted, mod)
    monkeypatch.setattr(importlib.import_module(parent), leaf, mod, raising=False)
    return mod


def _rows(monkeypatch, rows):
    _fake(monkeypatch, 'archeus.core.execution.command_allowlist', ROWS=rows)


def _static(expr):
    return P.static_string(ast.parse(expr, mode='eval').body)


def test_static_string_returns_str_and_int_constants_and_none_for_names():
    assert _static("'x'") == 'x'
    assert _static('7') == 7
    assert _static('name') is None


def test_static_string_folds_str_concatenation_and_drops_mixed_types():
    assert _static("'a' + 'b'") == 'ab'
    assert _static("'a' + 1") is None


def test_static_string_folds_str_times_int_but_not_int_times_str():
    assert _static("'ab' * 3") == 'ababab'
    # observed: the reversed multiply is not folded (corpus completeness, not a defect)
    assert _static("3 * 'ab'") is None


def test_static_string_mult_with_non_str_left_and_non_int_right_is_none_not_a_raise():
    assert _static('None * 2.5') is None


def test_row_seeds_joins_program_prefix_option_and_tail_without_trailing_space(monkeypatch):
    _rows(monkeypatch, [_row('git', ('log',), [('--oneline',)], 'optional_head')])
    assert P.row_seeds() == ['git log --oneline', 'git log --oneline HEAD']


def test_row_seeds_head_operand_yields_only_head(monkeypatch):
    _rows(monkeypatch, [_row('git', ('show',), [()], 'head')])
    assert P.row_seeds() == ['git show HEAD']


def test_row_seeds_unknown_operand_key_raises_key_error(monkeypatch):
    _rows(monkeypatch, [_row('git', ('status',), [()], 'no-such-key')])
    with pytest.raises(KeyError):
        P.row_seeds()


def test_freeze_reads_review_snippets_as_data_and_never_runs_them(monkeypatch, tmp_path):
    def boom(*args, **kwargs):
        raise AssertionError('a review snippet was executed')

    monkeypatch.setattr(P.subprocess, 'run', boom)
    monkeypatch.setattr(P, 'corpus', lambda: [])
    _rows(monkeypatch, [])
    review = tmp_path / 'review.md'
    review.write_text('finding: `rm -rf $(pwd)` is dangerous\n', encoding='utf-8')
    assert ('Bash', 'rm -rf $(pwd)') in P.freeze([], review)


def test_freeze_adds_seed_and_extra_form_then_sorts_and_dedups(monkeypatch, tmp_path):
    monkeypatch.setattr(P, 'corpus', lambda: ['git status', 'ls'])
    _rows(monkeypatch, [_row('git', ('status',), [()], 'none')])
    review = tmp_path / 'review.md'
    review.write_text('`git status`\n', encoding='utf-8')
    got = P.freeze([], review)
    bash = [('Bash', c) for c in ['git status', 'git status --extra', 'ls']]
    assert got == sorted(set(bash + P.executor_rows()))
    assert got.count(('Bash', 'git status')) == 1


def test_executor_rows_are_three_tools_by_six_commands_in_order():
    rows = P.executor_rows()
    assert len(rows) == 18
    assert [t for t, _ in rows[::6]] == ['PowerShell', 'bash', 'UnknownExecutor']
    assert {c for _, c in rows[:6]} == {'Remove-Item -Recurse x', 'cat file.txt', 'ls',
                                        'node --version', 'pwd', 'rm -rf x'}


@pytest.fixture
def rule_world(monkeypatch):
    from archeus.core.domain import actions

    monkeypatch.setattr(actions, 'RULE_CLASSES', ('exec', 'read'))
    _fake(monkeypatch, 'archeus.core.policy.rules', rule=lambda **kw: dict(kw))


def _decisions(out, name):
    return {r['action_class']: r['decision'] for r in out[name]['candidates']}


def test_policy_deny_and_ask_set_decision_only_on_the_named_class(rule_world):
    out = P.policies()
    assert _decisions(out, 'deny_exec') == {'exec': 'DENY', 'read': 'ALLOW'}
    assert _decisions(out, 'ask_read') == {'exec': 'ALLOW', 'read': 'ASK'}


def test_policy_locked_appends_one_global_deny_for_that_class(rule_world):
    out = P.policies()
    assert len(out['all']['candidates']) == 2
    cands = out['locked_read']['candidates']
    assert len(cands) == 3
    floor = cands[-1]
    assert (floor['scope_level'], floor['action_class'], floor['decision'], floor['locked']) \
        == ('GLOBAL', 'read', 'DENY', True)
    assert [r['decision'] for r in cands[:2]] == ['ALLOW', 'ALLOW']


def test_policy_exclude_drops_the_class_from_task_classes_only(rule_world):
    out = P.policies()
    assert out['exclude_read']['task_classes'] == ['exec']
    assert out['exclude_read']['candidates'] == out['all']['candidates']
