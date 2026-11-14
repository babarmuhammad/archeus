"""T-1732: gap probes for archeus/core/execution/canonical.py, the branches no test pins yet.

Covered already, so not repeated here: the OS path limits and refusals, the workspace
inside and outside cases, the symlink and other-drive arms, every held option and
carrier, the glob and family tables, the pins in test_pins_core_execution_canonical.py,
the git subcommand table, and the chip host rules.

Here: one canonical form per meaning of a path, whatever its spelling; quoting that
turns one word into two paths and back; a lookalike program or host never taking the
class of its namesake; bare git with no subcommand; a fullwidth semicolon read as text.

The OS is never reached: every path is a literal under a workspace that does not exist,
and the expected answers are the same on Windows, Linux and macOS.
"""

import os

import pytest

from archeus.core.execution import canonical as C

WD = os.path.abspath('workspace-root')
CTX = {'workdir': WD, 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}


def form(tool, tool_input):
    actions, unclassified = C.canonicalise(tool, tool_input, CTX)
    return ([(a.action_class, a.target, a.paths) for a in actions], unclassified)


@pytest.mark.xfail(strict=True, reason=(
    "canonical.py:354-364 _canonicalise: a Glob reads only its path field (PATH_FIELD), "
    "so a pattern naming a path outside the workspace canonicalises to the same "
    "workspace glob as '*' (defect: two inputs with different meanings, one form)"))
def test_a_glob_pattern_naming_a_path_outside_the_workspace_is_not_the_workspace_glob():
    outside = form('Glob', {'pattern': '/etc/*'})
    assert outside != form('Glob', {'pattern': '*'})


@pytest.mark.parametrize('spelling', [
    'src/a.py', './src/a.py', 'src//a.py', 'src/./a.py', 'src/x/../a.py', 'src/a.py/'])
def test_every_spelling_of_one_workspace_file_canonicalises_to_one_target(spelling):
    assert form('Read', {'file_path': spelling}) == form('Read', {'file_path': 'src/a.py'})


@pytest.mark.parametrize('spelling', ['src', './src', 'src//', 'src/./', 'src/x/..'])
def test_every_spelling_of_one_workspace_directory_canonicalises_to_one_target(spelling):
    assert form('Glob', {'path': spelling}) == form('Glob', {'path': 'src'})


def test_quotes_that_hide_a_space_make_one_path_and_bare_words_make_two():
    one = form('Bash', {'command': 'rm "a b"'})
    two = form('Bash', {'command': 'rm a b'})
    assert one[0][0][0] == two[0][0][0] == 'write_repo'
    assert one != two
    assert form('Bash', {'command': "rm 'a'"}) == form('Bash', {'command': 'rm a'})


def test_a_program_name_spelt_with_a_lookalike_letter_is_never_rm():
    got, unclassified = form('Bash', {'command': 'rм -rf build'})
    assert got[0][0] != 'destructive'
    assert got[0][1] == 'rм'
    assert unclassified is False


def test_a_host_spelt_with_a_lookalike_letter_is_a_different_host():
    real = C.canonicalise('WebFetch', {'url': 'https://example.com/x'}, CTX)[0][0]
    fake = C.canonicalise('WebFetch', {'url': 'https://exаmple.com/x'}, CTX)[0][0]
    assert real.host == 'example.com'
    assert fake.host != real.host


@pytest.mark.parametrize('command', ['git', 'git -C', 'git --no-pager'])
def test_git_with_no_subcommand_is_one_unclassified_exec(command):
    actions, unclassified = C.canonicalise('Bash', {'command': command}, CTX)
    assert unclassified is True
    assert [a.action_class for a in actions] == ['exec']


def test_a_fullwidth_semicolon_is_text_and_never_a_second_command():
    got, unclassified = form('Bash', {'command': 'ls a；rm -rf b'})
    assert unclassified is False
    assert [cls for cls, _, _ in got] == ['read']
    assert got[0][1] == 'ls'
