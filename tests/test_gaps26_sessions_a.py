"""T-1756: claude_sessions/sessions.py gap probes at branch pv20-fxk1.

Probes (file:line are in the worktree source):
1 strict xfail  sessions.py:161-163  OSError path returns dict(_EMPTY_STATS), a shallow copy, so the list and dict values are shared with the module default.
2 strict xfail  sessions.py:28, 224  a user text block with "text": null raises in _extract_texts and aborts the whole transcript parse.
3 strict xfail  sessions.py:236-237  an assistant record with "model": null raises on model.startswith and aborts the parse.
4 strict xfail  sessions.py:23, 224  a user record with "message": null raises on .get and aborts the parse.
5 strict xfail  sessions.py:461-468  a UTF-8 BOM on the first line hides the sdk-cli marker, so an archeus-internal session is listed as a user session.
6 strict xfail  sessions.py:493-504  _scan_claude lists a directory named like a transcript (x.jsonl) as a session.
7 pass          sessions.py:549-562  project_session_folders dedupes a differently spelled path to the same folder.

Not repeated (already pinned): the five-line sdk-cli window and malformed marker lines (test_gaps11_sessions_b.py), the
newest-first sid-descending order, indented '#' lines in add-dirs.txt (test_gaps6_claude_sessions_sessions_b.py:150 pins
them as directories, so that premise is wrong and was dropped), and malformed top-level messages that are not role-tagged
(test_gaps6_claude_sessions_sessions_a.py:165).

Every path is under tmp_path. The stats disk cache and the harness dispatch are faked, so no real home directory is read.
"""

import json

import pytest

from claude_sessions import sessions as s, stats


SDK = json.dumps({'type': 'user', 'entrypoint': 'sdk-cli'})
CLI = json.dumps({'type': 'user', 'entrypoint': 'cli', 'message': 'hi'})


def _write(path, rows):
    lines = [r if isinstance(r, str) else json.dumps(r) for r in rows]
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')


@pytest.fixture
def fake_parse(monkeypatch):
    disk = {}
    monkeypatch.setattr(s, '_info_cache', {})
    monkeypatch.setattr(stats, '_load_disk_cache', lambda: disk)
    monkeypatch.setattr(stats, '_cache_dirty', False)
    monkeypatch.setattr(s._harnesses, 'of_path', lambda p: {'id': 'claude'})
    monkeypatch.setattr(
        s._harnesses, 'impl',
        lambda kind, hid: s._scan_claude if kind == 'scan' else s._fold_claude)
    return disk


@pytest.mark.xfail(strict=True, reason=(
    'sessions.py:163 returns dict(_EMPTY_STATS), a shallow copy: the models list and '
    'usage_by_model dict are shared with the module default, so one caller mutating its '
    'result corrupts every later empty result. Cold parse (sessions.py:176-177) rebuilds '
    'them and is not affected.'))
def test_missing_file_stats_do_not_share_mutable_fields(fake_parse, monkeypatch, tmp_path):
    import copy
    monkeypatch.setattr(s, '_EMPTY_STATS', copy.deepcopy(s._EMPTY_STATS))
    a = s._parse_session(str(tmp_path / 'missing-a.jsonl'))
    a['models'].append('leaked')
    a['usage_by_model']['leaked'] = {'in': 1}
    b = s._parse_session(str(tmp_path / 'missing-b.jsonl'))
    assert b['models'] == [] and b['usage_by_model'] == {}
    assert s._EMPTY_STATS['models'] == [] and s._EMPTY_STATS['usage_by_model'] == {}


@pytest.mark.xfail(strict=True, reason=(
    'sessions.py:28 calls .strip() on a text block whose "text" is null (None), so '
    '_extract_texts raises AttributeError from _fold_claude (sessions.py:224) and the whole '
    'transcript parse, and the folder scan with it, aborts. Premise: a malformed record '
    'must not poison the replay (test_gaps6_claude_sessions_sessions_a.py:165).'))
def test_user_text_block_with_null_text_does_not_abort_parse(fake_parse, tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [{'role': 'user', 'content': [{'type': 'text', 'text': None}]},
               {'role': 'user', 'content': 'real question here'}])
    got = s._parse_session(str(p))
    assert got['preview'] == 'real question here' and got['count'] == 2


@pytest.mark.xfail(strict=True, reason=(
    'sessions.py:237 calls model.startswith on the raw "model" value; a null model '
    '(None) raises AttributeError from _fold_claude (sessions.py:224), aborting the parse. '
    'Premise: a malformed record must not poison the replay.'))
def test_assistant_null_model_does_not_abort_parse(fake_parse, tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [{'message': {'role': 'assistant', 'model': None,
                            'usage': {'input_tokens': 5}}},
               {'role': 'user', 'content': 'real question here'}])
    got = s._parse_session(str(p))
    assert got['preview'] == 'real question here' and got['count'] == 2
    assert got['models'] == []


@pytest.mark.xfail(strict=True, reason=(
    'sessions.py:23 does obj.get("message", {}).get(...); a user record whose "message" '
    'is null (None) makes .get raise AttributeError from _fold_claude (sessions.py:224), '
    'aborting the parse. Premise: a malformed record must not poison the replay.'))
def test_user_record_with_null_message_does_not_abort_parse(fake_parse, tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [{'role': 'user', 'message': None},
               {'role': 'user', 'content': 'real question here'}])
    got = s._parse_session(str(p))
    assert got['preview'] == 'real question here' and got['count'] == 2


@pytest.mark.xfail(strict=True, reason=(
    'sessions.py:461 opens the transcript as plain utf-8, so a BOM stays on the first line; '
    'json.loads (sessions.py:468) rejects it and the sdk-cli marker is missed, so an '
    'archeus-internal session is listed. Premise: the codebase reads JSON with utf-8-sig '
    '(jsonstore.py:35, plan_execute.py:76).'))
def test_bom_on_first_line_does_not_hide_sdk_marker(tmp_path):
    p = tmp_path / 'bom.jsonl'
    p.write_bytes(('﻿' + SDK + '\n' + CLI + '\n').encode('utf-8'))
    assert s.is_internal_session(str(p)) is True


@pytest.mark.xfail(strict=True, reason=(
    'sessions.py:493-504 lists every name ending in .jsonl without an isdir check. A '
    'directory called ghost.jsonl becomes a session row. Premise: scan_sessions docstring '
    '(sessions.py:481-484) says the sessions are the .jsonl files in the folder.'))
def test_directory_named_like_a_transcript_is_not_a_session(fake_parse, tmp_path):
    _write(tmp_path / 'keep.jsonl', [CLI])
    (tmp_path / 'ghost.jsonl').mkdir()
    rows = s._scan_claude(str(tmp_path))
    assert [sid for _m, sid, _p, _c in rows] == ['keep']


def test_project_folders_dedupe_a_spelling_of_the_same_folder(monkeypatch, tmp_path):
    proj = tmp_path / 'home' / 'proj-enc'
    proj.mkdir(parents=True)
    other = tmp_path / 'other-home' / 'proj-enc'
    other.mkdir(parents=True)
    spelled = str(proj / '..' / 'proj-enc')
    monkeypatch.setattr(s, 'account_folders_for',
                        lambda enc: [('same', spelled), ('other', str(other))])
    assert s.project_session_folders(str(proj)) == [str(proj), str(other)]
