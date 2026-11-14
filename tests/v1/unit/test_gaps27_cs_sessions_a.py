"""T-1896: claude_sessions/sessions.py probes (gaps27 cs-sessions A), worktree archeus-fxy9.

Source slice: _scan_claude (sessions.py:510-527), _parse_session and the disk-cache
hit (119-188), _fold_claude (195-257), get_session_info and get_session_title
(260-268), load_name / save_name (307-323), load_tags / save_tags (362-383),
the session-agents and session-providers records (386-441), and the recent-session
store (593-639). Name-scan consumers used as evidence: session_menu.py:351-352,
gui.py:114, context_inject.py:47.

Pinned already and not repeated here: test_gaps26_sessions_a.py (null text,
null model, null message, directory named x.jsonl), test_gaps11_sessions_b.py
(sdk-cli window, unreadable transcript), test_gaps16_sessions_a.py (recent store
merge, skip and corrupt shapes), test_gaps24_stats_a.py (null usage in a cache
entry), test_gaps27_cs_session_menu_a.py (delete and rename paths, title escapes
in the row).

Probes:
 pass     BOM on the first line and CRLF endings: every message counted
 pass     invalid UTF-8 inside a line: that line dropped, the rest counted
 pass     non-object JSON lines (list, number, string, null, bool) skipped
 pass     a 300 KB user message: preview capped at 200 characters
 pass     a transcript with a future mtime: newest first, age reads as 'now'
 pass     stray files in the project folder (notes.txt, 'my file.name', tags.json,
          extra-paths.txt, abc.name) are not sessions
 pass     load_name on a missing or directory-shaped .name returns ''
 pass     save_name replaces a name, an empty name removes it
 pass     save_tags, save_session_agents, save_session_provider refuse to overwrite
          an unparseable or wrong-shaped record
 xfail    sessions.py:525      a transcript stem that is not an encoded id ('x.y',
                               'my session', '') is listed, then every name lookup
                               raises ValueError
 xfail    sessions.py:632      a recent-session entry with a non-encoded session_id or
                               encoded_name raises out of load_recent_sessions
 xfail    sessions.py:137-141  a disk-cache entry with title None or a non-int count
                               is served as-is, breaking get_session_title and
                               get_session_info's return types
"""

import json
import os
import time

import pytest

from claude_sessions import config, sessions as s, stats, store


USER = json.dumps({'type': 'user', 'message': {'role': 'user', 'content': 'Please fix the parser now'}})
ASSISTANT = json.dumps({'type': 'assistant', 'message': {
    'role': 'assistant', 'model': 'claude-opus-5', 'content': [{'type': 'text', 'text': 'ok'}]}})


@pytest.fixture
def fake_parse(monkeypatch):
    disk = {}
    monkeypatch.setattr(s, '_info_cache', {})
    monkeypatch.setattr(stats, '_load_disk_cache', lambda: disk)
    monkeypatch.setattr(stats, '_cache_dirty', False)
    monkeypatch.setattr(s._harnesses, 'of_path', lambda p: {'id': 'claude'})
    dispatch = {'scan': s._scan_claude, 'fold': s._fold_claude,
                'transcript_path': store._transcript_claude}
    monkeypatch.setattr(s._harnesses, 'impl', lambda kind, hid: dispatch[kind])
    return disk


def _write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _write_lines(path, lines):
    _write_bytes(path, ('\n'.join(lines) + '\n').encode('utf-8'))


def test_bom_and_crlf_transcript_counts_every_message(fake_parse, tmp_path):
    f = tmp_path / 'proj' / 'abc.jsonl'
    _write_bytes(f, b'\xef\xbb\xbf' + USER.encode() + b'\r\n' + ASSISTANT.encode() + b'\r\n')
    assert s.get_session_info(str(f)) == ('Please fix the parser now', 2)


def test_invalid_utf8_line_is_dropped_and_the_rest_counted(fake_parse, tmp_path):
    f = tmp_path / 'proj' / 'abc.jsonl'
    bad = b'{"type":"user", \xff\xfe'
    _write_bytes(f, USER.encode() + b'\n' + bad + b'\n' + ASSISTANT.encode() + b'\n')
    assert s.get_session_info(str(f)) == ('Please fix the parser now', 2)


def test_non_object_json_lines_are_skipped(fake_parse, tmp_path):
    f = tmp_path / 'proj' / 'abc.jsonl'
    _write_lines(f, ['[1, 2]', '42', '"text"', 'null', 'true', USER])
    assert s.get_session_info(str(f)) == ('Please fix the parser now', 1)


def test_huge_user_message_is_capped_for_the_preview(fake_parse, tmp_path):
    f = tmp_path / 'proj' / 'abc.jsonl'
    big = json.dumps({'type': 'user', 'message': {'role': 'user', 'content': 'x' * 300_000}})
    _write_lines(f, [big])
    preview, count = s.get_session_info(str(f))
    assert count == 1
    assert preview == 'x' * 200


def test_future_mtime_sorts_first_and_ages_as_now(fake_parse, tmp_path):
    folder = tmp_path / 'proj'
    _write_lines(folder / 'now.jsonl', [USER])
    _write_lines(folder / 'later.jsonl', [USER])
    future = time.time() + 3 * 86400
    os.utime(folder / 'later.jsonl', (future, future))
    rows = s.scan_sessions(str(folder))
    assert [r[1] for r in rows] == ['later', 'now']
    assert s.format_age(future) == 'now  '


