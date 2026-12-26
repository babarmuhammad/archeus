"""archeus/node/local.py: the worktree path checks, the seed path rules, the listing readers
(_Records, _Manifest), the import plan and stream (_import_plan, _import_stream), the blob
writer and checker (_blob_id) and the byte core of every Git call (_stream). Trees are real
files under pytest's tmp_path; no Git runs, and the children are `sys.executable -c` with
fixed code. Hard links use os.link, which works on NTFS and POSIX."""

import os
import sys
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.node import local

OID = 'a' * 40
EID = ids.new_id('execution')


class Collect(local._Records):
    def __init__(self, *a):
        super().__init__()
        self.out = []

    def take(self, rec):
        self.out.append(rec)


class Sink:
    def __init__(self, fail=None):
        self.out, self.ended, self.aborted, self.fail = bytearray(), False, False, fail

    def feed(self, chunk):
        if self.fail is not None:
            raise self.fail
        self.out += chunk

    def end(self):
        self.ended = True

    def abort(self):
        self.aborted = True


def _rec(path, mode='100644', size=3, oid=OID, kind='blob'):
    return b'%s %s %s %d\t%s\0' % (mode.encode(), kind.encode(), oid.encode(), size,
                                   path.encode('utf-8'))


# ── the worktree and seed path rules ──


def test_a_worktree_whose_git_dir_path_is_too_long_is_refused_before_anything_is_made(
        tmp_path, monkeypatch):
    monkeypatch.setattr(local, 'GIT_DIR_MAX', 20)
    with pytest.raises(local.PathTooLong):
        local.check_worktree_path(str(tmp_path / 'a-long-worktree-folder-name'))


def test_a_worktree_is_accepted_when_no_limit_is_set_or_the_limit_is_far_away(tmp_path,
                                                                              monkeypatch):
    monkeypatch.setattr(local, 'GIT_DIR_MAX', None)
    local.check_worktree_path(str(tmp_path))
    monkeypatch.setattr(local, 'GIT_DIR_MAX', 10 ** 6)
    local.check_worktree_path(str(tmp_path))


@pytest.mark.parametrize('path', ['CON', 'a.', 'a ', 'C:x', 'x/.git', 'nul.txt', 'a/../b',
                                  'x/y\tz', 'GIT~1/x'],
                         ids=['device', 'dot-end', 'space-end', 'drive', 'nested-git',
                              'device-ext', 'dotdot', 'tab', 'git-short'])
def test_a_seed_path_Windows_would_resolve_elsewhere_is_never_seeded(path):
    with pytest.raises(local.StoreError):
        local._seed_path(path, 0)


def test_a_path_nested_deeper_than_the_seed_allows_is_refused():
    deep = '/'.join(['d'] * 65) + '/f'
    with pytest.raises(local.StoreError):
        local._seed_path(deep, 0)


def test_a_path_past_the_windows_length_limit_is_refused_and_an_ordinary_one_passes():
    with pytest.raises(local.StoreError):
        local._seed_path('a' * 300, 0)
    local._seed_path('src/pkg/module.py', 10)


# ── the listing readers: bounds while receiving ──


def test_a_listing_split_across_reads_is_reassembled_into_whole_records():
    c = Collect()
    c.feed(b'ab')
    c.feed(b'c\0d\0')
    c.end()
    assert c.out == [b'abc', b'd']


def test_a_listing_that_ends_inside_a_record_is_refused():
    c = Collect()
    c.feed(b'abc')
    with pytest.raises(local.StoreError):
        c.end()


def test_a_record_past_the_record_bound_is_refused_before_it_is_kept(monkeypatch):
    monkeypatch.setattr(local, 'SEED_MAX_RECORD', 4)
    with pytest.raises(local.StoreError):
        Collect().feed(b'x' * 10)


def test_a_listing_past_the_entry_bound_is_refused_at_the_record_that_crosses_it(monkeypatch):
    monkeypatch.setattr(local, 'SEED_MAX_ENTRIES', 1)
    c = Collect()
    with pytest.raises(local.StoreError):
        c.feed(b'a\0b\0')
    assert c.out == [b'a']


