"""T-1291: claude_sessions/worktrees.py:58-142 at 6bbd3b44; same current slice.

Selected probes, not measured coverage; closest test_plugins_worktrees.py:
94 unknown vs empty status plus argv; :529 checks board dirty count only.
111 unknown dirty/diff matrix; :503 checks failed diff through board only.
120 unknown exclusion with case seam; :497 Windows-only, no unknown member.
96 quoted arrow path; :458 tests unquoted rename paths without spaces.
109 empty/main SHA exact argv; :467 tests short-prefix rejection indirectly.
71 spaces/non-head prefix/bare; :202 omits bare and path spaces.
82 unterminated final row once; :202 ends each row with blank terminator.
74 HEAD before worktree; :202 contains only valid porcelain.
129 normalized duplicates/count cap; :489 has unique lowercase names only.
139 ahead/behind malformed boundary; :241 tests board sessions, not counts.

Round 9 additions (same slice, current file:line at this checkout; the numbers
above are the card's stale ones and are kept for traceability). Verified line
numbers in claude_sessions/worktrees.py as it stands here: _unquote 63-67,
list_worktrees 70-99, _dirty_files 102-116, dirty 119-123, _changed_files
126-134, _overlaps 137-151, ahead_behind 154-163.
106/122 unknown dirty stays unknown down to dirty(); no collapse to a clean 0.
130/132 no-base path still refuses when the dirty set is unknown (no empty-set
     'changed nothing' claim, and no diff call at all).
141  unknown member never named in a pair, never called disjoint, with a fake
     Windows normcase seam (ntpath.normcase) instead of a casefold guess.
114  R and C records both paths, spaces kept, quoted old-side arrow kept whole;
     target-side literal arrow is the parser ambiguity (strict xfail).
76/84  CRLF input, spaces in the path, bare and detached independent per record.
77/94  a blank terminator flushes a record exactly once (no duplicate row).
77/78  fields before any `worktree` line cannot become a row at all.
84   an empty `worktree` value must not become a tree (strict xfail: normpath('')
     is '.', so the empty-path guard never fires).
147/150  count is the full intersection, listing capped at OVERLAP_SHOW in the
     first tree's spelling with no duplicate normalized name, pairs in input order.
157/160/162  only the first two tokens count, sides never swapped, unknown
     falls back to (0, 0) and is not a proof of no commits.
Plus: the whole slice observes through the _git seam only — no filesystem, no
process, nothing written under tmp_path.
"""

import ntpath
import os
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from claude_sessions import worktrees as w


def test_status_unknown_distinct_from_successful_empty(monkeypatch):
    calls = []
    outputs = iter([None, ''])

    def git(args, cwd):
        calls.append((args, cwd))
        return next(outputs)

    monkeypatch.setattr(w, '_git', git)
    assert w._dirty_files('tree') is None
    assert w._dirty_files('tree') == []
    assert calls == [(w._PLAIN + ['status', '--porcelain', '-uall'], 'tree')] * 2


def test_changed_files_unknown_matrix_and_known_empty(monkeypatch):
    output = {'text': ''}
    monkeypatch.setattr(w, '_git', lambda *a, **kw: output['text'])
    assert w._changed_files('tree', 'sha', None) is None
    output['text'] = None
    assert w._changed_files('tree', 'sha', ['dirty']) is None
    output['text'] = ''
    assert w._changed_files('tree', 'sha', []) == set()
    output['text'] = 'committed\n\n'
    assert w._changed_files('tree', 'sha', ['dirty', 'committed']) == {'committed', 'dirty'}


def test_unknown_member_excluded_from_casefolded_overlap(monkeypatch):
    monkeypatch.setattr(w, 'os', SimpleNamespace(path=SimpleNamespace(normcase=str.casefold)))
    first, second = os.path.join('Src', 'File'), os.path.join('src', 'file')
    result = w._overlaps({'a': [first], 'unknown': None, 'b': [second], 'empty': []})
    assert result == [{'a': 'a', 'b': 'b', 'count': 1, 'files': [first]}]


def test_quoted_arrow_filename_stays_one_dirty_path(monkeypatch):
    monkeypatch.setattr(w, '_git', lambda *a, **kw: ' M "literal -> file.txt"\n')
    assert w._dirty_files('tree') == ['literal -> file.txt']


