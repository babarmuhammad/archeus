"""fyq1176 (P24 R6): a refused worktree removal reports what it left behind.

A forced `git worktree remove` can fail partway on a locked file. remove() then
re-lists the worktrees once and names one of three states in its message.
"""

import os
import shutil

import pytest

from claude_sessions import worktrees as w

BASE = 'git refused to remove that worktree'


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def _porcelain(main, path):
    text = 'worktree %s\nHEAD %s\nbranch refs/heads/main\n\n' % (main, 'a' * 40)
    if path:
        text += 'worktree %s\nHEAD %s\ndetached\n\n' % (path, 'b' * 40)
    return text


def _fake_git(monkeypatch, main, path, listed_after, damage=(), wipe=False):
    """A git whose forced remove deletes *damage* under *path*, then fails. The
    listing names *path* before the remove and *listed_after* after it. *listed_after*
    of None makes the second listing unreadable (git answers nothing)."""
    state = {'listed': True, 'after': False}

    def run(args, cwd, **kw):
        if args[:2] == ['worktree', 'list']:
            if not state['after']:
                return _porcelain(main, path)
            if listed_after is None:
                return None
            return _porcelain(main, path if listed_after else None)
        if args[:2] == ['worktree', 'remove']:
            if wipe:
                shutil.rmtree(path)
            for name in damage:
                os.remove(os.path.join(path, name))
            state['after'] = True
            return None
        return ''                                  # `status`: a clean tree

    monkeypatch.setattr(w, '_git', run)


def _tree(tmp_path, *names):
    path = tmp_path / 'wt'
    path.mkdir()
    for name in ('.git',) + names:
        (path / name).write_text('gitdir: x\n')
    return str(path)


def test_whole_tree_still_registered_is_named_as_such(isolated_home, monkeypatch):
    path = _tree(isolated_home, 'a.txt')
    _fake_git(monkeypatch, str(isolated_home / 'repo'), path, listed_after=True)
    ok, msg = w.remove(path)
    assert ok is False
    assert msg == BASE + '; it is still registered and whole: ' + path


def test_partly_removed_registered_tree_names_folder_and_retry(isolated_home, monkeypatch):
    path = _tree(isolated_home, 'a.txt')
    _fake_git(monkeypatch, str(isolated_home / 'repo'), path, listed_after=True,
              damage=('.git',))
    ok, msg = w.remove(path)
    assert ok is False
    assert 'registered but partly removed' in msg and path in msg
    assert 'Close what holds a file' in msg and msg.endswith('then retry')


def test_gone_from_list_with_files_left_names_folder(isolated_home, monkeypatch):
    path = _tree(isolated_home, 'a.txt')
    _fake_git(monkeypatch, str(isolated_home / 'repo'), path, listed_after=False,
              damage=('.git',))
    ok, msg = w.remove(path)
    assert ok is False
    assert 'gone from the worktree list' in msg and path in msg and 'files are left' in msg


def test_unreadable_second_listing_does_not_claim_gone(isolated_home, monkeypatch):
    path = _tree(isolated_home, 'a.txt')
    _fake_git(monkeypatch, str(isolated_home / 'repo'), path, listed_after=None)
    ok, msg = w.remove(path)
    assert ok is False
    assert 'state' in msg and 'unknown' in msg and path in msg
    assert 'gone' not in msg and 'registered' not in msg


def test_refused_removal_that_left_nothing_is_reported_removed(isolated_home, monkeypatch):
    path = _tree(isolated_home)
    _fake_git(monkeypatch, str(isolated_home / 'repo'), path, listed_after=False, wipe=True)
    assert w.remove(path) == (True, 'Removed wt')
