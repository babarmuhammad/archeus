"""T-1786: uncovered branches of claude_sessions/transcript.py and store.py.

Probes, each with the source line it exercises:
1  transcript.py:19-33  a directory passed as the transcript path yields no messages, and page() is empty
2  transcripts.py:41-48 a CRLF transcript yields every record
3  transcripts.py:52-54 a torn last line is dropped and the records before it are kept
4  transcripts.py:37,52 STRICT XFAIL a UTF-8 BOM on the first line silently drops that record
5  transcript.py:46-55  content that is neither a string nor a list of text blocks drops out
6  transcript.py:51     STRICT XFAIL a text block whose text is null raises AttributeError
7  transcript.py:43     STRICT XFAIL a message that is a string raises AttributeError
8  transcript.py:65-82  page() windows concatenate to iter_transcript() across interleaved junk
9  transcript.py:46-62  a 1 MB text line survives intact
10 store.py:62-63       projects_root() with no argument reads config.config_dir

No test here touches the real home: transcripts live under tmp_path and the
config directory is monkeypatched.
"""

import json
import os

import pytest

from claude_sessions import store, transcript


def _row(role, text):
    return json.dumps({'type': role, 'message': {'role': role,
                       'content': [{'type': 'text', 'text': text}]}})


def _tool_row():
    return json.dumps({'type': 'assistant', 'message': {'role': 'assistant',
                       'content': [{'type': 'tool_use', 'name': 'Read'}]}})


def _write(path, text, newline='\n'):
    path.write_bytes(text.replace('\n', newline).encode('utf-8'))
    return path


def _texts(msgs):
    return [(m['role'], m['text']) for m in msgs]


def test_directory_path_yields_no_messages(tmp_path):
    assert transcript.iter_transcript(tmp_path) == []
    assert transcript.page(tmp_path) == {'messages': [], 'offset': 0,
                                         'next_offset': 0, 'more': False}


def test_crlf_transcript_yields_every_record(tmp_path):
    path = _write(tmp_path / 's.jsonl',
                  _row('user', 'hello') + '\n' + _tool_row() + '\n' + _row('assistant', 'answer') + '\n',
                  newline='\r\n')
    assert _texts(transcript.iter_transcript(path)) == [
        ('user', 'hello'), ('assistant', 'answer')]


def test_torn_last_line_is_dropped_and_prefix_kept(tmp_path):
    torn = '{"type":"assistant","message":{"role":"assistant","content":[{"type":"te'
    path = _write(tmp_path / 's.jsonl', _row('user', 'hello') + '\n' + _row('assistant', 'answer') + '\n' + torn)
    assert _texts(transcript.iter_transcript(path)) == [
        ('user', 'hello'), ('assistant', 'answer')]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/transcripts.py:37 opens utf-8 not utf-8-sig '
                          'and :52 json.loads rejects the BOM, so the first record is dropped silently')
def test_bom_on_first_line_keeps_first_record(tmp_path):
    path = tmp_path / 's.jsonl'
    path.write_bytes(b'\xef\xbb\xbf' + _row('user', 'hello').encode('utf-8') + b'\n'
                     + _row('assistant', 'answer').encode('utf-8') + b'\n')
    assert _texts(transcript.iter_transcript(path)) == [
        ('user', 'hello'), ('assistant', 'answer')]


def test_non_text_content_shapes_drop_out(tmp_path):
    rows = [
        json.dumps({'type': 'user', 'message': {'role': 'user', 'content': 42}}),
        json.dumps({'type': 'assistant', 'message': {'role': 'assistant',
                    'content': {'type': 'text', 'text': 'dict not list'}}}),
        json.dumps({'type': 'assistant', 'message': {'role': 'assistant',
                    'content': ['bare string', 7, {'type': 'tool_use', 'name': 'Read'}]}}),
        _row('user', 'kept'),
    ]
    path = _write(tmp_path / 's.jsonl', '\n'.join(rows) + '\n')
    assert _texts(transcript.iter_transcript(path)) == [('user', 'kept')]


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/transcript.py:51 block.get("text", "") returns None '
                          'for {"text": null} and .strip() raises, so one malformed line aborts the viewer')
def test_null_text_block_is_dropped_not_raised(tmp_path):
    null_row = json.dumps({'type': 'assistant', 'message': {'role': 'assistant',
                           'content': [{'type': 'text', 'text': None}]}})
    path = _write(tmp_path / 's.jsonl', null_row + '\n' + _row('user', 'kept') + '\n')
    assert _texts(transcript.iter_transcript(path)) == [('user', 'kept')]


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/transcript.py:43 msg.get runs on a string '
                          '"message" value and raises, so one malformed line aborts the viewer')
def test_string_message_field_is_dropped_not_raised(tmp_path):
    bad = json.dumps({'type': 'user', 'message': 'hi'})
    path = _write(tmp_path / 's.jsonl', bad + '\n' + _row('user', 'kept') + '\n')
    assert _texts(transcript.iter_transcript(path)) == [('user', 'kept')]


def test_page_windows_concatenate_to_full_transcript(tmp_path):
    rows = []
    for i in range(25):
        rows.append(_tool_row())
        rows.append('not json at all')
        rows.append('[]')
        rows.append(_row('user' if i % 2 == 0 else 'assistant', f'm{i}'))
    path = _write(tmp_path / 's.jsonl', '\n'.join(rows) + '\n')

    collected, offset = [], 0
    for _ in range(100):
        window = transcript.page(path, offset, 4)
        collected += window['messages']
        if not window['more']:
            break
        offset = window['next_offset']
    assert len(collected) == 25
    assert collected == transcript.iter_transcript(path)


def test_megabyte_text_line_survives_intact(tmp_path):
    big = 'ab' * 500_000 + 'é'
    path = _write(tmp_path / 's.jsonl', _row('assistant', big) + '\n')
    got = transcript.iter_transcript(path)
    assert len(got) == 1 and got[0]['text'] == big


def test_projects_root_without_argument_reads_config_dir(monkeypatch, tmp_path):
    cfg = tmp_path / 'claude-cfg'
    monkeypatch.setattr(store._c, 'config_dir', str(cfg))
    assert store.projects_root() == os.path.join(str(cfg), 'projects')
