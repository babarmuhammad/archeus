"""fyq280 (owner answer 352): the git operands of a Bash call on the non-held route.

`command()` in archeus/core/execution/canonical.py gives a git write its operands as
paths. Before this fix `git clean` carried paths=None (unknown) on the non-held route
while the held route gave its pathspecs, and `git add/checkout/restore/rm/mv` always
carried ('.',), so no operand was ever judged by the path rules.
"""

import os

import pytest

from archeus.core.execution import canonical as C


def _ctx(tmp_path):
    return {'workdir': str(tmp_path), 'cwd': str(tmp_path), 'branch': 'archeus/m/t',
            'remotes': {'origin': 'github.com'}}


def _paths(command, tmp_path):
    (actions, unclassified) = C.canonicalise('Bash', {'command': command}, _ctx(tmp_path))
    assert unclassified is False and len(actions) == 1, command
    return actions[0].paths


def _rel(paths):
    return None if paths is None else tuple(os.path.relpath(p, '.') if os.path.isabs(p) else p
                                             for p in paths)


def test_git_clean_on_the_non_held_route_names_its_pathspecs(tmp_path):
    # Same operands as the held route (`_clean_paths`): `git clean -fd src/` deletes src.
    (actions, unclassified) = C.canonicalise('Bash', {'command': 'git clean -fd src/'},
                                             _ctx(tmp_path))
    assert unclassified is False
    assert (actions[0].action_class, actions[0].target) == ('destructive', 'git clean')
    assert actions[0].paths == ('src',)


def test_git_clean_with_no_pathspec_stays_unknown_on_both_routes(tmp_path):
    # No pathspec means the whole tree goes: the path is unknown (None), as on the held route.
    (actions, _) = C.canonicalise('Bash', {'command': 'git clean -fd'}, _ctx(tmp_path))
    assert actions[0].paths is None
    assert _paths('git clean -fd', tmp_path) is None


@pytest.mark.parametrize('command,expected', (
    ('git add a.txt src/b.py', ('a.txt', 'src/b.py')),
    ('git add -- -weird.txt', ('-weird.txt',)),
    ('git rm --cached secret.env', ('secret.env',)),
    ('git mv a.txt b.txt', ('a.txt', 'b.txt')),
    ('git checkout -- .env', ('.env',)),
    ('git checkout HEAD~1 -- .env', ('.env',)),
    ('git restore --source=HEAD~1 .env', ('.env',)),
    ('git restore -s HEAD~1 -- .env', ('.env',)),
    ('git checkout -b feat', ('.',)),
))
def test_git_write_operands_are_the_paths_and_revisions_are_not(command, expected, tmp_path):
    assert _rel(_paths(command, tmp_path)) == expected


@pytest.mark.parametrize('command', (
    'git checkout main',
    'git checkout .env',
))
def test_a_bare_checkout_word_that_may_be_a_path_is_judged_as_a_path(command, tmp_path):
    # `git checkout x`: x may be a branch or a path. Both readings: x is a path for the policy.
    name = command.split()[-1]
    assert name in _rel(_paths(command, tmp_path))
