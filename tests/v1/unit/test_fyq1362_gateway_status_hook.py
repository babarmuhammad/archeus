"""fyq1362 pins: gateway SSE reader and reply cap, status hook restore path.
Byte buffers and monkeypatched file calls only: no network, no real upstream."""
import contextlib
import io
import json
import os
import sys
import time

import pytest

from claude_sessions import gateway, status_hook


def _iter(body):
    return list(gateway.iter_sse(io.BytesIO(body)))


def test_a_lost_frame_before_done_says_a_frame_was_lost(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    body = b'data: {"choices": [{"delta": {"content": "a"}}]}\n' + b'data: ' + b'x' * 200 + b'\n'
    with pytest.raises(ConnectionError, match='lost a frame'):
        _iter(body)


def test_a_comment_line_over_the_cap_is_not_a_lost_frame(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    assert _iter(b': ' + b'x' * 200 + b'\n') == []


def test_a_data_line_of_exactly_the_cap_is_not_a_lost_frame(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    # a parseable frame (fyq1543: an unparseable one is lost whatever its length)
    line = b'data: {"a":"' + b'x' * 50 + b'"}'
    assert len(line) == 64
    assert _iter(line + b'\ndata: [DONE]\n') == [{'a': 'x' * 50}]


def test_a_data_line_one_byte_over_the_cap_is_a_lost_frame(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    with pytest.raises(ConnectionError):
        _iter(b'data: ' + b'x' * 59 + b'\n')


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a lost frame after the finish_reason chunk still raises, pinned by '
    'tests/test_fyq1316_s2_triage.py::test_an_oversized_sse_line_after_the_finish_chunk_is_a_cut_stream. '
    'Recommendation: keep the raise, a dropped frame after the finish chunk may hold content or usage; '
    'only the message was fixed (r65 F6).'))
def test_a_finished_stream_with_a_lost_frame_ends_normally(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    body = (b'data: {"choices": [{"delta": {"content": "a"}, "finish_reason": "stop"}]}\n'
            b'data: ' + b'x' * 200 + b'\n')
    assert len(_iter(body)) == 1


class _Body:
    def __init__(self, raw):
        self._raw = raw

    def read(self, n=-1):
        return self._raw if n < 0 else self._raw[:n]


class _Upstream:
    def __init__(self, raw):
        self._raw = raw

    def _upstream_call(self, body, prof):
        return contextlib.nullcontext(_Body(self._raw))


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: the non-stream reply shares SSE_MAX_LINE and pins 502 "over 64 bytes" in '
    'tests/test_fyq1328_gateway_omniroute_flow_hook.py. Recommendation: a separate REPLY cap of '
    'at least 4 x SSE_MAX_LINE with a "reply too large" message (r66 F1).'))
def test_a_non_stream_reply_between_the_line_cap_and_a_reply_cap_is_relayed(monkeypatch):
    sent = []
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    monkeypatch.setattr(gateway._proxy, 'write_json', lambda h, code, obj: sent.append((code, obj)))
    gateway._Handler._once(_Upstream(b'{"choices": []}' + b' ' * 100), {'model': 'm'}, {}, {})
    assert sent[0][0] == 200


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: _warn_once clears the set when full, pinned by tests/test_fyq1304_qwen_patches.py '
    'and tests/test_fyq1328_gateway_omniroute_flow_hook.py. Recommendation: once full, stop adding '
    'keys (warn once per key, bounded set) so a request-built key is not said again (r66 F4).'))
def test_a_key_is_said_at_most_once_after_the_warned_set_fills(monkeypatch):
    emitted = []
    monkeypatch.setattr(gateway, '_warned', set())
    monkeypatch.setattr(gateway, '_WARNED_MAX', 3)
    monkeypatch.setattr(gateway, '_emit', emitted.append)
    gateway._warn_once('blk:a', 'line a')
    for k in 'bcde':
        gateway._warn_once('blk:' + k, 'line ' + k)
    gateway._warn_once('blk:a', 'line a')
    assert emitted.count('line a') == 1, emitted


def _seed_state(tmp_path, monkeypatch):
    cfg = tmp_path / 'claude'
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(cfg))
    d = cfg / status_hook.DIRNAME
    d.mkdir(parents=True)
    path = d / 's1.json'
    path.write_text(json.dumps({'state': 'idle', 'ts': time.time()}), encoding='utf-8')
    return path


def _refuse_replace(monkeypatch):
    def refuse(src, dst):
        raise PermissionError(13, 'the file is in use', dst)
    monkeypatch.setattr(status_hook.os, 'replace', refuse)


def _break_state_writes(monkeypatch, modes):
    real_open = open

    def broken(file, mode='r', *a, **k):
        if str(file).endswith('s1.json') and mode in modes:
            raise OSError(28, 'No space left on device')
        return real_open(file, mode, *a, **k)

    monkeypatch.setattr(status_hook, 'open', broken, raising=False)


def test_the_restore_after_a_failed_in_place_write_is_fsynced(tmp_path, monkeypatch):
    path = _seed_state(tmp_path, monkeypatch)
    before = path.read_bytes()
    fsyncs = []
    real_fsync = os.fsync
    monkeypatch.setattr(status_hook.os, 'fsync', lambda fd: (fsyncs.append(fd), real_fsync(fd)))
    _refuse_replace(monkeypatch)
    _break_state_writes(monkeypatch, ('w',))

    with pytest.raises(OSError):
        status_hook.handle({'session_id': 's1', 'hook_event_name': 'Stop'})

    assert len(fsyncs) == 2, 'the restore must be fsynced like the main write'
    assert path.read_bytes() == before


def test_a_failed_restore_with_no_stderr_keeps_the_original_error(tmp_path, monkeypatch):
    _seed_state(tmp_path, monkeypatch)
    _refuse_replace(monkeypatch)
    _break_state_writes(monkeypatch, ('w', 'wb'))
    monkeypatch.setattr(sys, 'stderr', None)

    with pytest.raises(OSError, match='No space'):
        status_hook.handle({'session_id': 's1', 'hook_event_name': 'Stop'})


class _ClosedStderr:
    def write(self, s):
        raise ValueError('I/O operation on closed file')


def test_a_failed_restore_with_a_closed_stderr_keeps_the_original_error(tmp_path, monkeypatch):
    _seed_state(tmp_path, monkeypatch)
    _refuse_replace(monkeypatch)
    _break_state_writes(monkeypatch, ('w', 'wb'))
    monkeypatch.setattr(sys, 'stderr', _ClosedStderr())

    with pytest.raises(OSError, match='No space'):
        status_hook.handle({'session_id': 's1', 'hook_event_name': 'Stop'})
