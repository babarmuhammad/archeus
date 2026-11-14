"""T-1692: fail-closed probes for command_allowlist.classify that no existing test pins.

Covered, not repeated here: unquoted and quoted metacharacters, quoted program and
option words, .exe/.cmd suffixes, path prefixes, Windows device names, traversal and
absolute paths, the budget boundary, evidence shape and the search/optional operand
grammar. Only the decision function runs; nothing is executed.
"""

import pytest

from archeus.core.execution.command_allowlist import Allowed, Held, Reason, TrustedContext, classify

GIT = TrustedContext(posix_shell=True, programs=frozenset({'git', 'ls', 'cat', 'head'}),
                     git_profile=True)


def test_tab_inside_a_quoted_operand_holds_as_operand():
    assert classify('cat "a\tb"') == Held(Reason.OPERAND)
    assert classify("cat 'a\tb'") == Held(Reason.OPERAND)


@pytest.mark.parametrize('command', ['cat "a\nb"', 'cat "a\rb"', 'ls "x\n"'])
def test_line_breaks_inside_quotes_hold_as_character(command):
    assert classify(command, GIT) == Held(Reason.CHARACTER)


@pytest.mark.parametrize('command', ['cat ""', 'ls -l ""', 'head -n 20 ""',
                                     'git --no-pager status ""'])
def test_empty_quoted_operand_at_the_end_is_a_quoting_error(command):
    assert classify(command, GIT) == Held(Reason.QUOTING)


def test_tab_separates_words_on_a_git_row():
    assert classify('git\t--no-pager\tstatus', GIT) == Allowed('A08', 'read')
