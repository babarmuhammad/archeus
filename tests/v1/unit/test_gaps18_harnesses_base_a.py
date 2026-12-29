"""T-1584: the stream line reader's long-line and event branches in
`archeus/harnesses/base.py` (666-745): `_quiet`, `_long`, `_unique`, `_event` and the
over-long branch of `_step`. Every stream is made-up text written under tmp_path, and
MAX_LINE is small so the long-line path runs on short data.
"""

import pytest

from archeus.harnesses import base

KEY = b'-----BEGIN OPENSSH PRIVATE KEY-----'
DROPPED = ' [line over 64 bytes dropped]'


@pytest.fixture(autouse=True)
def small_lines(monkeypatch):
    monkeypatch.setattr(base, 'MAX_LINE', 64)


def _step(tmp_path, data, state=None, emit=True):
    path = tmp_path / 'stream.jsonl'
    path.write_bytes(data)
    with open(path, 'rb') as f:
        return base._step(f, state, emit)


def test_long_line_marker_across_read_boundary(tmp_path):
    line = b'x' * 60 + KEY + b'a' * 40 + b'\n'
    assert _step(tmp_path, line, emit=False) == (None, len(line), 'stderr')


def test_long_line_end_rules(tmp_path):
    no_end = b'x' * 100
    assert _step(tmp_path, no_end) is None
    assert _step(tmp_path, no_end, emit=False) is None
    ended = b'x' * 100 + b'\n'
    assert _step(tmp_path, ended, emit=False) == (None, len(ended), None)
    short_unfinished = b'x' * 10
    assert _step(tmp_path, short_unfinished) is None


def test_long_line_escaped_marker_is_detected(tmp_path):
    spelled = (b'\\u002d' * 5 + b'BEGIN OPENSSH PRIVATE KEY' + b'\\u002d' * 5)
    line = b'{"k":"' + spelled + b'"}\n'
    assert len(line) > 64
    assert _step(tmp_path, line, emit=False) == (None, len(line), 'json')


def test_duplicate_field_line_is_stderr():
    assert base._event(b'{"a":1,"a":2}\n', None) == (
        {'type': 'stderr', 'text': '{"a":1,"a":2}'}, None)


def test_event_blank_bom_and_non_object():
    assert base._event(b'   \n', 'json') == (None, 'json')
    assert base._event(b'', None) == (None, None)
    obj, state = base._event('﻿{"a": 1}\n'.encode('utf-8'), None)
    assert obj == {'a': 1} and state is None
    assert base._event(b'[1, "a"]\n', None) == (
        {'type': 'stderr', 'text': '[1, "a"]'}, None)


def test_event_deep_nesting_is_stderr():
    unclosed = '{' * 100000
    assert base._event((unclosed + '\n').encode('ascii'), None) == (
        {'type': 'stderr', 'text': unclosed}, None)
    nested = '[' * 5000 + ']' * 5000
    ev, _ = base._event((nested + '\n').encode('ascii'), None)
    assert ev == {'type': 'stderr', 'text': nested}


def test_quiet_marker_bytes():
    assert base._quiet(b'{"a": "plain"}') is True
    assert base._quiet(b'a ---- b') is False
    assert base._quiet(b'x \\u0041 y') is False


def test_step_long_line_head_rules(tmp_path):
    plain = b'hello ' + b'a' * 100 + b'\n'
    assert _step(tmp_path, plain, emit=False) == (None, len(plain), None)
    assert _step(tmp_path, plain) == (
        {'type': 'stderr', 'text': 'hello' + DROPPED}, len(plain), None)
    assert _step(tmp_path, plain, state='stderr')[0] == {
        'type': 'stderr', 'text': '[redacted]' + DROPPED}
    with_mark = KEY + b' ' + b'a' * 60 + b'\n'
    assert _step(tmp_path, with_mark)[0] == {'type': 'stderr', 'text': '[redacted]' + DROPPED}
