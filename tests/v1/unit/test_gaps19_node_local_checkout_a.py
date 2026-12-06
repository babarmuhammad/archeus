"""T-1626: LocalNode.remove_worktree, base_checkout and drop_checkout of archeus/node/local.py
lines 1210-1256.

Git is faked at the two module seams (_project_git and _project_git_text); nothing runs
git, and every path is under tmp_path. GIT_DIR_MAX is set per test so the length refusal
does not depend on the platform cap (220 on Windows, None elsewhere).

Probe 3 is a pin, not a defect: check_worktree_path (local.py:70-71) forbids creating
anything before the refusal, and drop_checkout only removes. Probe 1 overlaps
test_gaps_node_local_b.py:340-355 and test_pins_node_local_650_1300.py:155-177; it is
kept for the exact argv and timeout. Probe 2 has no direct pin: test_long_paths.py covers
add_worktree and mission_worktree, not base_checkout.
"""

import os
from types import SimpleNamespace

import pytest

from archeus.node import local as L
from archeus.node.local import LocalNode


class Git:
    """Stands in for _project_git: answers by the git subcommand, records every argv."""

    def __init__(self, **answers):
        self.answers = answers
        self.calls = []
        self.timeouts = []

    def __call__(self, root, args, timeout=60, max_bytes=None):
        self.calls.append(list(args))
        self.timeouts.append(timeout)
        sub = args[args.index('worktree') + 1] if 'worktree' in args else args[0]
        answer = self.answers.get(sub, ok())
        return answer(args) if callable(answer) else answer

    def subs(self):
        return [a[a.index('worktree') + 1] for a in self.calls]


def ok(stdout='', stderr=''):
    return SimpleNamespace(returncode=0, stdout=stdout, stderr=stderr)


def fail(code, stderr=''):
    return SimpleNamespace(returncode=code, stdout='', stderr=stderr)


@pytest.fixture
def git(monkeypatch):
    fake = Git()
    monkeypatch.setattr(L, '_project_git', fake)
    return fake


@pytest.fixture
def no_length_cap(monkeypatch):
    monkeypatch.setattr(L, 'GIT_DIR_MAX', None)


def texts(monkeypatch, listing):
    calls = []

    def fake(root, args, timeout=60, max_bytes=None):
        calls.append((list(args), timeout))
        return listing if args[-1] == '--porcelain' else ''

    monkeypatch.setattr(L, '_project_git_text', fake)
    return calls


# probe 1: local.py:1210-1218
def test_remove_worktree_only_when_listed(tmp_path, monkeypatch):
    path = str(tmp_path / 'wt')
    calls = texts(monkeypatch, 'worktree %s\n' % (tmp_path / 'other'))
    assert LocalNode.remove_worktree(str(tmp_path), path) is False
    assert [args for args, _ in calls] == [['worktree', 'list', '--porcelain']]

    calls = texts(monkeypatch, 'worktree %s\n' % path)
    assert LocalNode.remove_worktree(str(tmp_path), path) is True
    assert calls[1] == (['-c', 'core.longpaths=true', 'worktree', 'remove', '--force', '--',
                         path], 60)


# ── T-3224: remove_worktree must return the remove's own answer ─────────────
# Slice archeus/node/local.py:1291-1299 (remove_worktree; in this checkout the
# def sits at local.py:1319-1328). The body discarded the
# `_project_git_text(root, [*_WORKTREE, 'remove', '--force', '--', path],
# timeout=60)` result and returned `listed` alone, so a refused removal (locked
# index, dirty submodules, git missing, timeout — every one of which makes
# _project_git_text answer None) still reported True while git still listed the
# worktree. Four probes: (1) the texts fake fix in this file — the remove branch
# now answers '', what a zero-exit git actually prints, never None: the old
# `else None` lied about the very call this card pins, and
# test_remove_worktree_only_when_listed stays green on the truth because '' is
# not None; (2) test_a_refused_removal_is_reported_as_not_removed; (3)
# test_a_refused_removal_is_reported_at_the_lower_seam; (4)
# test_a_zero_exit_removal_is_reported_as_removed, the green control.


def test_a_refused_removal_is_reported_at_the_lower_seam(tmp_path, git):
    """T-3224 probe 3 of 4 (archeus/node/local.py:1291-1299): the same refusal
    one level lower — L._project_git is this file's own Git fake answering
    list=ok('worktree <path>') and remove=fail(128, ...), so the fix must read
    the answer through _project_git_text's returncode rule, not a string test.
    False is reported while subs() shows both list and remove ran."""
    path = str(tmp_path / 'wt')
    git.answers['list'] = ok('worktree %s\n' % path)
    git.answers['remove'] = fail(128, 'fatal: failed to remove worktree\n')
    assert LocalNode.remove_worktree(str(tmp_path), path) is False
    assert git.subs() == ['list', 'remove']


