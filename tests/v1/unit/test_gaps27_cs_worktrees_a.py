"""T-1825: claude_sessions/worktrees.py parsing, path safety and error paths at 1e2c7a06.

Probes, not measured coverage. Git is never run: `worktrees._git` (and `dirty`, `repos`,
`connections`) are replaced by fakes.
Closest existing assertions: tests/test_gaps6_claude_sessions_worktrees_a.py and _b.py cover
merge argv and refusal, remove argv and dirty refusal, the unknown-status matrix, porcelain
spaces and the non-head prefix, the quoted-arrow filename and the diff base; tests/test_gaps26_worktrees_a.py
covers locked/prunable attribute lines, unmerged status codes, trailing separators and the
nested-parent cases; tests/test_plugins_worktrees.py covers overlaps, the skip threshold and
the shape of submodules and nesting.
Probes:
  P01 worktrees.py:64 CRLF porcelain parses like LF
  P02 worktrees.py:71-73,85-86 record with only a worktree line keeps empty fields
  P03 worktrees.py:74-79 detached record: short head, no branch, detached flag
  P04 worktrees.py:80-83 bare-only record and the main flag
  P05 worktrees.py:58-59,72 spaces and non-ASCII path round-trip through normpath
  P06 worktrees.py:64-69 whitespace-only and leading blank lines never make a record
  P07 strict xfail worktrees.py:64 U+2028 inside a worktree path cuts the record
  P08 worktrees.py:97-102 blank and whitespace status lines are skipped
  P09 worktrees.py:100-102 index rename and copy with spaces yield both real names
  P10 strict xfail worktrees.py:102 a double quote in a dirty name keeps git's backslash escape
  P11 strict xfail worktrees.py:97 U+2028 inside a dirty path cuts the entry
  P12 worktrees.py:368-369 empty, dot and relative paths run no git and no status
  P13 worktrees.py:370-379 dot-dot segments are normalised before status and argv
  P14 worktrees.py:355 None and empty branch refused before git
  P15 worktrees.py:357-358 non-ASCII branch reaches git as one exact argument
  P16 worktrees.py:216-227 unreadable base commit: no diff call, committed files not counted
  P17 worktrees.py:215,219-220 bare trees are not counted toward the overlap limit
  P18 worktrees.py:235 detached worktree row label
  P19 worktrees.py:272-276 discovery failure falls back to the plain repo scan
"""

import os

import pytest

from claude_sessions import connections, repos, worktrees as w


def _porcelain(*records):
    return ''.join(r + '\n' for r in records)


def _tree(path, head='a' * 40, branch='refs/heads/main', extra=()):
    lines = [f'worktree {path}', f'HEAD {head}'] + ([f'branch {branch}'] if branch else [])
    return '\n'.join(lines + list(extra)) + '\n'


def _fake_git(monkeypatch, porcelain, status=None, rev_parse=None):
    calls = []
    status = status or {}

    def git(args, cwd, **kw):
        calls.append((list(args), os.path.normpath(cwd)))
        if list(args[:3]) == ['worktree', 'list', '--porcelain']:
            return porcelain
        if 'rev-parse' in args:
            return rev_parse
        if 'status' in args:
            return status.get(os.path.normpath(cwd), '')
        return None

    monkeypatch.setattr(w, '_git', git)
    return calls


def test_crlf_porcelain_parses_like_lf(monkeypatch, tmp_path):
    """worktrees.py:64 splitlines() and :70-81 field parsing; CRLF must not leave a \\r on a value."""
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    lf = _porcelain(_tree(a, branch='refs/heads/main'), _tree(b, head='2' * 40, branch='', extra=['detached']))
    monkeypatch.setattr(w, '_git', lambda *args, **kw: lf)
    expected = w.list_worktrees('project')
    monkeypatch.setattr(w, '_git', lambda *args, **kw: lf.replace('\n', '\r\n'))
    assert len(expected) == 2
    assert w.list_worktrees('project') == expected


def test_record_with_only_a_worktree_line_keeps_empty_fields(monkeypatch, tmp_path):
    """worktrees.py:71-73 defaults for a new record and :85-86 main flag by position."""
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    monkeypatch.setattr(w, '_git', lambda *args, **kw: f'worktree {a}\n\nworktree {b}\nbranch refs/heads/x\n\n')
    assert w.list_worktrees('project') == [
        {'path': os.path.normpath(a), 'branch': '', 'head': '', 'bare': False, 'detached': False, 'main': True},
        {'path': os.path.normpath(b), 'branch': 'x', 'head': '', 'bare': False, 'detached': False, 'main': False},
    ]


def test_detached_record_has_short_head_and_no_branch(monkeypatch, tmp_path):
    """worktrees.py:74-79 HEAD is cut to 8 characters; `detached` sets its own flag and no branch."""
    a = str(tmp_path / 'a')
    monkeypatch.setattr(w, '_git', lambda *args, **kw: _porcelain(_tree(a, head='0123456789abcdef', branch='', extra=['detached'])))
    [row] = w.list_worktrees('project')
    assert (row['branch'], row['head'], row['detached'], row['bare']) == ('', '01234567', True, False)


