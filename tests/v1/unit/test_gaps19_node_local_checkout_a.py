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

    def __call__(self, root, args, timeout=60, max_bytes=None):
        self.calls.append(list(args))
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
        return listing if args[-1] == '--porcelain' else None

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


# T-3224 (OWNER, triage-fyq817 T-9315 #6): a refused `worktree remove` is still reported
# as removed, because the remove's answer is discarded. Would pass once the owner says a
# refused removal answers False. Recommendation: return the remove's own answer (None = False).
@pytest.mark.xfail(strict=True, reason='OWNER: a refused worktree remove answers True today; '
                   'owner decides whether it answers False')
def test_a_refused_removal_is_reported_as_not_removed(tmp_path, git):
    path = str(tmp_path / 'wt')
    git.answers['list'] = ok('worktree %s\n' % path)
    git.answers['remove'] = fail(128, 'fatal: failed to remove worktree\n')
    assert LocalNode.remove_worktree(str(tmp_path), path) is False
    assert git.subs() == ['list', 'remove']


# probe 2: local.py:1226-1227
def test_base_checkout_refuses_long_path_before_add(tmp_path, git, monkeypatch):
    monkeypatch.setattr(L, 'GIT_DIR_MAX', 10)
    path = str(tmp_path / 'parent' / 'wt')
    with pytest.raises(L.PathTooLong):
        LocalNode.base_checkout(str(tmp_path), path, 'HEAD')
    assert 'add' not in git.subs()
    assert not os.path.exists(os.path.dirname(path))


# probe 3: local.py:1226-1227 (pin of the observed order, not a defect claim)
# fyq1134 R7: base_checkout now validates the path before drop_checkout, so this order pin
# is reversed; kept as strict xfail rather than changed (see test_fyq1134_worktree_links.py)
@pytest.mark.xfail(strict=True, reason='OWNER: R7 moved check_worktree_path before drop_checkout; '
                   'recommend keeping the new order and deleting this pin')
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
