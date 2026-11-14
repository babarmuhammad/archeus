"""T-1809 (self-carded Haiku probes): claude_sessions/checkpoints.py branches not
pinned by test_gaps6_claude_sessions_checkpoints.py, test_ostyles_checkpoints.py
or test_gaps27_checkpoints_term_a.py.

Each probe names the source lines it leans on in its docstring. The strict xfails
are source defects; each was checked against the source path, the fake seam and
tests/ before it was kept. Filesystem probes use tmp_path, transcripts are either
faked through transcripts.iter_json or written as real files under tmp_path, and
no process, socket or real home directory is touched.
"""

import json
import os
from types import SimpleNamespace

import pytest

from claude_sessions import checkpoints as c, transcripts


def _store(tmp_path, sid='s'):
    folder = tmp_path / 'file-history' / sid
    folder.mkdir(parents=True)
    return folder


def _feed(monkeypatch, records):
    monkeypatch.setattr(transcripts, 'iter_json', lambda *a, **kw: iter(records))


def _edit(name, path):
    return {'type': 'tool_use', 'name': name, 'input': {'file_path': path}}


def _msg(*blocks):
    return {'message': {'content': list(blocks)}}


@pytest.mark.parametrize('sid', [
    '', '.', '..', '../x', 'a/b', 'a b', 'abc\n', '-lead', '_lead', '.hidden', 'é',
])
def test_session_ids_outside_the_plain_form_raise_before_any_disk_read(
        monkeypatch, tmp_path, sid):
    """checkpoints.py:31 _PLAIN_SID and :38-41 _sdir refuse the id; history() at
    :105 reaches _sdir before it looks at the disk or parses the transcript."""
    monkeypatch.setattr(c, '_edited_paths', lambda p: pytest.fail('parsed before the id check'))
    with pytest.raises(ValueError):
        c.history(sid, 'unused.jsonl', str(tmp_path))


@pytest.mark.parametrize('sid', ['a', 'A-b_9', '0'])
def test_plain_session_ids_resolve_under_the_store_dir(tmp_path, sid):
    """checkpoints.py:31 accepts the plain form, :35 store_dir and :41 join the
    session directory under <cfgdir>/file-history."""
    assert c._sdir(sid, str(tmp_path)) == os.path.join(str(tmp_path), 'file-history', sid)


def test_history_without_cfgdir_reads_the_active_config_dir(monkeypatch, tmp_path):
    """checkpoints.py:28 takes config.config_dir and :35 uses it when cfgdir is None;
    :105-121 then resolves the edited path against that store."""
    monkeypatch.setattr(c._c, 'config_dir', str(tmp_path))
    folder = _store(tmp_path)
    (folder / f'{c._key("/proj/f.py")}@v1').write_bytes(b'one')
    monkeypatch.setattr(c, '_edited_paths', lambda p: ['/proj/f.py'])
    got = c.history('s', 'unused.jsonl')
    assert [f['name'] for f in got['files']] == ['f.py']
    assert got['recognised'] is True


def test_a_file_where_the_session_directory_belongs_reads_as_no_store(tmp_path):
    """checkpoints.py:106-107 treats a non-directory at the session path as no store,
    so the caller never parses the transcript or lists a file as a snapshot."""
    (tmp_path / 'file-history').mkdir()
    (tmp_path / 'file-history' / 's').write_bytes(b'not a directory')
    assert c.history('s', 'unused.jsonl', str(tmp_path)) == {
        'recognised': True, 'files': [], 'orphans': 0, 'store': False}


def test_key_is_the_sha256_prefix_of_the_utf8_path():
    """checkpoints.py:44-46 hashes the path encoded as UTF-8 and keeps 16 hex digits.
    The expected values were computed once with hashlib and are pinned here so the
    scheme cannot drift silently."""
    assert c._key('file') == '3b9c358f36f0a31b'
    assert c._key('C:/é/f.txt') == '75c6b8892e251b8d'


def test_version_names_accept_key_lengths_eight_to_sixty_four(tmp_path):
    """checkpoints.py:30 _VER takes 8 to 64 lowercase hex digits before '@v<n>', and
    :49-57 skips every name that does not match."""
    folder = _store(tmp_path)
    for name in ('a' * 7 + '@v1', 'a' * 8 + '@v1', 'b' * 64 + '@v1', 'c' * 65 + '@v1'):
        (folder / name).write_bytes(b'x')
    assert set(c._versions(str(folder))) == {'a' * 8, 'b' * 64}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/checkpoints.py:30 _VER ends in $, which '
                          'matches before a trailing newline; _PLAIN_SID at :31 uses \\Z')
