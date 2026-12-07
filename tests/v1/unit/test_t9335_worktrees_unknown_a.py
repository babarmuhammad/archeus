"""T-3253: the worktree board must not turn "git could not answer" into
"clean, not ahead, not behind" — and must not crash when it admits it.

Four sites in claude_sessions/worktrees.py, all the same fold of `None`
("could not read") into a number that answers as a known value:

  · `ahead_behind` (:161-170): returned `(0, 0)` BOTH when there is genuinely
    no upstream and when `git rev-list` failed or its output did not parse,
    so the board could not tell "synced" from "git never answered".
  · `board()` (:259-260, :272): `n_dirty = len(files or ())` stamped `'dirty': 0`
    on a row whose `_dirty_files` read had failed, while the very same board
    result admitted the failure through `overlaps_unknown` (:283) — one screen,
    two answers about the same worktree, on a screen people use before
    deleting worktrees.
  · the two sorts (:280, :368): `-r['dirty']` / `-e['dirty']` raise
    `TypeError: bad operand type for unary -: 'NoneType'` the moment a row
    honestly keeps `None` (the crash lands via the `repos` cache too:
    `_repos.remember` stores the row's `None` and `repos.state` hands it back
    for submodule rows, which `tops.sort` then negates).

The fix keeps `None` as "unknown" end to end: `ahead_behind` returns
`(None, None)` when it could not read (including no upstream), `board()`
keeps `None` as the row's `'dirty'`, and both sorts take the unknown out of
the key with `or 0` — an unreadable worktree sorts as the least interesting,
never as the dirtiest, never crashing. Real integers sort exactly as they
always did. The module already knew this at the places that write:
`_dirty_files` (:104-123) returns None, `remove_worktree` (:444-446) refuses
to delete on None ("could not read the worktree state — nothing removed").
The board was the display twin of fyq604/605/611 that still lied.
"git could not say how many files changed" is an observed condition here,
not a hypothesis: tests/test_fyq494_rows.py monkeypatches `_dirty_files` to
return None for exactly that.

Rig: everything reaches git through the module's own `_git` seam (strict
table lookup — an unexpected call is a test failure) and `_dirty_files` is
patched per path, as tests/test_fyq494_rows.py and
tests/test_gaps6_claude_sessions_worktrees_b.py already do. No subprocess,
no threads started here, no writes outside pytest's tmp_path.
"""

import os

import pytest

from claude_sessions import connections, repos
from claude_sessions import worktrees as w

HEAD_SHA = 'a' * 40


def _install_git(monkeypatch, repos_trees, dirty):
    """Answer every board() call for {repo: [(tree_path, branch), ...]} (first
    entry is the main tree) from a strict table; `dirty` is the
    {tree_path: files-or-None} the patched _dirty_files returns."""
    table = {}
    for repo, trees in repos_trees.items():
        table[(('worktree', 'list', '--porcelain'), repo)] = ''.join(
            f'worktree {p}\nHEAD {i:02d}111111ab\nbranch refs/heads/br{i}\n\n'
            for i, (p, _br) in enumerate(trees))
        table[(('rev-parse', 'HEAD'), trees[0][0])] = HEAD_SHA + '\n'
        for p, _br in trees:
            table[(('rev-list', '--left-right', '--count', 'HEAD@{upstream}...HEAD'),
                   p)] = '0 0\n'
        for p, _br in trees[1:]:                      # only non-main trees are diffed
            table[(tuple(w._PLAIN) + ('diff', '--name-only', '--no-renames',
                                       f'{HEAD_SHA}...HEAD'), p)] = 'shared.py\n'

    def git(args, cwd, **kwargs):
        key = (tuple(args), cwd)
        if key not in table:
            raise AssertionError(f'unexpected git call: {list(args)} in {cwd!r}')
        return table[key]

    by_path = {os.path.normcase(p): files for p, files in dirty.items()}
    monkeypatch.setattr(w, '_git', git)
    monkeypatch.setattr(w, '_dirty_files', lambda p: by_path[os.path.normcase(p)])


def _rows_by_path(board_out):
    return {os.path.normcase(r['path']): r for r in board_out['worktrees']}


def _install_project(monkeypatch, found):
    """The multi-repo rig tests/test_gaps26_worktrees_a.py uses: discovery and
    the repos cache are seams too, so nothing is written and nothing classified."""
    captured = {}
    monkeypatch.setattr(connections, '_discover_repos', lambda root, folder: list(found))
    monkeypatch.setattr(repos, 'classify', lambda p: 'repo')

    def remember(measured):
        captured.update(measured)

    monkeypatch.setattr(repos, 'remember', remember)
    monkeypatch.setattr(w, '_sessions_by_cwd', lambda root, folder: {})
    return captured


@pytest.mark.xfail(strict=True, reason="OWNER: worktrees.board/ahead_behind fold None into 0 (worktrees.py:161-170, :259-272, :280, :368); the fix changes ahead_behind's (0, 0) contract pinned by tests/test_gaps6_claude_sessions_worktrees_b.py, owner rules on (None, None) first")
def test_an_unreadable_status_is_not_reported_as_clean(monkeypatch, tmp_path):
    """A failed `git status` must reach the row as None, and the row's own
    overlaps_unknown must agree that the read failed — same screen, one answer."""
    repo = str(tmp_path / 'repo')
    wt = os.path.join(repo, 'wt-x')
    _install_git(monkeypatch, {repo: [(repo, 'main'), (wt, 'feat')]},
                 {repo: [], wt: None})
    out = w.board(repo, None, by_cwd={})
    rows = _rows_by_path(out)
    assert rows[os.path.normcase(wt)]['dirty'] is None       # RED today: it is 0
    assert isinstance(rows[os.path.normcase(repo)]['dirty'], int)
    unknown = {os.path.normcase(p) for p in out['overlaps_unknown']}
    assert os.path.normcase(wt) in unknown                    # the two facts agree
    assert os.path.normcase(repo) not in unknown


