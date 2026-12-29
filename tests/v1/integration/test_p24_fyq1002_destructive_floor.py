"""P24 fyq1002: the locked destructive floor meets every recursive or forced delete, whatever
its spelling and whichever command-shaped field carries it (findings 1 and 2 of the P24 delta
review). A deny is always acceptable; an allow or a held-as-delete slip is not, and a read
such as `ls -R` must never become a delete."""

import pytest

from archeus.core.application import executions as X
from v1.integration.test_execution import _live_with_token, _serve, x  # noqa: F401 (x is the fixture)

DELETES = ['rm -fR build', 'rm -rf build', 'rm -Rf build', 'rm -rfv build', 'rm -dir build',
           'rm --recursive --force build', 'rm --recurs build', 'rm --rec build', 'rm --r build',
           'Remove-Item -Recurse -Force build', 'Remove-Item -Recurse:$true build',
           'Remove-Item -rec build', 'ri -re build', 'rd /s/q build', 'rmdir /q/s build']
HELD = ['rm file.txt', 'rm -i file.txt', 'ls -R', 'echo --recursive', 'git status',
        'Remove-Item file.txt']
# single-file deletes whose switches contain an r but are not recursive: never a recursive delete
SINGLE_FILE = ['rm -Force x.txt', 'Remove-Item -LiteralPath x.txt', 'del -Filter *.tmp x',
               'Remove-Item -Recurse:$false x', 'Remove-Item -Confirm:$false x', 'rm -v x.txt']
TOOLS = ['Monitor', 'Workflow', 'PowerShell']
SHAPES = [
    lambda c: {'command': c},
    lambda c: {'script': c},
    lambda c: {'command': 'ls', 'script': c},
]


@pytest.mark.parametrize('spelling', DELETES)
@pytest.mark.parametrize('shape', range(len(SHAPES)))
@pytest.mark.parametrize('tool', TOOLS)
def test_every_spelling_is_a_destructive_action_in_any_field(tool, shape, spelling):
    assert X._recursive_delete(tool, SHAPES[shape](spelling)) is not None


@pytest.mark.parametrize('command', HELD + SINGLE_FILE)
@pytest.mark.parametrize('tool', TOOLS)
def test_a_non_recursive_command_is_not_a_destructive_action(tool, command):
    assert X._recursive_delete(tool, {'command': command}) is None


@pytest.mark.parametrize('spelling', DELETES)
@pytest.mark.parametrize('shape', range(len(SHAPES)))
@pytest.mark.parametrize('tool', TOOLS)
def test_a_recursive_delete_meets_the_locked_floor_through_the_hook(x, tool, shape, spelling):
    mid, e, token = _live_with_token(x)
    out = _serve(x, e, {'token': token, 'tool': tool, 'input': SHAPES[shape](spelling), 'seq': 1})
    assert out['decision'] == 'deny'


@pytest.mark.parametrize('command', HELD)
def test_a_held_command_asks_through_the_hook_and_is_not_denied(x, command):
    mid, e, token = _live_with_token(x)
    out = _serve(x, e, {'token': token, 'tool': 'Monitor', 'input': {'command': command},
                        'seq': 1})
    assert out['decision'] == 'halt'
    assert x.state(e.id).state == 'AWAITING_APPROVAL'
