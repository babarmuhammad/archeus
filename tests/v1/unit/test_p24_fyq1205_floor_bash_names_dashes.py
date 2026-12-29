"""P24 fyq1205 (owner Q75, fyq1200 F1 and F2): the recursive-delete floor judges Bash too, tool
names match case-insensitively in canonical, a delete named by path or module is still a delete,
and typographic dashes on a switch are read as hyphens."""

import pytest

from archeus.core.application import executions as X
from archeus.core.execution import canonical

CTX = {'workdir': 'C:\\work'}
BASH_DELETES = ['rm -rf build', 'rm -r build', 'rd /s /q build', 'rmdir /s /q build',
                'cmd /c rd /s /q build']
PATH_NAMED = ['rd.exe x /s', 'C:\\Windows\\System32\\rd.exe x /s', 'C:\\tools\\rm.exe x -r',
              '/usr/bin/rm x -r', "& 'C:\\tools\\rm.exe' x -r",
              'Microsoft.PowerShell.Management\\Remove-Item x -Recurse']
DASHED = ['rm x \u2013r', 'rm x \u2014r', 'rm x \u2015r', 'rm x \u2013rf']


@pytest.mark.parametrize('command', BASH_DELETES)
@pytest.mark.parametrize('tool', ['Bash', 'bash'])
def test_a_recursive_delete_through_bash_is_destructive(tool, command):
    assert X._recursive_delete(tool, {'command': command}) is not None


@pytest.mark.parametrize('tool', ['Bash', 'bash', 'BASH'])
def test_canonical_judges_a_bash_call_the_same_whatever_the_case(tool):
    actions, unclassified = canonical.canonicalise(tool, {'command': 'rd /s /q build'}, CTX)
    ref_actions, ref_unclassified = canonical.canonicalise('Bash', {'command': 'rd /s /q build'}, CTX)
    assert [a.canonical_dict() for a in actions] == [a.canonical_dict() for a in ref_actions]
    assert unclassified == ref_unclassified


@pytest.mark.parametrize('command', PATH_NAMED)
def test_a_delete_program_named_by_path_or_module_is_destructive(command):
    assert X._recursive_delete('powershell', {'command': command}) is not None


@pytest.mark.parametrize('command', DASHED)
def test_a_dash_on_a_switch_is_the_same_switch(command):
    assert X._recursive_delete('powershell', {'command': command}) is not None
