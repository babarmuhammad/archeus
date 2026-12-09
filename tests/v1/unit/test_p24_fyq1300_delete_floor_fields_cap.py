"""P24 fyq1300 (triage-qwen-r62-a rows 5, 6, 7, 10): the delete floor reads -f only as a prefix of
-Force, judges git clean by its own flags and dry-run switch, judges each command field on its own
(an argv in `args` rides with each field), and treats an input over 64 KiB as destructive."""

import pytest

from archeus.core.application import executions as X

TOOL = 'Monitor'
CAP = 64 * 1024


def _destructive(tool_input):
    return X._recursive_delete(TOOL, tool_input) is not None


@pytest.mark.parametrize('command', [
    'Remove-Item -Force x', 'Remove-Item -f x', 'Remove-Item -fo x', 'Remove-Item -forc x',
    'ri -FORCE x', 'Remove-Item -Force:$true x'])
def test_a_force_prefix_is_destructive(command):
    assert _destructive({'command': command})


@pytest.mark.parametrize('command', [
    'Remove-Item -Filter *.tmp x', 'Remove-Item -Force:$false x', 'Remove-Item -f:$false x'])
def test_filter_and_force_set_false_are_not_force(command):
    assert not _destructive({'command': command})


@pytest.mark.parametrize('command', [
    'git clean -n -d -f', 'git clean --dry-run -fd', 'git clean -nfd', 'git -C repo clean -n -d -f'])
def test_a_git_clean_dry_run_is_not_destructive(command):
    assert not _destructive({'command': command})


@pytest.mark.parametrize('command', [
    'git clean -fd', 'git -C repo clean -fdx', 'git clean -n -d -f; git clean -fd',
    'git clean -fd -- -n', 'git clean -fd -e -n'])
def test_a_git_clean_with_force_and_directories_is_destructive(command):
    assert _destructive({'command': command})


def test_a_delete_word_does_not_borrow_a_switch_from_another_field():
    assert not _destructive({'command': 'echo del', 'script': 'cp -r src dst'})


@pytest.mark.parametrize('tool_input', [
    {'command': 'echo del', 'script': 'rm -rf build'},
    {'command': 'rm', 'args': ['-rf', 'build']},
    {'command': 'rm', 'args': '-rf build'},
])
def test_a_delete_with_its_switch_in_another_field_or_argv_is_destructive(tool_input):
    assert _destructive(tool_input)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: per-field judging lets a command split across two scalar fields through '
    '(command rm, script -rf build) where the joined text was denied. Owner: judge the joined '
    'text for switches, or accept per-field judging. Recommendation: accept, real tool inputs carry one command field.'))
def test_owner_a_command_split_across_scalar_fields_is_destructive():
    assert _destructive({'command': 'rm', 'script': '-rf build'})


def test_an_input_over_the_cap_is_destructive():
    assert _destructive({'command': 'echo ' + 'a' * CAP})


def test_an_input_at_the_cap_is_judged_by_its_text():
    assert not _destructive({'command': 'echo ' + 'a' * (CAP - 5)})
