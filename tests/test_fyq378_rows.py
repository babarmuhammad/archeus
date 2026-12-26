import os
import socket
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox

from archeus.node import broker_bridge as W
from claude_sessions import brief, lessons, memory

RELAY = 7.0
REQUEST = (b'POST /v1/messages HTTP/1.1\r\nHost: 127.0.0.1:9\r\n'
           b'Authorization: Bearer brk_x\r\nContent-Length: 2\r\n\r\n{}')
REPLY = b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok'


class _Pipe:
    def __init__(self, replies):
        self.replies, self.sent, self.shut = list(replies), b'', False

    def sendall(self, data):
        self.sent += data

    def recv(self, n):
        return self.replies.pop(0) if self.replies else b''

    def shutdown(self, how):
        self.shut = True

    def close(self):
        pass


class _Timer:
    def __init__(self, fn, args, when):
        self.fn, self.args, self.when = fn, args, when

    def start(self):
        if self.when == 'start':
            self.fn(*self.args)

    def cancel(self):
        if self.when == 'cancel':
            self.fn(*self.args)


def _relay(when_each, when_second=None):
    """A timer factory: the relay watchdogs fire as told, the request deadline never does."""
    made = []

    def make(delay, fn, args):
        if delay != RELAY:
            return _Timer(fn, args, None)
        made.append(1)
        when = when_second if len(made) == 2 else when_each
        return _Timer(fn, args, when)
    return make


def _serve_one(pipe, timer):
    b = W.Bridge(lambda: pipe, deadline_s=30.0, relay_idle_s=RELAY, timer=timer)
    b.start(lambda port: None)
    try:
        with socket.create_connection(('127.0.0.1', b.port), timeout=5) as c:
            c.sendall(REQUEST)
            out = b''
            while True:
                chunk = c.recv(65536)
                if not chunk:
                    return out
                out += chunk
    finally:
        b.close()


def test_a_relay_watchdog_that_fires_after_a_chunk_arrived_does_not_cut_it():
    # F3: the watchdog runs in the window between recv returning and its cancel
    pipe = _Pipe([REPLY])
    out = _serve_one(pipe, _relay('cancel'))
    assert out.endswith(b'\r\n\r\nok')


def test_a_relay_that_goes_silent_after_a_chunk_is_still_cut():
    # guard for F3: the watchdog stays per chunk, so a later silent wait is still cut
    pipe = _Pipe([REPLY])
    _serve_one(pipe, _relay(None, when_second='start'))
    assert pipe.shut


def test_the_relay_idle_bound_is_named_in_the_bridge_validation_message():
    # F9
    with pytest.raises(ValueError, match='relay idle'):
        W.Bridge(lambda: None, relay_idle_s=0)


def _lesson(summary):
    return {'type': 'lesson', 'kind': 'error_fix', 'status': 'approved',
            'name': summary, 'summary': summary, 'repo': 'r', 'module': 'm'}


def test_a_failed_suggestion_source_is_not_cached(monkeypatch, tmp_path):
    # F4: a degraded result must be recomputed, not served for the whole TTL
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    calls = []

    def flaky(*_a):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError('lessons unreadable')
        return []
    monkeypatch.setattr(lessons, 'pending_sids', flaky)
    brief.work_suggestions(actual, folder)
    brief.work_suggestions(actual, folder)
    assert len(calls) == 2


def test_a_memory_edit_shows_in_suggestions_without_refresh(monkeypatch, tmp_path):
    # F5: the CLI path calls work_suggestions without refresh after a memory edit
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    brief.work_suggestions(actual, folder)
    mem = memory.load_memory(actual, folder)
    mem['entities'].append(_lesson('null deref in parser'))
    memory.save_memory(actual, folder, mem)
    txts = ' '.join(t for _s, t in brief.work_suggestions(actual, folder))
    assert 'null deref in parser' in txts


@pytest.mark.skipif(os.name != 'nt', reason='case folding is a Windows path rule')
def test_two_spellings_of_one_folder_share_one_suggestions_entry(monkeypatch, tmp_path):
    # F6: the cache must not hold two entries for one folder, or a dismiss clears only one
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    calls = []
    real = lessons.pending_sids
    monkeypatch.setattr(lessons, 'pending_sids',
                        lambda *a: calls.append(1) or real(*a))
    brief.work_suggestions(actual, folder)
    brief.work_suggestions(actual.swapcase(), folder)
    assert len(calls) == 1


def test_an_expired_suggestions_entry_is_evicted_on_the_next_write(monkeypatch, tmp_path):
    # F7: keys of folders never visited again must not pile up
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    gone = ('gone', '', 0)
    brief._suggestions_cache[gone] = (0.0, None, [])
    brief.work_suggestions(actual, folder)
    assert gone not in brief._suggestions_cache
