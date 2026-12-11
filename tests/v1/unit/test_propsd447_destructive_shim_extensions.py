"""PROPOSED-447 (finding 2, HIGH, Windows, of the T-9442 review): the locked destructive floor
strips only `.exe` off a program name, so the Windows way of naming a deleter — `rm.bat`,
`rd.cmd`, `del.com`, `git.cmd clean -xdf` — walked past it. The strip is one rule (a module
`_SHIM` next to `_DELETES`, applied by `_base`) at every name site, so a shim-spelled delete
meets the same floor as the extensionless and `.exe` spellings, and nothing else does.

Judged from the string only through `X._recursive_delete(tool, {'command': text})`: no thread,
no process, no filesystem. The negative controls keep the widening honest: a wrapper program
without its recurse switch stays held, a host or an npm word that is not a deleter stays
None, and the held and single-file shapes of the p24 floor stay held.
"""

import pytest

from archeus.core.application import executions as X

# the Windows shim spellings of four deleters with a recurse switch: none of these is judged
# destructive today (the basename `rm.bat` is not in _DELETES, so the word is skipped)
SHIM_DELETES = [
    'C:\\tools\\rm.bat -rf src',
    'rd.cmd /s /q build',
    'C:\\tools\\del.com /f /s /q x',
    'rm.BAT -rf build',          # upper case: the text is lowered first, case must not save it
]

# the same program without a recurse switch: the extension fix must not turn a plain
# single-file delete into a destructive one
SHIM_SINGLE_FILE = [
    'C:\\tools\\rm.bat src',
]

# git clean named the Windows way reaches _git_clean through _other_deleter once the basename
# of `git.cmd` is `git`; -n removes nothing and must stay held (the negative control)
SHIM_GIT_CLEAN = [
    'git.cmd clean -xdf',
    'C:\\Program Files\\Git\\bin\\git.cmd clean -fdx',
]

# spellings the floor already catches: unchanged before and after the fix
CAUGHT = [
    'rm -rf build',
    'C:\\tools\\rm.exe -rf src',
    'rd /s/q build',
    'git clean -xdf',
]

# words whose tail looks like a shim extension but that are not deleters: stripping a name
# must never invent a delete, because only a basename inside _DELETES opens the floor
NOT_DELETES = [
    'curl https://example.com/x -r 0-100',
    'npm run build',
]

# the held and single-file shapes of the p24 floor (test_p24_fyq1002_destructive_floor.py:15-21)
HELD = [
    'ls -R',
    'echo --recursive',
    'git status',
    'del -Filter *.tmp x',
    'Remove-Item -Recurse:$false x',
]


@pytest.mark.parametrize('command', SHIM_DELETES)
def test_a_batch_wrapper_delete_is_a_destructive_action(command):
    action = X._recursive_delete('Bash', {'command': command})
    assert action is not None
    assert action.action_class == 'destructive'


@pytest.mark.parametrize('command', SHIM_SINGLE_FILE)
def test_a_wrapper_program_still_needs_its_recurse_switch(command):
    assert X._recursive_delete('Bash', {'command': command}) is None


@pytest.mark.parametrize('command', SHIM_GIT_CLEAN)
def test_git_clean_named_with_a_windows_extension_is_a_destructive_action(command):
    action = X._recursive_delete('Bash', {'command': command})
    assert action is not None
    assert action.action_class == 'destructive'
    # negative control in the same probe: -n removes nothing (_git_clean skips the segment)
    assert X._recursive_delete('Bash', {'command': 'git.cmd clean -nxd'}) is None


@pytest.mark.parametrize('command', CAUGHT)
def test_the_extensionless_and_exe_spellings_are_unchanged(command):
    action = X._recursive_delete('Bash', {'command': command})
    assert action is not None
    assert action.action_class == 'destructive'


@pytest.mark.parametrize('command', NOT_DELETES)
def test_a_word_that_is_not_a_deleter_keeps_its_name(command):
    assert X._recursive_delete('Bash', {'command': command}) is None


@pytest.mark.parametrize('command', HELD)
def test_the_held_and_single_file_lists_of_the_p24_floor_stay_held(command):
    assert X._recursive_delete('Bash', {'command': command}) is None
