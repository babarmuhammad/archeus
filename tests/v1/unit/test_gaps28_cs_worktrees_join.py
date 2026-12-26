"""T-3074: the board<->session join normalises case and separators but never
resolves symlinks, so a project opened through a linked path shows no sessions
in any of its worktrees.

The three source lines in claude_sessions/worktrees.py (card references; in
this checkout they are lines 201, 240 and 310):

    :195  _sessions_by_cwd   key = os.path.normcase(os.path.normpath(cwd))
    :234  board()            key = os.path.normcase(os.path.normpath(t['path']))
    :304  submodule row      shared.get(os.path.normcase(os.path.normpath(path)))

`normcase` is the identity on POSIX and `normpath` does not resolve links, so
the two halves of the join (the comment at :168-173 calls it "the join that
makes this a BOARD rather than a list of directories") only meet when the two
paths are spelled identically. They are not: a transcript records the cwd the
user opened (e.g. through a symlink), while `git worktree list --porcelain`
prints the physical path git itself resolved. The keys differ, the lookup
misses, and every row renders `session: None`.

The fix is ONE module-level key helper (`worktrees._key`) — realpath, falling
back to the raw path on OSError, then normcase+normpath — used by all three
sites; never a per-caller realpath, and the row's `path` stays what git
reported.

Probes (1-3 are red before that edit, green after it; 4 is the control that
pins the fix did not turn the join into a prefix match):
  P1 test_a_session_recorded_under_a_symlinked_project_path_joins_its_worktree
     list_worktrees reports the PHYSICAL path (what git prints); by_cwd is
     built by hand with the key of the LINKED spelling (what the transcript
     recorded), as a multi-repo caller does. Today the row's session is None.
  P2 test_the_same_join_survives_the_roles_being_swapped
     the mirror: git reports the linked spelling, the session's cwd is the
     physical one. Forces the fix to normalise BOTH sides of the join.
  P3 test_two_spellings_of_the_same_directory_get_one_key
     the real _sessions_by_cwd (sessions/stats/store faked) keys the linked
     cwd so that board's lookup of the physical path — through the module's
     own key helper — finds it: producer and consumer agree.
  P4 test_a_distinct_directory_still_does_not_join
     `proj` and `proj-wt-feature` are two separate real directories, no link
     anywhere; a session keyed to one must not answer for the other.

Git is never run and no home directory is touched: `_git`, `list_worktrees`,
`_dirty_files`, `_changed_files`, `ahead_behind`, `account_folders_for`,
`scan_sessions`, `get_session_stats_cached` and `store.transcript_path` are
fakes, monkeypatched in the style of tests/v1/unit/test_gaps27_cs_worktrees_a.py.
"""

import os
import time

from claude_sessions import sessions as sessions_mod
from claude_sessions import stats as stats_mod, store, worktrees as w

SID = 'sess-fixture-1'


def _link_dir(target, link):
    """A symlink; on Windows a directory junction, which needs no privilege
    (os.symlink raises WinError 1314 on hosts without Developer Mode)."""
    if os.name == 'nt':
        import _winapi
        _winapi.CreateJunction(target, link)
    else:
        os.symlink(target, link, target_is_directory=True)


def _linked_tree(tmp_path):
    """(physical, linked): tmp/real/proj and tmp/link/proj — same directory,
    two spellings; `link` is a real link to `real`."""
    real = tmp_path / 'real'
    proj = real / 'proj'
    proj.mkdir(parents=True)
    _link_dir(str(real), str(tmp_path / 'link'))
    return str(proj), os.path.join(str(tmp_path / 'link'), 'proj')


def _tree_row(path, branch='main', main=True):
    """One list_worktrees() record, shaped exactly like the real parser's."""
    return {'path': os.path.normpath(path), 'branch': branch, 'head': 'a' * 8,
            'bare': False, 'detached': False, 'main': main}


def _session():
    """A session row as _sessions_by_cwd produces it."""
    return {'sid': SID, 'mtime': time.time(), 'account': 'acct', 'msgs': 3,
            'branch': 'main', 'title': 'the fixture session', 'cfgdir': 'cfg'}


