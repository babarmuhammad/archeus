"""T-1759: claude_sessions/worktrees.py branches no test pins, at the pv20-fxk4 base.
Probes, not measured coverage. Closest existing assertions: tests/test_gaps6_claude_sessions_worktrees_a.py
and _b.py cover merge argv, remove argv and dirty refusal, the unknown-status matrix, porcelain
spaces and the non-head prefix; tests/test_plugins_worktrees.py covers board overlaps and porcelain
shapes; tests/test_gaps20_worktrees_a.py covers submodules, one-level nesting and the tops sort.
Probes:
  P1 claude_sessions/worktrees.py:70 locked and prunable attribute lines never become keys or change branch
  P2 claude_sessions/worktrees.py:97-103 unmerged UU/AA, deleted D and ' D' entries each count once
  P3 claude_sessions/worktrees.py:378 strict xfail: trailing-separator path runs git inside the tree it removes
  P4 claude_sessions/worktrees.py:381 strict xfail: trailing-separator path reports 'Removed ' with no name
  P5 claude_sessions/worktrees.py:371 force=True with unknown dirty state refuses and runs no git
  P6 claude_sessions/worktrees.py:319 sibling 'ws' and 'ws-tools' are not nested
  P7 claude_sessions/worktrees.py:319 a grandchild attaches to its nearest ancestor, not the root
"""
import os

import pytest

from claude_sessions import connections, repos, worktrees as w


@pytest.fixture
def git(monkeypatch):
    calls = []
    result = {'out': ''}

    def run(args, cwd, **kwargs):
        calls.append((args, cwd, kwargs))
        return result['out']

    monkeypatch.setattr(w, '_git', run)
    return calls, result


def test_attribute_lines_for_locked_and_prunable_trees_are_ignored(monkeypatch):
    out = ('worktree /repo\nHEAD aaaaaaaa\nbranch refs/heads/main\n\n'
           'worktree /wt-l\nHEAD bbbbbbbb\nbranch refs/heads/feature\n'
           'locked reason with spaces in it\n'
           'prunable gitdir file points to non-existent location\n\n')
    monkeypatch.setattr(w, '_git', lambda *a, **k: out)
    ts = w.list_worktrees('/repo')
    assert len(ts) == 2
    assert ts[1]['path'] == os.path.normpath('/wt-l')
    assert ts[1]['branch'] == 'feature' and ts[1]['main'] is False
    assert 'locked' not in ts[1] and 'prunable' not in ts[1]


def test_unmerged_deleted_and_plain_entries_each_count_once(git):
    _, result = git
    result['out'] = (' D gone.py\nUU clash.py\nAA both.py\nD  staged.py\n'
                     '?? new dir/x.py\n M edited.py\n')
    assert w._dirty_files('tree') == ['gone.py', 'clash.py', 'both.py', 'staged.py',
                                      'new dir/x.py', 'edited.py']


@pytest.mark.xfail(strict=True, reason=(
    'worktrees.py:378 runs git with cwd os.path.dirname(path) for a trailing-separator '
    'path, which is the worktree itself, not its parent (the comment at :365 says '
    'the removal resolves against a sibling of the caller cwd)'))
def test_trailing_separator_runs_git_from_the_parent_not_the_tree(git, monkeypatch, tmp_path):
    calls, _ = git
    monkeypatch.setattr(w, 'dirty', lambda p: (0, 0))
    target = str(tmp_path / 'wt')
    assert w.remove(target + os.sep)[0] is True
    assert calls[-1][1] == str(tmp_path)


@pytest.mark.xfail(strict=True, reason=(
    'worktrees.py:381 uses os.path.basename(path) on the raw argument, so a '
    'trailing-separator path names the tree as "" and the success message reads '
    '"Removed " (defect in the same path as worktrees.py:378)'))
def test_trailing_separator_success_message_names_the_tree(git, monkeypatch, tmp_path):
    monkeypatch.setattr(w, 'dirty', lambda p: (0, 0))
    assert w.remove(str(tmp_path / 'wt') + os.sep) == (True, 'Removed wt')


def test_force_with_unknown_dirty_state_still_refuses_and_runs_nothing(git, monkeypatch, tmp_path):
    calls, _ = git
    monkeypatch.setattr(w, 'dirty', lambda p: (None, 0))
    ok, message = w.remove(str(tmp_path / 'wt'), force=True)
    assert ok is False
    assert message == 'could not read the worktree state — nothing removed'
    assert calls == []


def _world(monkeypatch, found):
    monkeypatch.setattr(connections, '_discover_repos', lambda root, folder: list(found))
    monkeypatch.setattr(repos, 'classify', lambda p: 'repo')
    monkeypatch.setattr(repos, 'remember', lambda measured: None)
    monkeypatch.setattr(w, '_sessions_by_cwd', lambda root, folder: {})

    def board(path, folder=None, by_cwd=None):
        return {'repo': True, 'worktrees': [{
            'path': path, 'name': os.path.basename(path), 'branch': 'main',
            'head': 'aaaaaaa', 'main': True, 'dirty': 0, 'ahead': 0, 'behind': 0,
            'session': None}]}

    monkeypatch.setattr(w, 'board', board)


def _names(entries):
    return sorted(e['name'] for e in entries)


def test_sibling_with_a_shared_name_prefix_is_not_nested(monkeypatch, tmp_path):
    ws = str(tmp_path / 'ws')
    _world(monkeypatch, [ws, str(tmp_path / 'ws-tools')])
    b = w.project_board(str(tmp_path))
    assert _names(b['repos']) == ['ws', 'ws-tools']
    assert all(e['children'] == [] for e in b['repos'])


def test_grandchild_attaches_to_its_nearest_ancestor(monkeypatch, tmp_path):
    top = str(tmp_path / 'top')
    mid = os.path.join(top, 'mid')
    leaf = os.path.join(mid, 'leaf')
    _world(monkeypatch, [top, mid, leaf])
    b = w.project_board(str(tmp_path))
    assert _names(b['repos']) == ['top']
    [mid_entry] = b['repos'][0]['children']
    assert mid_entry['name'] == 'mid'
    assert [c['name'] for c in mid_entry['children']] == ['leaf']
    assert b['repos'][0]['children'][0]['children'][0]['path'] == leaf