def test_bare_only_record_is_main_and_has_no_head(monkeypatch, tmp_path):
    """worktrees.py:80-81 bare flag and :82-83 the trailing record kept without a blank line."""
    a = str(tmp_path / 'bare.git')
    monkeypatch.setattr(w, '_git', lambda *args, **kw: f'worktree {a}\nbare')
    assert w.list_worktrees('project') == [
        {'path': os.path.normpath(a), 'branch': '', 'head': '', 'bare': True, 'detached': False, 'main': True}]


def test_spaces_and_non_ascii_path_round_trip(monkeypatch, tmp_path):
    """worktrees.py:58-59 and :72 — the path is taken whole, with spaces and non-ASCII, then normalised."""
    p = str(tmp_path / 'café wt 测试')
    monkeypatch.setattr(w, '_git', lambda *args, **kw: _porcelain(_tree(p)))
    [row] = w.list_worktrees('project')
    assert row['path'] == os.path.normpath(p)


def test_blank_and_whitespace_separators_never_make_an_empty_record(monkeypatch, tmp_path):
    """worktrees.py:64-69 — leading blanks, whitespace-only and tab-only separator lines."""
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    out = '\n\n   \n' + _tree(a) + ' \t\n   \n' + _tree(b, branch='refs/heads/y') + '  \n'
    monkeypatch.setattr(w, '_git', lambda *args, **kw: out)
    rows = w.list_worktrees('project')
    assert [r['path'] for r in rows] == [os.path.normpath(a), os.path.normpath(b)]
    assert [r['branch'] for r in rows] == ['main', 'y']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/worktrees.py:64 str.splitlines() also breaks on U+2028, '
                          'so a worktree path containing it is cut into two records')
def test_line_separator_inside_a_worktree_path_stays_in_the_path(monkeypatch, tmp_path):
    """worktrees.py:64 splitlines() — git prints a worktree path raw, so U+2028 reaches the parser unescaped."""
    p = str(tmp_path / 'a b')
    monkeypatch.setattr(w, '_git', lambda *args, **kw: _porcelain(_tree(p)))
    assert [r['path'] for r in w.list_worktrees('project')] == [os.path.normpath(p)]


def test_blank_and_whitespace_status_lines_are_skipped(monkeypatch):
    """worktrees.py:97-99 — blank and whitespace-only lines of `status --porcelain` add nothing."""
    monkeypatch.setattr(w, '_git', lambda *a, **kw: ' M a.py\n\n   \n M b.py\n')
    assert w._dirty_files('tree') == ['a.py', 'b.py']


def test_renames_and_copies_with_spaces_yield_both_real_names(monkeypatch):
    """worktrees.py:100-102 — only RC entries split on ' -> '; quoted and unquoted spaces are stripped."""
    out = 'R  old one.py -> new one.py\nC  "p q.py" -> r.py\n'
    monkeypatch.setattr(w, '_git', lambda *a, **kw: out)
    assert w._dirty_files('tree') == ['old one.py', 'new one.py', 'p q.py', 'r.py']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/worktrees.py:102 strip(\'"\') removes the quotes but keeps '
                          'git\'s C escape, so a name with a double quote comes back as quo\\"te.py')
def test_escaped_double_quote_in_a_dirty_name_is_unescaped(monkeypatch):
    """worktrees.py:102 — git quotes `"` as `\\"` inside the quoted name even with core.quotepath=off."""
    monkeypatch.setattr(w, '_git', lambda *a, **kw: ' M "quo\\"te.py"\n')
    assert w._dirty_files('tree') == ['quo"te.py']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/worktrees.py:97 splitlines() splits a status line on U+2028, '
                          'so a dirty file with that character in its name is cut into two entries')
def test_line_separator_inside_a_dirty_name_stays_one_entry(monkeypatch):
    """worktrees.py:97 splitlines() — core.quotepath=off leaves non-ASCII raw, U+2028 included."""
    monkeypatch.setattr(w, '_git', lambda *a, **kw: ' M dir/a b.py\n')
    assert w._dirty_files('tree') == ['dir/a b.py']


@pytest.mark.parametrize('path', ['', '.', 'wt', os.path.join('..', 'sibling')])
def test_relative_or_empty_path_runs_no_git_and_no_status(monkeypatch, path):
    """worktrees.py:368-369 — the isabs guard returns before dirty() and before any git call."""
    calls = []
    monkeypatch.setattr(w, '_git', lambda *a, **kw: calls.append(a) or '')
    monkeypatch.setattr(w, 'dirty', lambda p: calls.append(('dirty', p)) or (0, 0))
    assert w.remove(path) == (False, 'worktree path must be absolute — nothing removed')
    assert calls == []


