"""cmd drops an unquoted `^` before it reads a word, so the delete floor drops it too."""

import pytest

from archeus.core.application import executions as X


def _judged(tool_input):
    return X._recursive_delete('Bash', tool_input)


@pytest.mark.parametrize('command', [
    '^del /s x', 'd^el /s /q x', 'cmd /c ^rd /s /q build', 'cmd /c "^rd /s /q build"',
    'rd^ .\\build /s', 'rd /^s /q build', 'rd ^\r\n/s /q build', 'rd ^\n/s build',
    'echo ^" & ^rd /s x ^"', 'rob^ocopy a b /mir', 'git cl^ean -fd'])
def test_a_caret_does_not_hide_a_recursive_delete(command):
    got = _judged({'command': command})
    assert got is not None
    assert got.argv == X._stored_command(command, 'Bash')       # the approval names what was asked


def test_a_caret_does_not_hide_one_split_across_fields():
    assert _judged({'command': '^rd', 'script': '/s build'}) is not None
    assert _judged({'command': 'rd', 'script': '/^s build'}) is not None


@pytest.mark.parametrize('command', [
    'grep -r "^rm" src', "grep -r '^del' src", 'git log HEAD^', 'git diff HEAD^ -- src/del',
    'echo a^&b', "Select-String -Pattern '^rd' -Path x"])
def test_a_caret_elsewhere_is_no_delete(command):
    assert _judged({'command': command}) is None