def test_a_zero_exit_removal_is_reported_as_removed(tmp_path, git):
    """T-3224 probe 4 of 4, the green control (archeus/node/local.py:1291-1299):
    both calls answer zero-exit — list ok('worktree <path>'), remove ok(''),
    the '' a zero-exit git prints that the fixed texts fake now returns too —
    so True is still reported, with the unchanged argv and the 60 s timeout."""
    path = str(tmp_path / 'wt')
    git.answers['list'] = ok('worktree %s\n' % path)
    git.answers['remove'] = ok('')
    assert LocalNode.remove_worktree(str(tmp_path), path) is True
    assert git.calls[-1] == ['-c', 'core.longpaths=true', 'worktree', 'remove',
                             '--force', '--', path]
    assert git.timeouts[-1] == 60


# probe 2: local.py:1226-1227
def test_base_checkout_refuses_long_path_before_add(tmp_path, git, monkeypatch):
    monkeypatch.setattr(L, 'GIT_DIR_MAX', 10)
    path = str(tmp_path / 'parent' / 'wt')
    with pytest.raises(L.PathTooLong):
        LocalNode.base_checkout(str(tmp_path), path, 'HEAD')
    assert 'add' not in git.subs()
    assert not os.path.exists(os.path.dirname(path))


# probe 3: local.py:1226-1227 (pin of the observed order, not a defect claim)
def test_base_checkout_long_path_still_runs_drop_first(tmp_path, git, monkeypatch):
    monkeypatch.setattr(L, 'GIT_DIR_MAX', 10)
    path = str(tmp_path / 'wt')
    with pytest.raises(L.PathTooLong):
        LocalNode.base_checkout(str(tmp_path), path, 'HEAD')
    assert git.calls == [['worktree', 'remove', '-f', '-f', '--', path],
                         ['worktree', 'list', '--porcelain']]


# probe 4: local.py:1228-1233
def test_base_checkout_add_failure_and_no_git_messages(tmp_path, git, no_length_cap):
    path = str(tmp_path / 'wt')
    git.answers['add'] = fail(128, 'fatal: boom\n')
    with pytest.raises(OSError) as err:
        LocalNode.base_checkout(str(tmp_path), path, 'HEAD')
    assert str(err.value) == 'git worktree add failed: fatal: boom'

    git.answers['add'] = None
    with pytest.raises(OSError) as err:
        LocalNode.base_checkout(str(tmp_path), path, 'HEAD')
    assert str(err.value) == 'git worktree add failed: no git 2.45.0 or newer ran'


# probe 5: local.py:1226 (drop result ignored; the add runs when the path still exists)
def test_base_checkout_ignores_drop_result_and_surfaces_add_error(tmp_path, git, no_length_cap):
    path = str(tmp_path / 'wt')
    os.mkdir(path)
    git.answers['add'] = fail(128, 'fatal: busy\n')
    with pytest.raises(OSError) as err:
        LocalNode.base_checkout(str(tmp_path), path, 'HEAD')
    assert str(err.value) == 'git worktree add failed: fatal: busy'
    assert git.subs() == ['remove', 'add']


# probe 6: local.py:1240-1241
def test_drop_checkout_exists_short_circuits(tmp_path, git):
    path = str(tmp_path / 'wt')
    os.mkdir(path)
    assert LocalNode.drop_checkout(str(tmp_path), path) is False
    assert git.calls == [['worktree', 'remove', '-f', '-f', '--', path]]


# probe 7: local.py:1242-1243
@pytest.mark.parametrize('answer', [None, fail(128)], ids=['no-git', 'nonzero'])
def test_drop_checkout_list_failure_is_false(tmp_path, git, answer):
    git.answers['list'] = answer
    assert LocalNode.drop_checkout(str(tmp_path), str(tmp_path / 'wt')) is False
    assert git.subs() == ['remove', 'list']


# probe 8: local.py:1244-1246
def test_drop_checkout_listed_by_realpath_is_false(tmp_path, git):
    (tmp_path / 'x').mkdir()
    path = str(tmp_path / 'wt')
    spelled = str(tmp_path / 'x' / '..' / 'wt')
    git.answers['list'] = ok('worktree %s\n' % spelled)
    assert LocalNode.drop_checkout(str(tmp_path), path) is False

    git.answers['list'] = ok('worktree %s\n' % (tmp_path / 'elsewhere'))
    assert LocalNode.drop_checkout(str(tmp_path), path) is True


# probe 9: local.py:1240 (the list runs even when the remove returns None)
def test_drop_checkout_remove_none_still_lists(tmp_path, git):
    git.answers['remove'] = None
    assert LocalNode.drop_checkout(str(tmp_path), str(tmp_path / 'wt')) is True
    assert git.subs() == ['remove', 'list']


# probe 10: local.py:1226-1228
def test_base_checkout_argv_and_parent_dir(tmp_path, git, no_length_cap):
    path = str(tmp_path / 'sub' / 'wt')
    assert LocalNode.base_checkout(str(tmp_path), path, 'HEAD') == path
    assert os.path.isdir(os.path.dirname(path))
    assert git.calls[-1] == ['worktree', 'add', '-f', '--detach', '--', path, 'HEAD']
