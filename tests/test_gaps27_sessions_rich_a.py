"""Gap probes for get_session_rich_summary in claude_sessions/sessions.py (lines 268-285) and the reader it uses, transcripts.iter_json (transcripts.py lines 37-39).

Probes (file:line in the worktree source):
1 pass          sessions.py:274-275   the first ai-title wins; a later one is ignored.
2 pass          sessions.py:275       the ai-title falls back to 'content' when 'title' is empty.
3 pass          sessions.py:276       a top-level role beats message.role.
4 pass          sessions.py:276       message.role is used when there is no top-level role.
5 pass          sessions.py:278-280   only the first good text per user record is kept, cut to 200 characters.
6 pass          sessions.py:277-281   assistant records and user texts that fail _good_text are skipped.
7 pass          sessions.py:282-283   max_user_msgs=2 returns exactly the first two messages.
8 strict xfail  sessions.py:282-283   max_user_msgs=0 still returns one message: the cap is checked after the append.
9 strict xfail  sessions.py:276       a record whose "message" is a string or null raises AttributeError and aborts the summary.
10 pass         transcripts.py:37-39  a missing transcript gives ('', []).
"""
import json

import pytest

from claude_sessions import sessions as s


def _write(path, rows):
    path.write_text('\n'.join(json.dumps(r) for r in rows) + '\n', encoding='utf-8')


def _user(text):
    return {'type': 'user', 'role': 'user', 'content': text}


def test_first_ai_title_wins(tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [{'type': 'ai-title', 'title': 'First'}, {'type': 'ai-title', 'title': 'Second'}])
    assert s.get_session_rich_summary(str(p)) == ('First', [])


def test_ai_title_falls_back_to_content_when_title_empty(tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [{'type': 'ai-title', 'title': '', 'content': 'Fallback'}])
    assert s.get_session_rich_summary(str(p)) == ('Fallback', [])


def test_top_level_role_beats_message_role(tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [
        {'role': 'assistant', 'message': {'role': 'user'}, 'content': 'assistant says this'},
        {'role': 'user', 'message': {'role': 'assistant'}, 'content': 'top level user wins'},
    ])
    assert s.get_session_rich_summary(str(p)) == ('', ['top level user wins'])


def test_message_role_used_when_no_top_level_role(tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [{'message': {'role': 'user', 'content': [{'type': 'text', 'text': 'nested role works'}]}}])
    assert s.get_session_rich_summary(str(p)) == ('', ['nested role works'])


def test_first_good_text_per_record_kept_and_capped_at_200(tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [
        {'role': 'user', 'content': [
            {'type': 'text', 'text': '<command-name>'},
            {'type': 'text', 'text': 'first good text'},
            {'type': 'text', 'text': 'second good text'},
        ]},
        _user('x' * 300),
    ])
    assert s.get_session_rich_summary(str(p)) == ('', ['first good text', 'x' * 200])


def test_assistant_and_bad_user_text_are_skipped(tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [
        {'role': 'assistant', 'content': 'assistant chatter here'},
        _user('tool use failed here'),
        _user('the real question'),
    ])
    assert s.get_session_rich_summary(str(p)) == ('', ['the real question'])


def test_max_user_msgs_caps_the_returned_list(tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [_user(f'message {n}') for n in ('one', 'two', 'three', 'four')])
    assert s.get_session_rich_summary(str(p), max_user_msgs=2) == ('', ['message one', 'message two'])


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/sessions.py:282-283 the cap is checked after the append, so max_user_msgs=0 still returns one message')
def test_zero_cap_returns_no_messages(tmp_path):
    p = tmp_path / 'a.jsonl'
    _write(p, [_user('a question worth keeping')])
    assert s.get_session_rich_summary(str(p), max_user_msgs=0) == ('', [])


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: claude_sessions/sessions.py:276 obj.get("message", {}).get("role") raises when message is a string or null')
@pytest.mark.parametrize('message', ['just a string', None])
def test_non_dict_message_does_not_abort_summary(tmp_path, message):
    p = tmp_path / 'a.jsonl'
    _write(p, [{'type': 'user', 'message': message}, _user('the next real question')])
    assert s.get_session_rich_summary(str(p)) == ('', ['the next real question'])


def test_missing_transcript_gives_empty_summary(tmp_path):
    assert s.get_session_rich_summary(str(tmp_path / 'gone.jsonl')) == ('', [])
