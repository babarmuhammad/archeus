"""P24 fyq1292 (owner answer Q115 (a)): a command that runs a computed program name is a destructive delete
on a capped call, like a literal recursive delete.

Computed: iex or Invoke-Expression whose argument is not a plain literal string with no delete word, and
the call operator & followed by ( , $( or a $variable instead of a literal program name.
"""

import pytest

from archeus.core.application import executions as X

COMPUTED = [
    "iex ('r'+'m x -r')",
    'Invoke-Expression ("Remove-" + "Item x -Recurse")',
    "& ('r'+'m') x -r",
    '& $cmd x -r',
    '& $(Get-Command rm) x',
]

NOT_COMPUTED = [
    '& git status',
    '& "C:\\Program Files\\Git\\bin\\git.exe" log',
    '& .\\build.ps1',
    "iex 'Get-Date'",
    'echo iex',
    'git log --grep iex',
]


@pytest.mark.parametrize('command', COMPUTED)
def test_a_computed_program_name_is_a_destructive_delete(command):
    action = X._recursive_delete('Bash', {'command': command})
    assert action is not None
    assert action.action_class == 'destructive'


@pytest.mark.parametrize('command', NOT_COMPUTED)
def test_a_literal_program_or_iex_as_an_argument_is_not_destructive(command):
    assert X._recursive_delete('Bash', {'command': command}) is None
