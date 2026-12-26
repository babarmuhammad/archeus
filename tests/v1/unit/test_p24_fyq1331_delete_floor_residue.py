"""P24 fyq1331 (triage-qwen-r64-1310 T-2658 F4 second, T-2662 F4 is in 1310; r64-1310 F4, F6; r64-1311
F3, F4, F7). Delete-floor residue: a wrapper word leaks past its command, a quoted path splits, a computed
call after a quote or a dot-source is missed, an attached -e value hides the git clean dry-run check, a
switch from another command field over-denies, and nested argv items are dropped."""

import pytest

from archeus.core.application import executions as X


def _destructive(tool_input, tool='Bash'):
    return X._recursive_delete(tool, tool_input) is not None


@pytest.mark.parametrize('command', [
    'cp -r src/time out/del',
    'cp -r "my del" out',
    'cp -r src/del build/',
    'git rm -r --cached x',
    '. "C:\\x\\build.ps1"',
    '. ./build.ps1',
    '& git status',
    '& "C:\\Program Files\\Git\\bin\\git.exe" log',
    "iex 'Get-Date'",
    'git clean -fd -n',
    'git clean -fd --dry-run',
    'echo "x & (1)"',
])
def test_controls_stay_not_destructive(command):
    assert not _destructive({'command': command})


@pytest.mark.parametrize('command', [
    'time rm -r -f x',
    'nice -n 5 rm -rf build',
    'cp -r "my del" out && rm -rf x',
])
def test_a_wrapper_or_quoted_path_does_not_hide_the_real_delete(command):
    assert _destructive({'command': command})


@pytest.mark.parametrize('command', [
    '& "$env:RM" x',
    '$r = & "$env:RM" x',
    '. "$env:RM" x',
    '. $profile x',
])
def test_a_computed_program_after_a_quote_or_dot_source_is_destructive(command):
    assert _destructive({'command': command})


@pytest.mark.parametrize('command', [
    'git clean -fd -enode',
    'git clean -fdenode',
    'git clean -f -d -enode_modules',
])
def test_an_attached_exclude_value_does_not_count_as_dry_run(command):
    assert _destructive({'command': command})


def test_a_switch_after_the_path_in_another_field_is_destructive():
    # coordinator review: a field that does not open with a switch can still hold rm's switches
    assert _destructive({'command': 'rm', 'args': 'build -rf'})
    assert _destructive({'command': 'rm notes.txt', 'script': 'grep -r TODO .'})


def test_a_command_split_across_fields_with_its_switch_is_destructive():
    assert _destructive({'command': 'rm', 'script': '-rf build'})


def test_nested_argv_items_are_judged():
    assert _destructive({'command': 'rm', 'args': [['-r', '-f'], 'build']})


def test_an_oversize_nested_argv_is_destructive():
    assert _destructive({'command': 'echo', 'args': [['x' * (64 * 1024 + 1)]]})
