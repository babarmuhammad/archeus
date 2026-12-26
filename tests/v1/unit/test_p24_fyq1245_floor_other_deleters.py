"""P24 fyq1245 (owner Q84, fyq1200 F3-F5): the recursive-delete floor also names find -delete, git clean
with -f and -d, robocopy /MIR or /PURGE, rimraf and shutil.rmtree; and a command that names a delete
program with a splat, a variable as program or switch, or iex / Invoke-Expression is destructive even
with no recurse switch visible."""

import pytest

from archeus.core.application import executions as X

OTHER_DELETES = [
    'find . -delete', 'find . -depth -name x -delete', 'find -delete',
    'git clean -fd', 'git clean -fdx', 'git clean -df', 'git clean -f -d', 'git clean -x -d -f',
    'git clean --force -d',
    'robocopy C:\\empty C:\\target /MIR', 'robocopy C:\\empty C:\\target /PURGE',
    'npx rimraf build', 'rimraf build',
    'python -c "import shutil; shutil.rmtree(\'x\')"',
    'python -c "from shutil import rmtree; rmtree(\'x\')"',
]
SPLAT_AND_INDIRECT = [
    "$p=@{Recurse=$true}; Remove-Item x @p",
    'Remove-Item x @{Recurse=$true}',
    'Remove-Item x @p',
    "$d='rm'; & $d x",
    "$d='Remove-Item'; & $d x",
    "$cmd='rm'; . $cmd x",
    "Remove-Item x -$flag",
    "Remove-Item x; Invoke-Expression 'y'",
    'Remove-Item x; iex $y',
]
CONTROLS = [
    'git clean -n', 'git clean -fn', 'git clean -nd', 'git clean -x',
    'find . -name x', 'find . -print', 'find . -exec ls {} ;',
    'robocopy C:\\a C:\\b', 'robocopy C:\\a C:\\b /E',
    'Remove-Item $path', 'Remove-Item x', 'Remove-Item x -Recurse:$false',
    'rm file', 'cat $x', '$x = 1; Write-Host $x', 'python -c "print(1)"', 'git status',
]


@pytest.mark.parametrize('command', OTHER_DELETES)
def test_a_recursive_deleter_outside_the_old_set_is_destructive(command):
    assert X._recursive_delete('Bash', {'command': command}) is not None


@pytest.mark.parametrize('command', SPLAT_AND_INDIRECT)
def test_a_delete_program_with_splat_variable_or_iex_is_destructive(command):
    assert X._recursive_delete('powershell', {'command': command}) is not None


@pytest.mark.parametrize('command', CONTROLS)
def test_a_control_command_stays_allowed(command):
    assert X._recursive_delete('Bash', {'command': command}) is None
