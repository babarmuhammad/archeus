"""T-1294: claude_sessions/checkpoints.py:33-150 at 6bbd3b44; same current slice.

Selected probes, not measured coverage. Closest: test_ostyles_checkpoints.py.
129 traversal/absolute refusal; :238 checks source text, not escaped reads.
130 numeric filename normalization; :232 uses only integer versions.
135 character limit and OSError; :232 has no bounded read or faults.
99 missing/empty directory composition; :227 covers missing directory alone.
118 unmatched multiple versions; :201 has one renamed key, no orphan total.
80 supported/malformed block mix; :248 excludes Read only.
83 repeated first-touch order; :193 uses unique edited paths.
59 numeric sort/stat race; :193 uses 1,2 without invalid names/stat faults.
116 latest-version ordering/account; :193 does not fix snapshot mtimes.
145 missing versus empty diff; :232 compares two nonempty versions.
"""

import io
import os
from types import SimpleNamespace

import pytest

from claude_sessions import checkpoints as c, transcripts
import re


@pytest.mark.parametrize('absolute', [False, True])
def test_snapshot_sid_escape_refused_without_open(monkeypatch, tmp_path, absolute):
    root = str(tmp_path / 'history')
    sid = str(tmp_path / 'outside') if absolute else os.path.join('..', 'outside')
    monkeypatch.setattr(c, 'store_dir', lambda cfg=None: root)
    monkeypatch.setattr(c, 'os', SimpleNamespace(path=SimpleNamespace(
        join=os.path.join, isfile=lambda p: True)))
    opened = []
    monkeypatch.setattr(c, 'open', lambda p, **kw: opened.append(p) or io.StringIO('secret'),
                        raising=False)
    try:
        result = c.read_version(sid, 'file', 1, str(tmp_path))
    except ValueError:
        result = None
    assert result is None and opened == []


def test_version_rejects_suffix_before_open_and_normalizes_integer(monkeypatch, tmp_path):
    root = tmp_path / 'history'
    monkeypatch.setattr(c, 'store_dir', lambda cfg=None: str(root))
    checks, opened = [], []
    monkeypatch.setattr(c, 'os', SimpleNamespace(path=SimpleNamespace(
        join=os.path.join, islink=lambda p: False,
        isfile=lambda p: checks.append(p) or True)))
    monkeypatch.setattr(c, 'open', lambda p, **kw: opened.append(p) or io.StringIO('text'),
                        raising=False)
    with pytest.raises(ValueError):
        c.read_version('s', 'file', '1-suffix')
    assert checks == opened == []
    assert c.read_version('s', 'file', '002') == 'text'
    expected = str(root / 's' / f'{c._key("file")}@v2')
    assert checks == opened == [expected]


def test_snapshot_limit_counts_characters_and_read_fault_returns_none(monkeypatch, tmp_path):
    folder = tmp_path / 'file-history' / 's'
    folder.mkdir(parents=True)
    p = folder / f'{c._key("file")}@v1'
    p.write_text('é中🙂tail', encoding='utf-8')
    assert c.read_version('s', 'file', 1, str(tmp_path), limit=3) == 'é中🙂'
    assert c.read_version('s', 'file', 2, str(tmp_path)) is None

    def fail(*a, **k):
        raise OSError('read fault')

    monkeypatch.setattr(c, 'open', fail, raising=False)
    assert c.read_version('s', 'file', 1, str(tmp_path)) is None
    assert p.read_text(encoding='utf-8') == 'é中🙂tail'


def test_missing_then_empty_store_does_not_parse_transcript(monkeypatch, tmp_path):
    monkeypatch.setattr(c, '_edited_paths', lambda p: pytest.fail('empty store parsed'))
    expected = {'recognised': True, 'files': [], 'orphans': 0, 'store': False}
    assert c.history('s', 'synthetic', str(tmp_path)) == expected
    folder = tmp_path / 'file-history' / 's'
    folder.mkdir(parents=True)
    (folder / 'not-a-version').write_bytes(b'ignored')
    assert c.history('s', 'synthetic', str(tmp_path)) == expected