def test_main_without_head_skips_diff_full_head_uses_exact_range(monkeypatch):
    calls = []

    def git(args, cwd):
        calls.append((args, cwd))
        return 'committed file\n'

    monkeypatch.setattr(w, '_git', git)
    assert w._changed_files('main', '', ['dirty file']) == {'dirty file'}
    assert calls == []
    sha = 'a' * 40
    assert w._changed_files('tree', sha, ['dirty file']) == {'dirty file', 'committed file'}
    assert calls == [(w._PLAIN + ['diff', '--name-only', '--no-renames', sha + '...HEAD'], 'tree')]


def test_porcelain_spaces_nonhead_prefix_and_independent_flags(monkeypatch, tmp_path):
    path = str(tmp_path / 'tree with spaces')
    output = f'worktree {path}\nHEAD abcdef123456\nbranch refs/remotes/origin/main\nbare\ndetached\n'
    monkeypatch.setattr(w, '_git', lambda *a, **kw: output)
    assert w.list_worktrees('project') == [{
        'path': os.path.normpath(path), 'branch': 'refs/remotes/origin/main',
        'head': 'abcdef12', 'bare': True, 'detached': True, 'main': True}]


def test_unterminated_last_porcelain_record_retained_once(monkeypatch, tmp_path):
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    output = f'worktree {a}\nbranch refs/heads/main\n\nworktree {b}\nbranch refs/heads/next'
    monkeypatch.setattr(w, '_git', lambda *a, **kw: output)
    rows = w.list_worktrees('project')
    assert [r['path'] for r in rows] == [a, b]
    assert [r['branch'] for r in rows] == ['main', 'next']
    assert [r['main'] for r in rows] == [True, False]


def test_orphan_head_cannot_synthesize_worktree(monkeypatch):
    monkeypatch.setattr(w, '_git', lambda *a, **kw: 'HEAD abcdef1234\n\n')
    assert w.list_worktrees('project') == []


def test_overlap_count_deduplicates_normalized_names_before_cap(monkeypatch):
    monkeypatch.setattr(w, 'os', SimpleNamespace(path=SimpleNamespace(normcase=str.casefold)))
    monkeypatch.setattr(w, 'OVERLAP_SHOW', 1)
    assert w._overlaps({'a': ['B', 'A', 'a'], 'b': ['a', 'b']}) == [
        {'a': 'a', 'b': 'b', 'count': 2, 'files': ['a']}]
    assert w._overlaps({'a': [], 'b': []}) == []


@pytest.mark.parametrize('out,expected', [('7 2\n', (2, 7)), (None, (0, 0)),
                                         ('', (0, 0)), ('bad 2', (0, 0)), ('1', (0, 0))])
def test_ahead_behind_maps_sides_and_handles_unknown(monkeypatch, out, expected):
    calls = []

    def git(args, cwd):
        calls.append((args, cwd))
        return out

    monkeypatch.setattr(w, '_git', git)
    assert w.ahead_behind('tree', base='base') == expected
    assert calls == [(['rev-list', '--left-right', '--count', 'base...HEAD'], 'tree')]


# ── round 9: the compositions the ten probes above still left unclaimed ──────

def _windows_case(monkeypatch):
    """Seam for the Windows `os.path.normcase`/`normpath` pair: ntpath gives the
    real Windows folding (case + separators) without running on Windows."""
    monkeypatch.setattr(w, 'os', SimpleNamespace(path=SimpleNamespace(
        normcase=ntpath.normcase, normpath=os.path.normpath)))
    return ntpath.normcase


def test_dirty_keeps_git_failure_unknown_and_never_calls_it_a_clean_tree(monkeypatch):
    """worktrees.py:106-107 and :122-123.

    Catches: `if out is None: return None` replaced by a collapse to '' (or
    `files or []`), which would make dirty() answer (0, 0) for a repo git could
    not read — the number remove() uses to decide it may discard the tree."""
    calls = []
    out = {'text': None}

    def git(args, cwd):
        calls.append((args, cwd))
        return out['text']

    monkeypatch.setattr(w, '_git', git)
    assert w.dirty('tree') == (None, 0)
    out['text'] = ''
    assert w.dirty('tree') == (0, 0)
    out['text'] = '  \n\n'
    assert w.dirty('tree') == (0, 0)
    assert calls == [(w._PLAIN + ['status', '--porcelain', '-uall'], 'tree')] * 3