def test_version_name_with_trailing_newline_is_not_a_version(monkeypatch):
    names = ['aaaaaaaa@v1\n']
    monkeypatch.setattr(c, 'os', SimpleNamespace(
        listdir=lambda p: names,
        stat=lambda p: SimpleNamespace(st_size=5, st_mtime=1.0),
        path=os.path))
    assert c._versions('snapshots') == {}


def test_read_version_replaces_invalid_utf8_bytes_instead_of_raising(tmp_path):
    """checkpoints.py:140 opens with errors='replace', so a snapshot that is not
    valid UTF-8 still reads, with one U+FFFD per bad byte."""
    folder = _store(tmp_path)
    (folder / f'{c._key("file")}@v1').write_bytes(b'ok\xff\xfe!')
    assert c.read_version('s', 'file', 1, str(tmp_path)) == 'ok\ufffd\ufffd!'


def test_read_version_limit_zero_is_an_empty_string_and_missing_is_none(tmp_path):
    """checkpoints.py:137-141: an existing snapshot read with limit=0 gives '', not
    None, and a version that does not exist gives None."""
    folder = _store(tmp_path)
    (folder / f'{c._key("file")}@v1').write_bytes(b'content')
    assert c.read_version('s', 'file', 1, str(tmp_path), limit=0) == ''
    assert c.read_version('s', 'file', 2, str(tmp_path), limit=0) is None


def test_read_version_zero_and_negative_versions_are_none(tmp_path):
    """checkpoints.py:136-137 builds '@v0' and '@v-1' from int(v); with no such files on
    disk the isfile check at :137 returns None and nothing is opened."""
    folder = _store(tmp_path)
    (folder / f'{c._key("file")}@v1').write_bytes(b'content')
    assert c.read_version('s', 'file', 0, str(tmp_path)) is None
    assert c.read_version('s', 'file', -1, str(tmp_path)) is None


def test_read_version_keeps_a_byte_order_mark(tmp_path):
    """checkpoints.py:140 reads with encoding='utf-8', which keeps a leading BOM as
    U+FEFF. A snapshot's bytes are the file's bytes, so the BOM is content."""
    folder = _store(tmp_path)
    (folder / f'{c._key("file")}@v1').write_bytes(b'\xef\xbb\xbfx')
    assert c.read_version('s', 'file', 1, str(tmp_path)) == '\ufeffx'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/checkpoints.py:140 open() without '
                          'newline="" translates CRLF to LF, so a snapshot is not its bytes '
                          'and a line-ending-only change diffs as empty')
def test_read_version_keeps_crlf_line_endings(tmp_path):
    folder = _store(tmp_path)
    (folder / f'{c._key("file")}@v1').write_bytes(b'a\r\nb\r\n')
    assert c.read_version('s', 'file', 1, str(tmp_path)) == 'a\r\nb\r\n'


def test_diff_of_identical_snapshots_is_empty(tmp_path):
    """checkpoints.py:146-155: two versions with the same text give no unified-diff
    hunks, so the viewer gets '' rather than a header-only diff."""
    folder = _store(tmp_path)
    for v in (1, 2):
        (folder / f'{c._key("file")}@v{v}').write_bytes(b'same\n')
    assert c.diff_versions('s', 'file', 1, 2, str(tmp_path)) == ''


def test_missing_or_nonexistent_transcript_reads_as_no_edits(tmp_path):
    """checkpoints.py:112 hands the transcript to _edited_paths, which at :80 goes
    through transcripts.iter_json; its open() failure at transcripts.py:36-39 returns
    nothing. With snapshots on disk and no edits parsed, :125 says not recognised and
    :129 counts every snapshot as an orphan."""
    folder = _store(tmp_path)
    (folder / f'{c._key("/a.py")}@v1').write_bytes(b'x')
    (folder / f'{c._key("/b.py")}@v1').write_bytes(b'y')
    assert c.history('s', str(tmp_path / 'missing.jsonl'), str(tmp_path)) == {
        'recognised': False, 'files': [], 'orphans': 2, 'store': True}


