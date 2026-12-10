"""P24 fyq1315 (triage-qwen-r64-1310 T-2658 F1, F3; T-2662 F1, F2; triage-qwen-r64-1311 T-2670 F1, F2,
F5; T-2674 F1). Bypasses of the delete floor: a path-named deleter after a leading program word, a
`sudo -u git` that is not git's own rm, a literal iex/Invoke-Expression argument naming a path-named
deleter, a `&` that is not at a command position, a deleter split across command fields, git clean with
long flags, and a `;` inside a quoted argument of a .NET or node recursive call."""

import pytest

from archeus.core.application import executions as X


def _destructive(tool_input, tool='Bash'):
    return X._recursive_delete(tool, tool_input) is not None


@pytest.mark.parametrize('command', [
    'docker run alpine /bin/rm -r -f /w',
    'env X=1 /usr/bin/rm -r -f /w',
    r'docker run alpine C:\tools\rm.exe -r -f /w',
])
def test_a_path_named_deleter_after_a_leading_word_is_destructive(command):
    assert _destructive({'command': command})


@pytest.mark.parametrize('command', ['cp -r src/del build/', 'git rm -r --cached x'])
def test_a_relative_path_or_git_subcommand_named_del_is_not_a_program(command):
    assert not _destructive({'command': command})


def test_sudo_as_user_git_does_not_exempt_a_following_rm():
    assert _destructive({'command': 'sudo -u git rm -r -f /w'})


@pytest.mark.parametrize('command', ['git rm -r --cached x', 'sudo git rm -r --cached x'])
def test_git_as_the_program_still_exempts_its_rm_subcommand(command):
    assert not _destructive({'command': command})


@pytest.mark.parametrize('command', [
    r'iex "C:\tools\rm.exe -r -f /proj"',
    r"Invoke-Expression 'C:\tools\rm.exe -r -f /proj'",
])
def test_a_literal_run_argument_naming_a_path_deleter_is_destructive(command):
    assert _destructive({'command': command})


@pytest.mark.parametrize('command', ["iex 'Get-Date'", "iex 'Remove-Item x'"])
def test_a_literal_run_argument_without_a_deleter_or_with_a_bare_delete_word_keeps_its_verdict(command):
    assert _destructive({'command': command}) is (command == "iex 'Remove-Item x'")


def test_an_ampersand_inside_an_argument_is_not_a_call_operator():
    assert not _destructive({'command': 'python -c "print(m & (1 << 3))"'})


@pytest.mark.parametrize('command', ['& ($cmd) x', 'ls; & ($cmd) x', 'git status && & ($cmd) x',
                                     'echo ok\n& $cmd x'])
def test_a_call_operator_at_a_command_position_is_destructive(command):
    assert _destructive({'command': command})


@pytest.mark.parametrize('tool_input', [
    {'command': 'find .', 'script': '-delete'},
    {'command': 'robocopy src dst', 'script': '/MIR'},
    {'command': 'git clean', 'script': '-fd'},
    {'command': 'echo built', 'args': '/usr/bin/rm -r -f build'},
])
def test_a_deleter_split_across_command_fields_or_argv_is_destructive(tool_input):
    assert _destructive(tool_input)


def test_git_clean_with_long_force_and_directory_flags_is_destructive():
    assert _destructive({'command': 'git clean --force --directory'})


def test_git_clean_long_dry_run_with_directory_is_not_destructive():
    assert not _destructive({'command': 'git clean --dry-run --directory --force'})


def test_a_semicolon_inside_a_quoted_path_does_not_end_a_recursive_call():
    assert _destructive({'command': "node -e \"fs.rmSync('a;b',{recursive:true})\""})


def test_a_dotnet_recursive_delete_with_a_semicolon_in_a_quoted_path_is_destructive():
    assert _destructive({'command': "[Directory]::Delete('C:\\a;b', $true)"}, tool='PowerShell')


def test_a_recursive_flag_after_a_real_semicolon_is_not_in_the_call():
    assert not _destructive({'command': "node -e \"fs.rmSync('a'); x('recursive: true')\""})


def test_a_computed_call_after_an_assignment_is_destructive():
    # Codex delta18 #1: `=` before `&` is a command position too
    assert _destructive({'command': "$result = & ('r'+'m') -Recurse target"})