def test_main_tree_with_unknown_dirty_state_claims_no_changed_files(monkeypatch):
    """worktrees.py:130-133, the branch where main_head is empty.

    Catches: `if out is None or dirty_files is None` weakened to `and`, which
    returns the empty set for the main tree when status failed — read upstream
    as 'this tree touched nothing', and by remove() as 'nothing to lose'."""
    calls = []
    monkeypatch.setattr(w, '_git', lambda *a, **k: calls.append(a))
    assert w._changed_files('main', '', None) is None
    assert calls == []


def test_unknown_tree_is_never_named_in_an_overlap_claim_or_called_disjoint(monkeypatch):
    """worktrees.py:141-142, the `if fs is not None` filter, with the Windows
    case seam on.

    Catches: dropping the filter (None would raise, or be treated as empty) or
    `fs or []`, which turns an unreadable tree into a listed member of a pair
    and into a witness that its neighbour is disjoint."""
    case = _windows_case(monkeypatch)
    first = os.path.join('Src', 'A.py')
    second = os.path.join('src', 'a.py')
    got = w._overlaps({'wt-a': [first], 'wt-unknown': None, 'wt-b': [second],
                       'wt-empty': []})
    assert got == [{'a': 'wt-a', 'b': 'wt-b', 'count': 1, 'files': [first]}]
    named = {name for pair in got for name in (pair['a'], pair['b'])}
    assert named == {'wt-a', 'wt-b'}
    assert w._overlaps({'x': None, 'y': None}) == []
    assert w._overlaps({'x': None, 'y': [second]}) == []
    assert case(first) == case(second)


@pytest.mark.parametrize('line,expected', [
    ('R  dir/old name.py -> dir/new name.py\n', ['dir/old name.py', 'dir/new name.py']),
    ('C  a.py -> b.py\n', ['a.py', 'b.py']),
    ('R  "weird -> name.py" -> ok.py\n', ['weird -> name.py', 'ok.py']),
])
def test_rename_and_copy_records_are_recorded_as_both_their_paths(monkeypatch, line, expected):
    """worktrees.py:114, the `l[0] in 'RC'` split.

    Catches: the rename branch removed (only the new path survives, so an
    overlap through the old path is missed), 'C' left out of 'RC', or the
    unquote step dropped so a quoted name reaches the board still quoted."""
    monkeypatch.setattr(w, '_git', lambda *a, **k: line)
    assert w._dirty_files('tree') == expected


@pytest.mark.xfail(strict=True, reason="worktrees.py:114 rsplits on the LAST ' -> ', so a "
                                       "renamed target holding a literal ' -> ' is cut in two: "
                                       "'R  old.py -> arrow -> new.py' records 'old.py -> arrow' "
                                       "and 'new.py' instead of the two real paths (the source "
                                       "comment at worktrees.py:113 admits this needs -z)")
def test_arrow_inside_a_renamed_target_stays_part_of_one_path(monkeypatch):
    """worktrees.py:114. The ambiguity is real: git quotes a name only for `"`, `
    or a control character, so an arrow in a name reaches the parser bare."""
    monkeypatch.setattr(w, '_git', lambda *a, **k: 'R  old.py -> arrow -> new.py\n')
    assert w._dirty_files('tree') == ['old.py', 'arrow -> new.py']


def test_porcelain_rows_survive_crlf_keep_spaces_and_keep_their_own_flags(monkeypatch, tmp_path):
    """worktrees.py:76 (CRLF) and :84-93 (path, flags).

    Catches: the `.replace('\r\n', '\n')` removed (paths arrive with a trailing
    CR and stop matching the session cwd), or `detached`/`bare` set together so
    one flag is reported for a tree that never had it."""
    main = str(tmp_path / 'main tree')
    bare = str(tmp_path / 'bare  repo.git')
    detached = str(tmp_path / 'detached tree')
    out = (f'worktree {main}\r\nHEAD 11111111aa\r\nbranch refs/heads/main\r\n\r\n'
           f'worktree {bare}\r\nHEAD 22222222bb\r\nbare\r\n\r\n'
           f'worktree {detached}\r\nHEAD 33333333cc\r\ndetached\r\n')
    monkeypatch.setattr(w, '_git', lambda *a, **k: out)
    assert w.list_worktrees('project') == [
        {'path': os.path.normpath(main), 'branch': 'main', 'head': '11111111',
         'detached': False, 'bare': False, 'main': True},
        {'path': os.path.normpath(bare), 'branch': '', 'head': '22222222',
         'detached': False, 'bare': True, 'main': False},
        {'path': os.path.normpath(detached), 'branch': '', 'head': '33333333',
         'detached': True, 'bare': False, 'main': False}]