def test_unmatched_versions_count_unique_orphan_keys(monkeypatch, tmp_path):
    folder = tmp_path / 'file-history' / 's'
    folder.mkdir(parents=True)
    for name in ('aaaaaaaa@v1', 'aaaaaaaa@v2', 'bbbbbbbb@v1'):
        (folder / name).write_bytes(b'data')
    monkeypatch.setattr(c, '_edited_paths', lambda p: ['unmatched'])
    assert c.history('s', 'synthetic', str(tmp_path)) == {
        'recognised': False, 'files': [], 'orphans': 2, 'store': True}


def test_edit_block_filter_handles_malformed_outer_content(monkeypatch):
    blocks = [None, 'bad', {'type': 'text'},
              {'type': 'tool_use', 'name': 'Read', 'input': {'file_path': 'read'}},
              {'type': 'tool_use', 'name': 'Bash', 'input': {'file_path': 'bash'}}]
    blocks += [{'type': 'tool_use', 'name': name, 'input': {'file_path': name}}
               for name in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')]
    seen = []

    def records(path, **kw):
        seen.append(kw)
        return iter([{'message': {'content': {}}}, {'message': {'content': blocks}}])

    monkeypatch.setattr(transcripts, 'iter_json', records)
    assert c._edited_paths('synthetic') == ['Write', 'Edit', 'MultiEdit', 'NotebookEdit']
    assert seen == [{'prefilter': ('file_path', 'notebook_path')}]


def test_repeated_paths_keep_first_touch_order(monkeypatch):
    records = [{'message': {'content': [{'type': 'tool_use', 'name': 'Edit',
                                        'input': {'file_path': path}}]}}
               for path in ('b', 'a', 'b', 'c', 'a')]
    monkeypatch.setattr(transcripts, 'iter_json', lambda *a, **kw: iter(records))
    assert c._edited_paths('synthetic') == ['b', 'a', 'c']


def test_numeric_versions_sort_and_stat_race_is_skipped(monkeypatch, tmp_path):
    folder = str(tmp_path / 'snapshots')
    names = ['aaaaaaaa@v10', 'bad@v2', 'aaaaaaaa@v2', 'aaaaaaaa@v3', 'AAAAAAAA@v1']

    def stat(path):
        if path.endswith('@v3'):
            raise OSError('snapshot vanished')
        return SimpleNamespace(st_size=10 if path.endswith('@v10') else 2, st_mtime=7.5)

    monkeypatch.setattr(c, 'os', SimpleNamespace(listdir=lambda p: names, stat=stat,
                                                path=SimpleNamespace(join=os.path.join)))
    assert c._versions(folder) == {'aaaaaaaa': [
        (2, os.path.join(folder, 'aaaaaaaa@v2'), 2, 7.5),
        (10, os.path.join(folder, 'aaaaaaaa@v10'), 10, 7.5)]}


def test_history_uses_latest_version_mtime_and_explicit_account(monkeypatch, tmp_path):
    cfg = str(tmp_path / 'account')
    target = str(tmp_path / 'account' / 'file-history' / 's')
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    seen = []
    monkeypatch.setattr(c, 'os', SimpleNamespace(path=SimpleNamespace(
        join=os.path.join, basename=os.path.basename, isdir=lambda p: p == target)))

    def versions(path):
        seen.append(path)
        return {c._key(a): [(1, '', 1, 99), (2, '', 2, 4.9)],
                c._key(b): [(1, '', 3, 8.8)], 'orphan': [(1, '', 1, 1), (2, '', 2, 2)]}

    monkeypatch.setattr(c, '_versions', versions)
    monkeypatch.setattr(c, '_edited_paths', lambda p: [a, b])
    got = c.history('s', 'synthetic', cfg)
    assert seen == [target]
    assert [f['name'] for f in got['files']] == ['b', 'a']
    assert got['files'][0]['versions'] == [{'v': 1, 'size': 3, 'mtime': 8}]
    assert got['orphans'] == 1 and got['recognised'] is True


def test_diff_distinguishes_missing_from_valid_empty(monkeypatch, tmp_path):
    path = str(tmp_path / 'nested' / 'file.txt')
    values = {1: '', 2: 'new\n', 3: None}
    calls = []

    def read(sid, fp, v, cfg, limit=400000):
        calls.append((sid, fp, v, cfg))
        return values[v]

    monkeypatch.setattr(c, 'read_version', read)
    cfg = str(tmp_path / 'account')
    assert c.diff_versions('s', path, 1, 2, cfg) == (
        '--- file.txt@v1\n+++ file.txt@v2\n@@ -0,0 +1 @@\n+new\n')
    assert c.diff_versions('s', path, 2, 1, cfg).endswith('-new\n')
    assert c.diff_versions('s', path, 3, 2, cfg) == ''
    assert c.diff_versions('s', path, 1, 3, cfg) == ''
    assert all(sid == 's' and fp == path and home == cfg for sid, fp, v, home in calls)


def _msg(*blocks):
    return {'message': {'content': list(blocks)}}


def _edit(name, path):
    return {'type': 'tool_use', 'name': name, 'input': {'file_path': path}}


@pytest.mark.parametrize('shape', ['parent', 'absolute', 'dotdotdot'])
def test_session_id_outside_the_store_is_refused_before_any_open(
        monkeypatch, tmp_path, shape):
    """checkpoints.py:39-40 refuses the id, so the join at :140 never happens.

    Removing that guard would let the join at :140 leave `<cfgdir>/file-history`
    and read another account's snapshots: `isfile` is faked to answer True only
    inside this account's store and `open` hands back contents, so an escaping
    read would be seen. The branch is caught as the documented refusal.
    """
    root = str(tmp_path / 'file-history')
    sid = {'parent': os.path.join('..', 'other-account'),
           'absolute': os.path.join(os.path.abspath(str(tmp_path)), 'other'),
           'dotdotdot': '....//other'}[shape]
    opened, asked = [], []
    monkeypatch.setattr(c, 'store_dir', lambda cfg=None: root)
    monkeypatch.setattr(c, 'os', SimpleNamespace(path=SimpleNamespace(
        join=os.path.join, isfile=lambda p: asked.append(p) or p.startswith(root))))
    monkeypatch.setattr(c, 'open',
                        lambda p, *a, **k: opened.append(p) or io.StringIO('SECRET'),
                        raising=False)
    with pytest.raises(ValueError):
        c.read_version(sid, '/x/file.txt', 1, str(tmp_path))
    assert opened == [] and asked == []


def test_non_numeric_version_refuses_before_open_and_normalizes(monkeypatch, tmp_path):
    """checkpoints.py:140 — `int(v)` is the only place a version reaches disk.

    Dropping the `int()` (leaving `v` raw) would let a caller append any suffix
    to the snapshot filename; every accepted value must still land on one
    canonical `<16 hex>@v<integer>` name, and every rejected value must raise
    before `isfile` at :141 or `open` at :144 is reached at all.
    """
    root = str(tmp_path / 'file-history')
    monkeypatch.setattr(c, 'store_dir', lambda cfg=None: root)
    checked, opened = [], []
    monkeypatch.setattr(c, 'os', SimpleNamespace(path=SimpleNamespace(
        join=os.path.join, islink=lambda p: False,
        isfile=lambda p: checked.append(p) or True)))
    monkeypatch.setattr(c, 'open',
                        lambda p, *a, **k: opened.append(p) or io.StringIO('body'),
                        raising=False)
    for bad in ('1-suffix', 'v1', '1 2', '', '0x1', '1.0', '@v1', '1\n#'):
        with pytest.raises(ValueError):
            c.read_version('s', '/x/file.txt', bad)
    assert checked == opened == []

    key = c._key('/x/file.txt')
    for given, want in (('007', '7'), (' 1 ', '1'), ('+7', '7'), ('1_0', '10'),
                        (2, '2'), ('2', '2'), (0, '0')):
        checked.clear()
        opened.clear()
        assert c.read_version('s', '/x/file.txt', given) == 'body'
        full = os.path.join(root, 's', f'{key}@v{want}')
        assert checked == opened == [full]
        assert re.fullmatch(r'[0-9a-f]{16}@v(0|[1-9][0-9]*)', os.path.basename(full))


def test_read_is_character_bounded_and_faults_return_none(tmp_path, monkeypatch):
    """checkpoints.py:141-147 — missing is None without an open at all, a
    faulting open is None rather than the empty success a caller would show as
    "this version emptied the file", and the snapshot is never rewritten.
    """
    folder = tmp_path / 'file-history' / 's'
    folder.mkdir(parents=True)
    name = f'{c._key("file")}@v1'
    snap = folder / name
    snap.write_text('é中🙂tail', encoding='utf-8')
    assert c.read_version('s', 'file', 1, str(tmp_path), limit=3) == 'é中🙂'
    assert c.read_version('s', 'file', 1, str(tmp_path)) == 'é中🙂tail'

    opened = []
    monkeypatch.setattr(c, 'open',
                        lambda p, *a, **k: opened.append(p) or io.StringIO('SECRET'),
                        raising=False)
    assert c.read_version('s', 'file', 2, str(tmp_path)) is None
    assert opened == [], 'a snapshot that is not there must not be opened at all'

    def boom(*a, **k):
        raise OSError('read fault')

    monkeypatch.setattr(c, 'open', boom, raising=False)
    assert c.read_version('s', 'file', 1, str(tmp_path)) is None
    assert list(os.listdir(folder)) == [name]
    assert snap.read_text(encoding='utf-8') == 'é中🙂tail'


def test_missing_and_empty_store_are_recognised_true_without_parsing(
        monkeypatch, tmp_path):
    """checkpoints.py:110-114 — both no-store shapes answer store False and
    recognised True, and neither may reach `_edited_paths`: guessing names
    from a transcript is what the module promises never to do.
    """
    monkeypatch.setattr(c, '_edited_paths',
                        lambda p: pytest.fail('transcript parsed with no store'))
    expected = {'recognised': True, 'files': [], 'orphans': 0, 'store': False}
    assert c.history('s', 'synthetic', str(tmp_path)) == expected
    folder = tmp_path / 'file-history' / 's'
    folder.mkdir(parents=True)
    (folder / 'not-a-version').write_bytes(b'leftover')
    assert c.history('s', 'synthetic', str(tmp_path)) == expected
    assert list(os.listdir(folder)) == ['not-a-version']
    # the third no-store shape: the directory is there for isdir and gone by
    # the time listdir runs (:52-55), so it still reads as no store at all
    assert c._versions(str(tmp_path / 'gone')) == {}


def test_unmatched_snapshots_are_orphans_by_key_not_named_files(monkeypatch, tmp_path):
    """checkpoints.py:115-135 — three files under two keys and no matching edit
    give `recognised` False (so the UI hides), `orphans` 2 (keys, not files)
    and no invented row: inverting :129 to a constant True, or counting files
    at :133, both fail here.
    """
    folder = tmp_path / 'file-history' / 's'
    folder.mkdir(parents=True)
    for name in ('aaaaaaaa@v1', 'aaaaaaaa@v2', 'bbbbbbbb@v1'):
        (folder / name).write_bytes(b'data')
    monkeypatch.setattr(c, '_edited_paths', lambda p: ['unmatched'])
    assert c.history('s', 'synthetic', str(tmp_path)) == {
        'recognised': False, 'files': [], 'orphans': 2, 'store': True}


def test_only_supported_edit_tool_uses_supply_paths(monkeypatch):
    """checkpoints.py:80-96 — one composition of every junk shape at once.

    Removing the name filter at :88 keeps the Read/Bash rows, removing the
    `type` check at :86 keeps the text block that names itself like a Write,
    removing the input check at :91 crashes on the string input, removing the
    string/empty check at :94 keeps `''` (only reachable once the `or` at :93
    has fallen through to an empty notebook_path) and `5`, dropping the `or`
    at :93 loses the notebook fallback, and dropping the prefilter kwarg at
    :80 is what the `seen` assertion catches.
    """
    blocks = [None, 'garbage', 7, {'type': 'text'},
              {'type': 'text', 'name': 'Write', 'input': {'file_path': '/phantom'}},
              _edit('Read', '/read.py'),
              _edit('Bash', '/bash.py'),
              {'type': 'tool_use', 'name': 'Edit', 'input': '/not-a-dict'},
              {'type': 'tool_use', 'name': 'Edit', 'input': {}},
              {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': ''}},
              {'type': 'tool_use', 'name': 'Edit',
               'input': {'file_path': '', 'notebook_path': ''}},
              {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': 5}},
              {'type': 'tool_use', 'name': 'Edit', 'input': {'notebook_path': '/only.ipynb'}},
              {'type': 'tool_use', 'name': 'Edit',
               'input': {'file_path': '/both.py', 'notebook_path': '/loses.ipynb'}},
              {'type': 'tool_use', 'name': 'Edit',
               'input': {'file_path': '', 'notebook_path': '/fallback.ipynb'}},
              {'type': 'tool_use', 'name': 'NotebookEdit',
               'input': {'notebook_path': '/nb.ipynb'}}]
    blocks += [_edit(name, '/' + name) for name in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit')]
    seen = []

    def records(path, **kw):
        seen.append((path, kw))
        return iter([{'message': 'plain text'}, {'message': {}},
                     {'message': {'content': {}}}, _msg(*blocks)])

    monkeypatch.setattr(transcripts, 'iter_json', records)
    assert c._edited_paths('synthetic') == [
        '/only.ipynb', '/both.py', '/fallback.ipynb', '/nb.ipynb',
        '/Write', '/Edit', '/MultiEdit', '/NotebookEdit']
    assert seen == [('synthetic', {'prefilter': ('file_path', 'notebook_path')})]


def test_repeated_edited_paths_keep_first_touch_order(monkeypatch):
    """checkpoints.py:94-96 — dropping `fp not in seen` re-adds 'b' and 'a'
    where they repeat, and sorting instead of appending would lose the order
    the panel lists files in.
    """
    inside = [_edit('Edit', '/x.py'), {'type': 'tool_use', 'name': 'Edit',
                                       'input': {'file_path': '/y.py'}},
              _edit('Edit', '/x.py')]
    records = [_msg(_edit('Edit', p)) for p in ('/b.py', '/a.py', '/b.py', '/c.py', '/a.py')]
    records += [{'message': {'content': []}}, _msg(*inside)]
    monkeypatch.setattr(transcripts, 'iter_json', lambda *a, **k: iter(records))
    order = c._edited_paths('synthetic')
    assert order == ['/b.py', '/a.py', '/c.py', '/x.py', '/y.py']
    assert len(set(order)) == len(order)


def test_versions_sort_numerically_and_survive_a_stat_race(monkeypatch, tmp_path):
    """checkpoints.py:56-68 — lexicographic order would put 10 before 2, a
    name that is not a version must never reach stat (the `continue` at :59),
    a snapshot that disappears between listdir and stat is skipped, not fatal
    (:63-64), and the size/mtime stored are the selected file's own.
    """
    folder = str(tmp_path / 'snapshots')
    names = ['aaaaaaaa@v10', 'bad@v2', 'aaaaaaaa@v2', 'aaaaaaaa@v3', 'AAAAAAAA@v1',
             'aaaaaaaa@v0', 'aaaaaaaa@vx', 'ffffffff@v01', 'a' * 7 + '@v4']
    statted = []

    def stat(path):
        statted.append(path)
        if path.endswith('aaaaaaaa@v3'):
            raise OSError('snapshot vanished between listdir and stat')
        return SimpleNamespace(st_size=10 if path.endswith('@v10') else 2, st_mtime=7.5)

    monkeypatch.setattr(c, 'os', SimpleNamespace(
        listdir=lambda p: names, stat=stat,
        path=SimpleNamespace(join=os.path.join)))
    got = c._versions(folder)
    assert statted == [os.path.join(folder, n)
                       for n in ('aaaaaaaa@v10', 'aaaaaaaa@v2', 'aaaaaaaa@v3',
                                 'aaaaaaaa@v0')], 'only real version names are stat-ed'
    assert list(got) == ['aaaaaaaa']
    assert [t[0] for t in got['aaaaaaaa']] == [0, 2, 10]
    assert got['aaaaaaaa'][1] == (2, os.path.join(folder, 'aaaaaaaa@v2'), 2, 7.5)
    assert got['aaaaaaaa'][-1] == (10, os.path.join(folder, 'aaaaaaaa@v10'), 10, 7.5)


def test_history_orders_by_latest_version_mtime_for_named_account(
        monkeypatch, tmp_path):
    """checkpoints.py:116-135 — 'a' has a stale old v1 and a recent-ish v2, so
    reading the wrong end of the version list (:127) would rank it first; the
    mtime must be truncated (:124), the orphan total is unique keys (:133) and
    the directory listed is the one under the cfgdir handed in (:109).
    """
    cfg = str(tmp_path / 'account-b')
    target = os.path.join(cfg, 'file-history', 's')
    a, b = str(tmp_path / 'a.py'), str(tmp_path / 'b.py')
    seen = []
    monkeypatch.setattr(c, 'os', SimpleNamespace(path=SimpleNamespace(
        join=os.path.join, basename=os.path.basename, isdir=lambda p: p == target)))

    def versions(path):
        seen.append(path)
        return {c._key(a): [(1, '', 1, 99.9), (2, '', 2, 4.9)],
                c._key(b): [(1, '', 3, 8.8)],
                'ffffffffffffffff': [(1, '', 1, 1.5), (2, '', 2, 2.5)]}

    monkeypatch.setattr(c, '_versions', versions)
    monkeypatch.setattr(c, '_edited_paths', lambda p: [a, b])
    got = c.history('s', 'synthetic', cfg)
    assert seen == [target], 'only the named account store is listed'
    assert [f['name'] for f in got['files']] == ['b.py', 'a.py']
    assert got['files'][1]['versions'] == [{'v': 1, 'size': 1, 'mtime': 99},
                                           {'v': 2, 'size': 2, 'mtime': 4}]
    assert got['files'][0]['versions'] == [{'v': 1, 'size': 3, 'mtime': 8}]
    assert got['recognised'] is True and got['store'] is True and got['orphans'] == 1


def test_diff_refuses_missing_side_and_labels_with_basename_only(monkeypatch, tmp_path):
    """checkpoints.py:150-160 — `or` at :155 keeps either missing side out of
    difflib and out of any restore, an empty-but-valid version still produces
    the insertion/deletion hunk, and the labels at :159-160 are basenames: a
    full path in the header would leak the transcript's real locations.
    """
    path = os.path.join(str(tmp_path), 'nested', 'file.txt')
    values = {1: '', 2: 'new\n', 3: None}
    calls = []

    def read(sid, fp, v, cfg, limit=400000):
        calls.append((sid, fp, v, cfg))
        return values[v]

    monkeypatch.setattr(c, 'read_version', read)
    (tmp_path / 'account').mkdir()
    cfg = str(tmp_path / 'account')
    assert c.diff_versions('s', path, 1, 2, cfg) == (
        '--- file.txt@v1\n+++ file.txt@v2\n@@ -0,0 +1 @@\n+new\n')
    assert c.diff_versions('s', path, 2, 1, cfg) == (
        '--- file.txt@v2\n+++ file.txt@v1\n@@ -1 +0,0 @@\n-new\n')
    for pair in ((3, 2), (2, 3), (3, 3)):
        assert c.diff_versions('s', path, pair[0], pair[1], cfg) == ''
    assert all(s == 's' and fp == path and home == cfg for s, fp, v, home in calls)
    assert str(tmp_path) not in c.diff_versions('s', path, 1, 2, cfg)
    assert list(os.listdir(tmp_path)) == ['account'], 'a diff never writes'
    assert os.listdir(cfg) == []