def _calm_board(monkeypatch, trees):
    """board() sees exactly these trees and never shells out to git."""
    monkeypatch.setattr(w, 'list_worktrees', lambda p: [dict(t) for t in trees])
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kw: '')
    monkeypatch.setattr(w, '_dirty_files', lambda path: [])
    monkeypatch.setattr(w, '_changed_files', lambda path, main_head, files: None)
    monkeypatch.setattr(w, 'ahead_behind', lambda path, base='HEAD@{upstream}': (0, 0))


def _row_for(board_out, path):
    return {r['path']: r for r in board_out['worktrees']}[os.path.normpath(path)]


def test_a_session_recorded_under_a_symlinked_project_path_joins_its_worktree(monkeypatch, tmp_path):
    """worktrees.py:195/:234 — git reported the physical path, the transcript was
    written under the symlinked spelling; today the two keys miss and session is None."""
    physical, linked = _linked_tree(tmp_path)
    _calm_board(monkeypatch, [_tree_row(physical)])
    b = w.board(physical, by_cwd={w._key(linked): _session()})
    assert b['repo'] is True and len(b['worktrees']) == 1
    row = _row_for(b, physical)
    assert row['path'] == os.path.normpath(physical)   # the row keeps the path git reported
    assert row['session'] is not None                   # today: None — the defect
    assert row['session']['sid'] == SID


def test_the_same_join_survives_the_roles_being_swapped(monkeypatch, tmp_path):
    """worktrees.py:234 on the git side, :195 on the cwd side — mirrored: git
    reports the linked spelling, the session recorded the physical one. This is
    the probe that forces the fix to normalise BOTH sides, not realpath one."""
    physical, linked = _linked_tree(tmp_path)
    _calm_board(monkeypatch, [_tree_row(linked)])
    b = w.board(linked, by_cwd={w._key(physical): _session()})
    assert len(b['worktrees']) == 1
    row = _row_for(b, linked)
    assert row['path'] == os.path.normpath(linked)      # what git reported is kept
    assert row['session'] is not None                   # today: None — the defect
    assert row['session']['sid'] == SID


def test_two_spellings_of_the_same_directory_get_one_key(monkeypatch, tmp_path):
    """worktrees.py:195 (producer) and :234/:304 (consumers) must agree: drive the
    real _sessions_by_cwd with one session whose recorded cwd is the LINKED
    spelling, then look the dict up with the PHYSICAL path through the module's
    own key helper — the same call board() makes."""
    physical, linked = _linked_tree(tmp_path)
    folder = os.path.join(str(tmp_path), 'sessions', 'enc-proj')
    monkeypatch.setattr(sessions_mod, 'account_folders_for',
                        lambda enc: [('acct', folder)] if enc == 'enc-proj' else [])
    monkeypatch.setattr(sessions_mod, 'scan_sessions',
                        lambda f: [(1_700_000_000.0, SID, 'preview', 4)] if f == folder else [])
    monkeypatch.setattr(stats_mod, 'get_session_stats_cached',
                        lambda p: {'cwd': linked, 'branch': 'main', 'title': 'x'})
    monkeypatch.setattr(store, 'transcript_path',
                        lambda f, sid: os.path.join(f, sid + '.jsonl'))
    out = w._sessions_by_cwd(str(tmp_path), folder)
    assert len(out) == 1                                  # two spellings, one key
    assert w._key(linked) == w._key(physical)
    assert w._key(physical) in out                        # producer and consumer agree
    assert out[w._key(physical)]['sid'] == SID


def test_a_distinct_directory_still_does_not_join(monkeypatch, tmp_path):
    """Control against the over-eager fix: proj and proj-wt-feature are two real,
    separate directories (no link anywhere) — one is even the string prefix of the
    other. A session keyed to `proj` must not answer for `proj-wt-feature`."""
    real = tmp_path / 'real'
    proj = real / 'proj'
    wt = real / 'proj-wt-feature'
    proj.mkdir(parents=True)
    wt.mkdir()
    _calm_board(monkeypatch, [_tree_row(str(proj)),
                              _tree_row(str(wt), branch='feature', main=False)])
    b = w.board(str(proj), by_cwd={os.path.normcase(os.path.normpath(str(proj))): _session()})
    assert len(b['worktrees']) == 2
    assert _row_for(b, proj)['session'] is not None
    assert _row_for(b, wt)['session'] is None
