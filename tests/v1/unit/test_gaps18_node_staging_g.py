"""The gaps in archeus/node/staging.py: the manifest-tree check (second names, missing
manifest, duplicate rows, relative names), the stage name check in verify, the
no-overwrite write, the parent check and the runtime and home checks.

Every path is under tmp_path: archeus_home and runtime_dir are monkeypatched to it.
No git, no network, no subprocess, no real home. The reparse-point check (_entry)
is faked where the test needs a plain entry to be refused. A second hard name is made
with os.link and the test skips where the link cannot be made.

Already pinned by name, not repeated here: a temporary tree whose manifest is not the
planned one (test_gaps_node_staging.py: test_a_temporary_tree_whose_manifest_bytes_are_not_the_planned_ones_is_never_published),
an unreadable manifest listing (test_gaps_node_staging.py: test_a_manifest_that_cannot_be_read_as_a_listing_refuses_and_is_left),
a copy never opening a name already there (test_gaps_node_staging.py: test_the_copy_never_opens_a_name_that_is_already_there),
and a second name in the SDK (test_gaps2_node_staging_b.py: test_a_second_name_in_the_sdk_refuses_before_any_content_is_hashed).
"""

import hashlib
import json
import os

import pytest

from archeus.node import staging as st


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / 'home'
    h.mkdir()
    monkeypatch.setattr(st.paths, 'archeus_home', lambda: str(h))
    monkeypatch.setattr(st.paths, 'runtime_dir', lambda: str(h / 'runtime'))
    return h


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _stage(top, files, rows=None):
    """A stage-shaped tree at *top*: *files* ({rel: bytes}) and a manifest naming them
    (or *rows*, when given, as the manifest's files list). Returns (raw, digest)."""
    top.mkdir(parents=True)
    for rel, data in files.items():
        p = top.joinpath(*rel.split('/'))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    if rows is None:
        rows = [[rel, len(d), _sha(d)] for rel, d in sorted(files.items())]
    raw = json.dumps({'files': rows}, sort_keys=True).encode()
    (top / st.MANIFEST).write_bytes(raw)
    return raw, _sha(raw)


def test_write_never_overwrites_and_hashes_chunks(tmp_path):
    dst = tmp_path / 'f.bin'
    assert st._write(str(dst), iter([b'ab', b'c'])) == _sha(b'abc')
    assert dst.read_bytes() == b'abc'
    dst.write_bytes(b'zz')
    with pytest.raises(FileExistsError):
        st._write(str(dst), [b'x'])
    assert dst.read_bytes() == b'zz'


def test_dest_checks_each_parent_and_creates_nothing(home, monkeypatch):
    seen = []
    monkeypatch.setattr(st, '_plain', lambda *dirs: seen.append(dirs))
    tmp = str(home / 'tmp')
    out = st._dest(tmp, 'a/b/c.txt')
    assert out == os.path.join(tmp, 'a', 'b', 'c.txt')
    assert seen == [(tmp, os.path.join(tmp, 'a'), os.path.join(tmp, 'a', 'b'))]
    assert not os.path.exists(tmp)


def test_plain_checks_home_then_runtime_then_dirs(home, monkeypatch):
    checked = []
    monkeypatch.setattr(st, '_entry', lambda path, is_dir=None: checked.append((path, is_dir)))
    st._plain('X', 'Y')
    runtime = str(home / 'runtime')
    assert checked == [(str(home), True), (runtime, True), ('X', True), ('Y', True)]


def test_runtime_creates_once_and_is_idempotent(home):
    first = st._runtime()
    assert first == str(home / 'runtime') and os.path.isdir(first)
    assert st._runtime() == first


def test_runtime_refuses_a_missing_home_before_it_makes_anything(tmp_path, monkeypatch):
    gone = tmp_path / 'gone'
    monkeypatch.setattr(st.paths, 'archeus_home', lambda: str(gone))
    monkeypatch.setattr(st.paths, 'runtime_dir', lambda: str(gone / 'runtime'))
    with pytest.raises(st.StageError):
        st._runtime()
    assert not gone.exists()


def test_tree_records_relative_names_with_slashes(tmp_path):
    raw, digest = _stage(tmp_path / 'top', {'sub/a.txt': b'aa', 'b.bin': b'bbb'})
    assert st._tree(str(tmp_path / 'top')) == digest


def test_tree_without_manifest_is_refused(tmp_path):
    top = tmp_path / 'top'
    top.mkdir()
    (top / 'a.txt').write_bytes(b'a')
    with pytest.raises(st.StageError, match='no manifest'):
        st._tree(str(top))


def test_tree_refuses_a_difference_from_the_manifest(tmp_path):
    raw, digest = _stage(tmp_path / 'top', {'a.txt': b'a'})
    (tmp_path / 'top' / 'extra.txt').write_bytes(b'x')
    with pytest.raises(st.StageError, match='differs from its manifest'):
        st._tree(str(tmp_path / 'top'))


def test_tree_refuses_a_second_name(tmp_path):
    top = tmp_path / 'top'
    _stage(top, {'a.txt': b'a'})
    try:
        os.link(str(top / 'a.txt'), str(tmp_path / 'elsewhere.txt'))
    except OSError:
        pytest.skip('hard links are not available here')
    with pytest.raises(st.StageError, match='a second name'):
        st._tree(str(top))


@pytest.mark.parametrize('raw', [b'{', b'[]', b'{"files": 3}', b'{"files": [["a"]]}'])
def test_tree_unreadable_manifest_shapes(tmp_path, raw):
    top = tmp_path / 'top'
    _stage(top, {'a.txt': b'a'}, rows=[])
    (top / st.MANIFEST).write_bytes(raw)
    with pytest.raises(st.StageError, match='unreadable manifest'):
        st._tree(str(top))


def test_tree_duplicate_manifest_rows_probe(tmp_path):
    # probe only: the listing is a dict, so a repeated row collapses and the tree is
    # accepted with one entry fewer than the manifest has rows
    top = tmp_path / 'top'
    rows = [['a.txt', 1, _sha(b'a')], ['a.txt', 1, _sha(b'a')]]
    raw, digest = _stage(top, {'a.txt': b'a'}, rows=rows)
    assert st._tree(str(top)) == _sha(raw) == digest


def test_verify_refuses_outside_runtime_and_name_mismatch(home):
    outside = home.parent / 'outside'
    _stage(outside, {'a.txt': b'a'})
    with pytest.raises(st.StageError, match='not a stage'):
        st.verify(str(outside))

    (home / 'runtime').mkdir()
    wrong = home / 'runtime' / ('0' * 64)
    _stage(wrong, {'a.txt': b'a'})
    with pytest.raises(st.StageError, match='does not match its name'):
        st.verify(str(wrong))

    raw, digest = _stage(home / 'runtime' / 'stage', {'a.txt': b'a'})
    named = home / 'runtime' / digest
    (home / 'runtime' / 'stage').rename(named)
    assert st.verify(str(named)) == str(named)
