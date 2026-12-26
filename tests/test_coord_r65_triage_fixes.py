"""Coordinator fix from triage-qwen-r65-1340: iex run through an assignment (T-2683 F4)."""

import pytest

from archeus.core.application import executions


@pytest.mark.parametrize('command', [
    '$x = iex $env:EVIL',
    '$x = Invoke-Expression $c',
    'echo a; $r = iex ($c)',
])
def test_iex_through_an_assignment_is_destructive(command):
    assert executions._recursive_delete('Bash', {'command': command}) is not None


@pytest.mark.parametrize('command', [
    '$x = iex "Get-Date"',
    'git log --format=iex',
    '$a = 1',
])
def test_an_assigned_literal_or_an_iex_argument_is_not_destructive(command):
    assert executions._recursive_delete('Bash', {'command': command}) is None