def test_blank_terminator_flushes_a_record_exactly_once(monkeypatch, tmp_path):
    """worktrees.py:77-81 and :94-95.

    Catches: `cur = {}` removed at :80 (the first record is re-appended after
    every later blank line), or the tail flush at :94 removed (the last record
    disappears when git omits its final blank line)."""
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    out = (f'worktree {a}\nHEAD aaaaaaaa11\nbranch refs/heads/main\n\n'
           f'worktree {b}\nHEAD bbbbbbbb22\nbranch refs/heads/x\n\n\n')
    monkeypatch.setattr(w, '_git', lambda *a_, **k: out)
    rows = w.list_worktrees('project')
    assert [r['path'] for r in rows] == [os.path.normpath(a), os.path.normpath(b)]
    assert [r['main'] for r in rows] == [True, False]
    assert [r['branch'] for r in rows] == ['main', 'x']


def test_fields_before_any_worktree_line_cannot_become_a_worktree(monkeypatch, tmp_path):
    """worktrees.py:77-80 (the `if cur.get('path')` guard).

    Catches: the guard removed, which would publish a row with no path — a tree
    the board would then treat as present, counted and possibly clean — and
    carry HEAD/branch/detached read before it into that invented row."""
    real = str(tmp_path / 'real tree')
    out = ('HEAD ffffffff11\nbranch refs/heads/ghost\ndetached\n\n'
           f'worktree {real}\nHEAD 11111111aa\nbranch refs/heads/real\n\n')
    monkeypatch.setattr(w, '_git', lambda *a, **k: out)
    rows = w.list_worktrees('project')
    assert [r['path'] for r in rows] == [os.path.normpath(real)]
    assert rows[0]['branch'] == 'real'
    assert rows[0]['head'] == '11111111'
    assert rows[0]['detached'] is False and rows[0]['bare'] is False
    assert rows[0]['main'] is True


@pytest.mark.xfail(strict=True, reason="an empty `worktree` value is kept as a real tree: "
                                       "os.path.normpath('') is '.', so the empty-path guard at "
                                       "worktrees.py:78 never fires and worktrees.py:84 publishes "
                                       "a row for a tree git never listed")
def test_worktree_line_without_a_path_is_refused(monkeypatch):
    """worktrees.py:83-85 with the :78 guard. A record git listed without a path
    is malformed; inventing one hands the board a tree nothing backs."""
    monkeypatch.setattr(w, '_git', lambda *a, **k: 'worktree \nHEAD abcdef1234\n\n')
    assert w.list_worktrees('project') == []


def test_overlap_count_is_the_full_intersection_while_the_listing_stays_capped(monkeypatch):
    """worktrees.py:147-150 (count vs `both[:OVERLAP_SHOW]`, first tree's spelling).

    Catches: `len(both)` replaced by `len(files)` (a 7-file clash presented as a
    2-file clash), the cap dropped, or the listing taken from keyed[b] so the
    second tree's casing is what the reviewer is shown."""
    case = _windows_case(monkeypatch)
    monkeypatch.setattr(w, 'OVERLAP_SHOW', 2)
    a = [f'Src/File{i}.py' for i in range(7)]
    b = [f'src/file{i}.py' for i in range(7)]
    [pair] = w._overlaps({'wt-a': a, 'wt-b': b})
    assert (pair['a'], pair['b'], pair['count']) == ('wt-a', 'wt-b', 7)
    assert pair['files'] == ['Src/File0.py', 'Src/File1.py']
    assert len(pair['files']) == len({case(f) for f in pair['files']})
    # the same file spelled twice by one tree is still one shared file
    [pair] = w._overlaps({'wt-a': ['Src/Doc.md', 'src/doc.md', 'Other.py'],
                          'wt-b': ['SRC/DOC.MD', 'other.py']})
    assert pair['count'] == 2
    assert pair['files'] == ['Other.py', 'src/doc.md']
    assert len(pair['files']) == len({case(f) for f in pair['files']})