def test_stray_files_in_the_project_folder_are_not_sessions(fake_parse, tmp_path):
    folder = tmp_path / 'proj'
    _write_lines(folder / 'abc.jsonl', [USER])
    _write_bytes(folder / 'abc.name', b'Named')
    _write_bytes(folder / 'notes.txt', b'hello')
    _write_bytes(folder / 'my file.name', b'stray')
    _write_bytes(folder / 'readme.jsonl.bak', b'{}\n')
    _write_bytes(folder / 'tags.json', b'{}')
    _write_bytes(folder / 'extra-paths.txt', b'C:\\x\n')
    assert [r[1] for r in s.scan_sessions(str(folder))] == ['abc']


def test_load_name_is_empty_for_a_missing_or_directory_shaped_name(tmp_path):
    folder = tmp_path / 'proj'
    folder.mkdir()
    assert s.load_name(str(folder), 'abc') == ''
    (folder / 'abc.name').mkdir()
    assert s.load_name(str(folder), 'abc') == ''


def test_save_name_replaces_then_empty_name_removes(tmp_path):
    folder = tmp_path / 'proj'
    folder.mkdir()
    s.save_name(str(folder), 'abc', 'First')
    s.save_name(str(folder), 'abc', 'Second')
    assert s.load_name(str(folder), 'abc') == 'Second'
    s.save_name(str(folder), 'abc', '')
    assert not (folder / 'abc.name').exists()


@pytest.mark.parametrize('content', [b'{broken', b'[1, 2]'])
def test_save_tags_refuses_to_overwrite_an_unparseable_or_wrong_shape_file(tmp_path, content):
    folder = tmp_path / 'proj'
    _write_bytes(folder / 'tags.json', content)
    assert s.save_tags(str(folder), {'abc': ['x']}) is False
    assert (folder / 'tags.json').read_bytes() == content


def test_session_agents_and_providers_refuse_a_corrupt_record(tmp_path):
    folder = tmp_path / 'proj'
    _write_bytes(folder / 'session-agents.json', b'{broken')
    _write_bytes(folder / 'session-providers.json', b'[]')
    assert s.save_session_agents(str(folder), 'abc', ['a']) is False
    assert s.save_session_provider(str(folder), 'abc', 'omni') is False
    assert (folder / 'session-agents.json').read_bytes() == b'{broken'
    assert (folder / 'session-providers.json').read_bytes() == b'[]'


@pytest.mark.xfail(strict=True, reason=(
    "sessions.py:525 _scan_claude takes f[:-6] with no is_encoded gate, so a stem "
    "that is not an encoded id is listed; session_menu.py:352 and gui.py:114 then call "
    "store.transcript_path(folder, sid), which raises ValueError (store.py:96-98), "
    "aborting the name scan"))
@pytest.mark.parametrize('stem', ['x.y', 'my session', ''])
def test_every_listed_session_id_is_one_the_store_accepts(fake_parse, tmp_path, stem):
    folder = tmp_path / 'proj'
    _write_lines(folder / (stem + '.jsonl'), [USER])
    for _mtime, sid, _preview, _count in s.scan_sessions(str(folder)):
        assert store.is_encoded(sid), sid
        store.transcript_path(str(folder), sid)


@pytest.mark.xfail(strict=True, reason=(
    "sessions.py:632 calls store.session_file without a guard, so an entry whose "
    "session_id or encoded_name is not an encoded id raises ValueError out of "
    "load_recent_sessions instead of being skipped (store.py:70-74, 182-187)"))
@pytest.mark.parametrize('bad_sid, bad_enc', [('../x', 'C-work-a'), ('good', 'a/b')])
def test_recent_store_skips_an_entry_that_is_not_an_encoded_id(monkeypatch, tmp_path, bad_sid, bad_enc):
    acct = tmp_path / 'acct'
    proj = tmp_path / 'proj'
    proj.mkdir()
    good_sess = store.session_file(str(acct), 'C-work-a', 'good')
    os.makedirs(os.path.dirname(good_sess))
    open(good_sess, 'w', encoding='utf-8').close()
    last = tmp_path / 'last-session.json'
    now = time.time()
    entries = [
        {'project_path': str(proj), 'encoded_name': bad_enc, 'session_id': bad_sid,
         'timestamp': now, 'cfgdir': str(acct)},
        {'project_path': str(proj), 'encoded_name': 'C-work-a', 'session_id': 'good',
         'timestamp': now - 1, 'cfgdir': str(acct)},
    ]
    last.write_text(json.dumps(entries), encoding='utf-8')
    monkeypatch.setattr(s, 'last_session_file', str(last))
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [])
    assert [e['session_id'] for e in s.load_recent_sessions(5)] == ['good']


@pytest.mark.xfail(strict=True, reason=(
    "sessions.py:137-141 _disk_cache_hit checks only the key list and the key set of "
    "'stats', so a cached entry whose title or count has the wrong type is served as-is "
    "and get_session_title / get_session_info return None or a str (sessions.py:266-268, 260-263)"))
@pytest.mark.parametrize('field, bad', [('title', None), ('count', '5'), ('count', float('nan'))])
def test_a_disk_cache_entry_with_a_wrong_typed_field_is_not_served(fake_parse, tmp_path, field, bad):
    f = tmp_path / 'proj' / 'abc.jsonl'
    _write_lines(f, [USER])
    st = os.stat(f)
    stats_obj = dict(s._EMPTY_STATS)
    stats_obj[field] = bad
    fake_parse[str(f)] = {'key': [st.st_mtime_ns, st.st_size, s._STATS_SCHEMA], 'stats': stats_obj}
    title = s.get_session_title(str(f))
    _preview, count = s.get_session_info(str(f))
    assert isinstance(title, str)
    assert isinstance(count, int)