# ── the manifest: every entry checked as it arrives ──


def test_a_manifest_entry_maps_to_its_expected_file_and_a_clean_listing_is_accepted():
    m = local._Manifest(0)
    m.feed(_rec('f.txt'))
    m.end()
    assert m.expected() == {'f.txt': ('f', 3, OID)}


@pytest.mark.parametrize('rec', [
    _rec('f.txt', mode='100666'),
    _rec('f.txt', kind='tree'),
    _rec('f.txt', oid='g' * 40),
    b'100644 blob ' + OID.encode() + b' 3\tbad\xff\0',
    _rec('x/../y'),
    _rec('CON'),
], ids=['unknown-mode', 'wrong-kind', 'bad-oid', 'non-utf8-path', 'dotdot', 'device'])
def test_a_manifest_entry_Core_cannot_seed_is_refused(rec):
    with pytest.raises(local.StoreError):
        local._Manifest(0).feed(rec)


def test_a_file_and_a_directory_with_one_path_are_refused():
    m = local._Manifest(0)
    m.feed(_rec('a'))
    with pytest.raises(local.StoreError):
        m.feed(_rec('a/b'))


def test_two_paths_that_differ_only_in_case_are_refused():
    m = local._Manifest(0)
    m.feed(_rec('Readme.md'))
    with pytest.raises(local.StoreError, match='one case-insensitive name'):
        m.feed(_rec('readme.md'))


def test_a_tree_past_the_byte_bound_is_refused(monkeypatch):
    monkeypatch.setattr(local, 'SEED_MAX_BYTES', 5)
    m = local._Manifest(0)
    m.feed(_rec('a', size=3))
    with pytest.raises(local.StoreError, match='past 5 bytes'):
        m.feed(_rec('b', size=3))


def test_a_gitlink_must_carry_no_size_and_is_kept_as_a_directory():
    m = local._Manifest(0)
    m.feed(b'160000 commit %s -\tsub\0' % OID.encode())
    assert m.expected() == {'sub': ('d',)}
    with pytest.raises(local.StoreError):
        local._Manifest(0).feed(b'160000 commit %s 7\tsub\0' % OID.encode())


# ── the sinks that take no output and the blob check ──


def test_fast_import_that_writes_to_stdout_is_refused():
    with pytest.raises(local.StoreError, match='wrote to stdout'):
        local._Silent().feed(b'mark\n')
    local._Silent().end()


def test_a_blob_whose_file_identity_moved_after_the_walk_is_refused(tmp_path):
    f = tmp_path / 'a.txt'
    f.write_bytes(b'abc')
    st = os.stat(f)
    moved = SimpleNamespace(st_dev=st.st_dev, st_ino=st.st_ino + 1, st_size=st.st_size)
    with pytest.raises(local.StoreError, match='changed after the walk'):
        local._blob_id(str(f), 3, local._Deadline('t'), seen=moved)


# ── the import plan: a real workspace ──


def _work(tmp_path):
    work = tmp_path / 'work'
    work.mkdir()
    return work


def _seed(work, *records):
    m = local._Manifest(len(str(work)))
    for rec in records:
        m.feed(rec)
    return m


def test_a_nested_git_directory_in_the_workspace_refuses_the_import(tmp_path):
    work = _work(tmp_path)
    (work / 'sub' / '.git').mkdir(parents=True)
    with pytest.raises(local.StoreError):
        local._import_plan(str(work), _seed(work), local._Deadline('t'))


def test_the_root_git_directory_is_skipped_by_name_and_not_imported(tmp_path):
    work = _work(tmp_path)
    (work / '.git').mkdir()
    (work / 'a.txt').write_bytes(b'abc')
    plan, counts = local._import_plan(str(work), _seed(work), local._Deadline('t'))
    assert [p for _m, p, _o, _s in plan] == ['a.txt']
    assert counts == {'deleted': 0, 'dropped_dirs': 0}