def test_overlap_pairs_are_enumerated_once_and_in_input_order(monkeypatch):
    """worktrees.py:144-146 (`paths[i + 1:]`).

    Catches: `paths[i + 1:]` widened to `paths` — a tree then clashes with
    itself and every pair is reported twice — or reversed, which names the pair
    the other way round and shows the wrong tree's spelling."""
    _windows_case(monkeypatch)
    [ab, ac, bc] = w._overlaps({'a': ['x.py'], 'b': ['x.py'], 'c': ['x.py']})
    assert [(o['a'], o['b']) for o in (ab, ac, bc)] == [('a', 'b'), ('a', 'c'), ('b', 'c')]
    assert all(o['count'] == 1 for o in (ab, ac, bc))
    assert [o['files'] for o in (ab, ac, bc)] == [['x.py']] * 3


@pytest.mark.parametrize('out,expected', [
    ('3 4 9\n', (4, 3)),      # only the first two tokens are read, in this order
    ('0 5\n', (5, 0)),        # 5 ahead / 0 behind, never the mirror image
    ('   \n', (0, 0)),        # git said nothing usable: unknown, and unknown is 0/0
    ('x y\n', (0, 0)),
])
def test_ahead_behind_reads_the_two_counts_in_order_and_degrades_to_unknown(
        monkeypatch, out, expected):
    """worktrees.py:157-163.

    Catches: `return int(ahead), int(behind)` swapped (behind published as ahead
    and the board tells you to push what you actually have to pull), the
    `[:2]` slice widened, or the except/empty fallback at :157-158 and
    :162-163 raised instead of answering (0, 0). The last case is also the
    honesty limit of this probe: unknown and a real 0/0 are the same tuple, so
    (0, 0) is never a proof that no commits exist."""
    calls = []

    def git(args, cwd):
        calls.append((args, cwd))
        return out

    monkeypatch.setattr(w, '_git', git)
    assert w.ahead_behind('tree') == expected
    assert calls == [(['rev-list', '--left-right', '--count',
                       'HEAD@{upstream}...HEAD'], 'tree')]


def test_the_slice_observes_through_the_git_seam_only_and_writes_nothing(monkeypatch, tmp_path):
    """worktrees.py:70-163 as a whole: every fact here comes from the _git seam.

    Catches: any helper in the slice that starts reading files, spawning a
    process or writing state instead of asking git — the board runs on a click,
    and `remove`/`merge` are the only writers in this module."""
    def boom(*args, **kwargs):
        raise AssertionError(f'privileged side effect: {args[:1]!r}')

    for mod, name in ((subprocess, 'run'), (subprocess, 'Popen'), (os, 'system'),
                      (os, 'popen'), (os, 'makedirs'), (os, 'remove'),
                      (shutil, 'rmtree')):
        monkeypatch.setattr(mod, name, boom)
    calls = []

    def git(args, cwd, **kwargs):
        args = list(args)
        calls.append((args, cwd))
        if args[:2] == ['worktree', 'list']:
            return f'worktree {tmp_path / "tree"}\nHEAD abcdef1234\nbranch refs/heads/x\n\n'
        if 'status' in args:
            return ' M dirty file.py\n'
        if 'diff' in args:
            return 'committed file.py\n'
        return '2 3\n'

    monkeypatch.setattr(w, '_git', git)
    tree = str(tmp_path / 'tree')
    assert w.list_worktrees(tree)[0]['path'] == tree
    assert w._dirty_files(tree) == ['dirty file.py']
    assert w.dirty(tree) == (1, 0)
    assert w._changed_files(tree, 'a' * 40, ['dirty file.py']) == {'dirty file.py',
                                                                  'committed file.py'}
    # _overlaps compares with os.path.normcase, which folds case only on Windows. Pin the
    # case-sensitive (POSIX) rule so the expectation holds on every platform.
    monkeypatch.setattr(w.os.path, 'normcase', lambda p: p)
    assert w._overlaps({'a': ['dirty file.py'], 'b': ['Dirty File.py']}) == []
    assert w.ahead_behind(tree) == (3, 2)
    assert len(calls) == 5
    assert os.listdir(str(tmp_path)) == []      # nothing written by any of the six calls