def test_crlf_bom_and_truncated_transcript_lines_are_skipped_per_line(tmp_path):
    """checkpoints.py:72-93 with the real transcripts.iter_json: a BOM on the first
    line is stripped (transcripts.py:48), CRLF endings are stripped with the line, and a
    truncated JSON line is dropped (transcripts.py:50-53) while the valid edit before it
    survives."""
    good = json.dumps({'message': {'content': [_edit('Edit', '/a.py')]}}).encode()
    cut = b'{"message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "/b.py"'
    transcript = tmp_path / 'session.jsonl'
    transcript.write_bytes(b'\xef\xbb\xbf' + good + b'\r\n' + cut + b'\r\n')
    assert c._edited_paths(str(transcript)) == ['/a.py']


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/checkpoints.py:81 calls .get on the message '
                          'without checking it is a dict; the caller at gui_api.py:4386 then '
                          'turns the crash into an error string')
def test_edited_paths_skip_records_whose_message_is_not_an_object(monkeypatch):
    _feed(monkeypatch, [{'message': 'plain text'}, _msg(_edit('Edit', '/ok.py'))])
    assert c._edited_paths('synthetic') == ['/ok.py']


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/checkpoints.py:89 calls .get on tool input '
                          'without checking it is a dict; the isinstance guard at :85 shows the '
                          'intent to tolerate malformed blocks')
def test_edited_paths_skip_tool_input_that_is_not_an_object(monkeypatch):
    _feed(monkeypatch, [_msg({'type': 'tool_use', 'name': 'Edit', 'input': '/x.py'},
                             _edit('Edit', '/ok.py'))])
    assert c._edited_paths('synthetic') == ['/ok.py']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/checkpoints.py:89 reads file_path for every '
                          'edit tool; NotebookEdit takes notebook_path (archeus/core/execution/'
                          'canonical.py:32 PATH_FIELD), so notebook edits are never recorded')
def test_notebook_edits_are_read_from_notebook_path(monkeypatch):
    _feed(monkeypatch, [_msg({'type': 'tool_use', 'name': 'NotebookEdit',
                              'input': {'notebook_path': '/nb.ipynb', 'new_source': 'x'}})])
    assert c._edited_paths('synthetic') == ['/nb.ipynb']


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/checkpoints.py:90 accepts any truthy '
                          'file_path; _key at :46 then calls .encode on it and history() raises')
def test_non_string_file_path_is_skipped_not_a_crash(monkeypatch, tmp_path):
    folder = _store(tmp_path)
    (folder / f'{c._key("/ok.py")}@v1').write_bytes(b'x')
    _feed(monkeypatch, [_msg(_edit('Edit', 5))])
    assert c.history('s', 'synthetic', str(tmp_path)) == {
        'recognised': False, 'files': [], 'orphans': 1, 'store': True}


def test_files_with_equal_mtimes_keep_first_touch_order_and_newest_comes_first(monkeypatch):
    """checkpoints.py:123 sorts on the latest mtime, newest first; Python's stable sort
    keeps first-touch order between equal mtimes."""
    mtimes = {'a': 5, 'b': 9, 'c': 9}
    monkeypatch.setattr(c, '_versions', lambda sdir: {
        c._key(p): [(1, '', 1, m)] for p, m in mtimes.items()})
    monkeypatch.setattr(c, '_edited_paths', lambda p: ['c', 'a', 'b'])
    monkeypatch.setattr(c, 'os', SimpleNamespace(path=SimpleNamespace(
        join=os.path.join, basename=os.path.basename, isdir=lambda p: True)))
    got = c.history('s', 'synthetic', '/cfg')
    assert [f['path'] for f in got['files']] == ['c', 'b', 'a']


def test_snapshots_with_no_parsed_edits_are_not_recognised_and_all_orphans(tmp_path):
    """checkpoints.py:111-129: an empty edit list matches nothing, so recognised is
    False and every snapshot is counted as an orphan."""
    folder = _store(tmp_path)
    (folder / f'{c._key("/a.py")}@v1').write_bytes(b'x')
    (folder / f'{c._key("/b.py")}@v2').write_bytes(b'y')
    transcript = tmp_path / 'empty.jsonl'
    transcript.write_text('', encoding='utf-8')
    assert c.history('s', str(transcript), str(tmp_path)) == {
        'recognised': False, 'files': [], 'orphans': 2, 'store': True}