@pytest.mark.xfail(strict=True, reason="OWNER: worktrees.board/ahead_behind fold None into 0 (worktrees.py:161-170, :259-272, :280, :368); the fix changes ahead_behind's (0, 0) contract pinned by tests/test_gaps6_claude_sessions_worktrees_b.py, owner rules on (None, None) first")
def test_the_board_survives_an_unknown_dirty_count(monkeypatch, tmp_path):
    """One tree with a known 3 changed files, one unknown: board() returns with
    the known one first instead of raising
    `TypeError: bad operand type for unary -: 'NoneType'` from its sort key,
    and project_board() — the same shape one level up — keeps the None in its
    entry and in what it hands to the shared repos cache."""
    repo = str(tmp_path / 'repo')
    known = os.path.join(repo, 'wt-known')
    _install_git(monkeypatch, {repo: [(repo, 'main'), (known, 'feat')]},
                 {repo: None, known: ['f1.py', 'f2.py', 'f3.py']})
    out = w.board(repo, None, by_cwd={})
    assert [r['dirty'] for r in out['worktrees']] == [3, None]
    assert out['worktrees'][0]['path'] == known
    assert out['worktrees'][1]['path'] == repo

    # the same shape through project_board(), whose tops.sort negates e['dirty']
    root = str(tmp_path / 'proj')
    known_repo = os.path.join(root, 'repo-z')              # names chosen so a
    unknown_repo = os.path.join(root, 'repo-a')            # name sort would flip
    captured = _install_project(monkeypatch, [unknown_repo, known_repo])
    _install_git(monkeypatch, {known_repo: [(known_repo, 'main')],
                               unknown_repo: [(unknown_repo, 'main')]},
                 {known_repo: ['f1.py', 'f2.py', 'f3.py'], unknown_repo: None})
    proj = w.project_board(root)
    assert [e['path'] for e in proj['repos']] == [known_repo, unknown_repo]
    assert proj['repos'][0]['dirty'] == 3
    assert proj['repos'][1]['dirty'] is None               # RED today: it is 0
    assert proj['repos'][1]['worktrees'][0]['dirty'] is None
    # what reaches the cache is what board() reported — no second fold
    assert captured[known_repo]['dirty'] == 3
    assert captured[unknown_repo]['dirty'] is None


@pytest.mark.xfail(strict=True, reason="OWNER: worktrees.board/ahead_behind fold None into 0 (worktrees.py:161-170, :259-272, :280, :368); the fix changes ahead_behind's (0, 0) contract pinned by tests/test_gaps6_claude_sessions_worktrees_b.py, owner rules on (None, None) first")
def test_no_upstream_and_a_failed_read_are_not_the_same_number(monkeypatch):
    """`ahead_behind` answers (None, None) both when git could not read and
    when there is no upstream (git errors on `rev-list HEAD@{upstream}...HEAD`
    exactly as it does on a lock) — the honest reading for both. When git DOES
    answer, the real integers still come through: the third leg fails any fix
    that simply always returns None."""
    calls = []

    def could_not_read(args, cwd, **kwargs):
        calls.append((list(args), cwd))
        return None

    monkeypatch.setattr(w, '_git', could_not_read)
    assert w.ahead_behind('/tree-with-a-locked-index') == (None, None)   # RED: (0, 0)
    assert w.ahead_behind('/single-commit-tree-with-no-upstream') == (None, None)  # RED: (0, 0)
    assert calls == [
        (['rev-list', '--left-right', '--count', 'HEAD@{upstream}...HEAD'],
         '/tree-with-a-locked-index'),
        (['rev-list', '--left-right', '--count', 'HEAD@{upstream}...HEAD'],
         '/single-commit-tree-with-no-upstream')]

    # the guard: an upstream set and one unpushed commit is a real (1, 0),
    # and a synced clean tree is still a real (0, 0)
    answers = iter(['0 1\n', '0 0\n'])
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kwargs: next(answers))
    assert w.ahead_behind('/one-unpushed') == (1, 0)
    assert w.ahead_behind('/clean-and-synced') == (0, 0)


def test_a_known_count_still_sorts_as_it_always_did(monkeypatch, tmp_path):
    """GREEN today, must stay green: real integers order live-first/dirtiest/
    main-last exactly as before; the only thing that moves is the unknown
    (test 2), which sinks below every known count."""
    repo = str(tmp_path / 'repo')
    a, b, c = (os.path.join(repo, n) for n in ('wt-a', 'wt-b', 'wt-c'))
    _install_git(monkeypatch, {repo: [(repo, 'main'), (a, 'a'), (b, 'b'), (c, 'c')]},
                 {repo: [], a: ['1.py', '2.py', '3.py'], b: ['1.py'], c: []})
    out = w.board(repo, None, by_cwd={})
    assert [r['dirty'] for r in out['worktrees']] == [3, 1, 0, 0]
    assert [os.path.basename(r['path']) for r in out['worktrees']] == \
        ['wt-a', 'wt-b', 'wt-c', 'repo']
