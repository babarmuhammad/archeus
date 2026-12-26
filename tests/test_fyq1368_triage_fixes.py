"""Fixes from triage-qwen-r65-1340 (F3 call operator and look-alike gate) and triage-qwen-r64-1311 (F5)."""

import pytest

from archeus.core import redact
from archeus.core.application import executions


@pytest.mark.parametrize('command', [
    'echo --x=&$HOME',
    'echo key=&(x)',
    'git log --format=&$y',
])
def test_an_equals_sign_inside_an_argument_is_not_a_call_operator(command):
    assert executions._recursive_delete('Bash', {'command': command}) is None


@pytest.mark.parametrize('command', [
    '$x=&$c x -r',
    '$h[k] = & $c x -r',
    '$a = "x", $b = & $c x -r',
    '@{k=& $c x -r}',
    '$x += & $c x -r',
    '$a = $b = & $c x -r',
])
def test_an_assignment_or_hashtable_key_still_runs_a_computed_program(command):
    assert executions._recursive_delete('Bash', {'command': command}) is not None


def test_full_width_key_word_on_a_wrapped_line_is_masked():
    assert redact.redact('ＰＡＳＳＷＯＲＤ=\nhunter2\n') == (
        'ＰＡＳＳＷＯＲＤ=\n[redacted]\n')


def test_wrapped_value_that_contains_a_digit_is_masked_whole_by_design():
    assert redact.redact('password=\nregion=$7\n') == 'password=\n[redacted]\n'


@pytest.mark.parametrize('command', [
    '$log += iex (gc evil)',
    '$x -= iex $c',
    '$x ??= iex $c',
    '$a = $b = iex (gc evil)',
    '${x} = iex (gc evil)',
    '${env:X} = iex $c',
])
def test_iex_through_a_compound_chained_or_braced_assignment_is_destructive(command):
    assert executions._recursive_delete('Bash', {'command': command}) is not None


@pytest.mark.xfail(strict=True, reason='OWNER: a quoted assigned string is judged as a bash -c command '
                   '(_judge_command quoted recursion, executions.py ~1276); over-deny on base too. '
                   'Recommend: skip the recursion when the quote opens an assigned value.')
def test_a_quoted_assigned_string_that_starts_with_iex_is_not_destructive():
    assert executions._recursive_delete('Bash', {'command': '$x = "iex hello"'}) is None


@pytest.mark.parametrize('cmd', ['[object]$result = & $c', '[string[]]$r = & ($c)', '$a[0] = & $c', '$x.Prop = & $c', '$x -= & $c'])
def test_a_typed_or_indexed_assignment_before_a_call_is_a_computed_program(cmd):
    # Codex delta35: the assignment filter must fail closed on forms it does not list
    assert executions._computed_program(cmd) == '&'
