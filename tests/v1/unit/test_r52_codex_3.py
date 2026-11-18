"""R52 Codex review (r52-int27b) probes: archeus/core/calls.py `_add` (usage totals) and
archeus/core/execution/canonical.py git branch classification (`_branch_writes`, `_git_actions`).

The git facts were checked against the installed git in a scratch repository: `git branch -l
<name>` lists (it does not create), `--set-upstream-to=<x>` writes the upstream, and git accepts
an unambiguous prefix of a long option. Every defect below is a strict xfail that names its
file:line. Nothing here fixes source.
"""

import os

import pytest

from archeus.core import calls as OC
from archeus.core.execution import canonical as C

WD = os.path.abspath('workspace-root')
CTX = {'workdir': WD, 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}


def classes(cmd):
    actions, _ = C.canonicalise('Bash', {'command': cmd}, CTX)
    return [a.action_class for a in actions]


def test_dash_l_with_a_name_is_a_pattern_listing_and_reads():
    assert classes('git branch -l feature') == ['read']


def test_a_bare_dash_l_lists_and_reads():
    assert classes('git branch -l') == ['read']


def test_upstream_set_with_a_space_before_its_value_is_a_write():
    assert classes('git branch --set-upstream-to origin/main') == ['write_repo']


@pytest.mark.xfail(strict=True, reason='canonical.py:961-971 _branch_writes matches --set-upstream-to '
                   'only as the exact token, so --set-upstream-to=origin/main with no branch name reads')
def test_upstream_set_with_an_equals_value_and_no_branch_name_is_a_write():
    assert classes('git branch --set-upstream-to=origin/main') == ['write_repo']


@pytest.mark.xfail(strict=True, reason='canonical.py:961-971 _branch_writes takes only exact long names, '
                   'but git takes the unambiguous prefix --set-upstream-t, which writes the upstream')
def test_an_unambiguous_prefix_of_an_upstream_flag_is_a_write():
    assert classes('git branch --set-upstream-t=origin/main') == ['write_repo']


@pytest.mark.xfail(strict=True, reason='canonical.py:932 destructive check matches --delete exactly, but '
                   'git takes the prefix --del, which deletes the branch')
def test_an_unambiguous_prefix_of_delete_is_destructive():
    assert classes('git branch --del old') == ['destructive']


@pytest.mark.xfail(strict=True, reason='calls.py:168 `if first or not have` takes a later attempt\'s figures '
                   'as the whole total when attempt 1 reported none (ADR-0048 §3 in the _add docstring: '
                   'unknown, never a part read as the whole). Owner question, not fixed')
def test_a_total_built_after_an_attempt_that_reported_no_figures_is_not_presented_as_complete():
    got = OC._add({}, {}, first=True)
    got = OC._add(got, {'tokens_in': 10, 'tokens_out': 5}, first=False)
    assert got != {'tokens_in': 10, 'tokens_out': 5}