def test_a_hard_linked_file_in_the_workspace_refuses_the_import(tmp_path):
    work = _work(tmp_path)
    (work / 'a.txt').write_bytes(b'abc')
    os.link(str(work / 'a.txt'), str(work / 'b.txt'))
    with pytest.raises(local.StoreError, match='hard-linked'):
        local._import_plan(str(work), _seed(work), local._Deadline('t'))


def test_the_workspace_past_the_byte_bound_refuses_the_import(tmp_path, monkeypatch):
    monkeypatch.setattr(local, 'SEED_MAX_BYTES', 4)
    work = _work(tmp_path)
    (work / 'a.txt').write_bytes(b'0123456789')
    with pytest.raises(local.StoreError, match='past 4 bytes'):
        local._import_plan(str(work), _seed(work), local._Deadline('t'))


def test_an_empty_directory_is_dropped_and_counted(tmp_path):
    work = _work(tmp_path)
    (work / 'empty').mkdir()
    plan, counts = local._import_plan(str(work), _seed(work), local._Deadline('t'))
    assert plan == [] and counts['dropped_dirs'] == 1


def test_a_seeded_gitlink_replaced_by_a_file_refuses_the_import(tmp_path):
    work = _work(tmp_path)
    (work / 'sub').write_bytes(b'x')
    seed = _seed(work, b'160000 commit %s -\tsub\0' % OID.encode())
    with pytest.raises(local.StoreError, match='gitlink sub was changed'):
        local._import_plan(str(work), seed, local._Deadline('t'))


def test_a_file_whose_identity_moved_after_the_plan_is_refused_by_the_stream(tmp_path):
    work = _work(tmp_path)
    (work / 'a.txt').write_bytes(b'abc')
    plan, _ = local._import_plan(str(work), _seed(work), local._Deadline('t'))
    mode, path, oid, (dev, ino, size, p) = plan[0]
    moved = [(mode, path, oid, (dev, ino + 1, size, p))]
    with pytest.raises(local.StoreError, match='changed after the walk'):
        list(local._import_stream(EID, '0' * 40, moved, local._Deadline('t'), {}))


def test_an_import_ref_is_only_built_from_a_real_execution_id():
    assert local.seed_ref(EID).startswith('refs/archeus/exec/')
    with pytest.raises(local.StoreError):
        local.seed_ref('exe-not-an-id')


# ── the byte core of every Git call ──


def test_a_non_finite_timeout_is_refused_before_a_child_starts():
    with pytest.raises(local.StoreError, match='finite timeout'):
        local._stream([sys.executable, '-c', 'pass'], None, dict(os.environ), None, Sink(),
                      float('nan'))


def test_the_stdout_of_a_child_reaches_the_sink_and_the_sink_is_ended():
    sink = Sink()
    local._stream([sys.executable, '-c', 'import sys; sys.stdout.write("abc")'], None,
                  dict(os.environ), None, sink, 60)
    assert bytes(sink.out) == b'abc' and sink.ended


def test_a_child_that_fails_has_its_stderr_capped_in_the_error():
    code = 'import sys; sys.stderr.write("e" * 100000); sys.exit(3)'
    with pytest.raises(local.StoreError, match='git failed') as err:
        local._stream([sys.executable, '-c', code], None, dict(os.environ), None, Sink(), 60)
    assert len(str(err.value)) < 4600


def test_a_child_past_its_deadline_is_killed_and_refused():
    with pytest.raises(local.StoreError, match='ran past its deadline'):
        local._stream([sys.executable, '-c', 'import time; time.sleep(30)'], None,
                      dict(os.environ), None, Sink(), 0.3)


def test_a_sink_that_raises_ends_the_call_with_its_own_error_and_is_aborted():
    sink = Sink(fail=RuntimeError('sink'))
    with pytest.raises(RuntimeError, match='sink'):
        local._stream([sys.executable, '-c', 'import sys; sys.stdout.write("x")'], None,
                      dict(os.environ), None, sink, 60)
    assert sink.aborted