def test_dot_dot_segments_are_normalised_before_status_and_argv(monkeypatch, tmp_path):
    """worktrees.py:370 normpath, :371 dirty() on the normalised path, :379 git argv and cwd from it."""
    base = os.path.normpath(str(tmp_path))
    target = os.path.normpath(os.path.join(str(tmp_path), 'a', '..', 'wt'))
    seen, calls = [], []
    monkeypatch.setattr(w, 'dirty', lambda p: seen.append(p) or (0, 0))
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kw: calls.append((args, cwd)) or '')
    assert w.remove(os.path.join(str(tmp_path), 'a', '..', 'wt')) == (True, 'Removed wt')
    assert seen == [target]
    assert calls == [(['worktree', 'remove', target], base)]


@pytest.mark.parametrize('branch', [None, ''])
def test_none_or_empty_branch_is_refused_before_git(monkeypatch, tmp_path, branch):
    """worktrees.py:355 — `not branch` covers None as well as the empty string; no merge is attempted."""
    calls = []
    monkeypatch.setattr(w, '_git', lambda *a, **kw: calls.append(a) or '')
    assert w.merge_into_main(str(tmp_path), branch) == (False, 'not a branch name')
    assert calls == []


def test_non_ascii_branch_reaches_git_as_one_exact_argument(monkeypatch, tmp_path):
    """worktrees.py:357-358 — the dash guard passes a non-ASCII name; argv keeps it whole after `--`."""
    calls = []
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kw: calls.append((args, cwd, kw)) or ' done ')
    branch = 'feature/café-测试'
    assert w.merge_into_main(str(tmp_path), branch) == (True, 'done')
    assert calls == [(['merge', '--no-ff', '--no-edit', '--', branch], str(tmp_path), {'timeout': 60})]


def test_unreadable_base_commit_gives_no_diff_and_no_committed_overlap(monkeypatch, tmp_path):
    """worktrees.py:216-227 — rev-parse fails, so base is '' and no diff runs; only dirty files count."""
    main, wt = str(tmp_path / 'main'), str(tmp_path / 'wt')
    porcelain = _porcelain(_tree(main), _tree(wt, head='b' * 40, branch='refs/heads/feat'))
    calls = _fake_git(monkeypatch, porcelain, status={os.path.normpath(wt): ' M a.py\n'}, rev_parse=None)
    b = w.board(main, by_cwd={})
    assert not any('diff' in args for args, _ in calls)
    assert b['overlaps'] == [] and 'overlaps_skipped' not in b
    rows = {r['path']: r for r in b['worktrees']}
    assert rows[os.path.normpath(wt)]['dirty'] == 1 and rows[os.path.normpath(main)]['dirty'] == 0


def test_bare_trees_do_not_count_toward_the_overlap_limit(monkeypatch, tmp_path):
    """worktrees.py:215 counts non-bare trees, :219-220 skips bare rows. 13 entries with one bare = 12 counted."""
    root = str(tmp_path)
    records = [_tree(os.path.join(root, 'bare.git'), head='', branch='', extra=['bare'])]
    records += [_tree(os.path.join(root, f'wt{i}'), head=f'{i:x}' * 40, branch=f'refs/heads/b{i}')
                for i in range(w.OVERLAP_MAX_TREES)]
    _fake_git(monkeypatch, _porcelain(*records))
    b = w.board(root, by_cwd={})
    assert 'overlaps_skipped' not in b
    assert len(b['worktrees']) == w.OVERLAP_MAX_TREES
    assert all(not r['path'].endswith('bare.git') for r in b['worktrees'])


def test_detached_worktree_row_is_labelled_by_short_head(monkeypatch, tmp_path):
    """worktrees.py:235 — a detached tree is named 'detached @ <8-char head>', never an empty branch."""
    main, wt = str(tmp_path / 'main'), str(tmp_path / 'wt')
    porcelain = _porcelain(_tree(main), _tree(wt, head='c' * 40, branch='', extra=['detached']))
    _fake_git(monkeypatch, porcelain)
    b = w.board(main, by_cwd={})
    [row] = [r for r in b['worktrees'] if not r['main']]
    assert row['branch'] == 'detached @ cccccccc' and row['head'] == 'cccccccc'


def test_discovery_failure_falls_back_to_the_plain_repo_scan(monkeypatch, tmp_path):
    """worktrees.py:272-276 — a raising _discover_repos is swallowed and find_git_repos decides the repos."""
    root = str(tmp_path)
    x = os.path.join(root, 'x')

    def discover(root, folder):
        raise RuntimeError('discovery failed')

    monkeypatch.setattr(connections, '_discover_repos', discover)
    monkeypatch.setattr(repos, 'find_git_repos', lambda root, **k: [x])
    monkeypatch.setattr(repos, 'classify', lambda p: 'repo')
    monkeypatch.setattr(repos, 'remember', lambda measured: None)
    monkeypatch.setattr(w, '_sessions_by_cwd', lambda root, folder: {})
    monkeypatch.setattr(w, 'board', lambda path, folder=None, by_cwd=None: {
        'repo': True, 'worktrees': [{'path': path, 'name': 'x', 'branch': 'main', 'head': 'a' * 8,
                                     'main': True, 'dirty': 0, 'ahead': 0, 'behind': 0, 'session': None}]})
    b = w.project_board(root)
    assert b['repo'] is True
    assert [e['name'] for e in b['repos']] == ['x']
