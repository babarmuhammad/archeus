"""Pins for four Qwen patch fixes (phase P24, card fyq1305).

T-3314 memory.start_background_refresh: a thread that fails to start must free
its _bg_active slot. T-3315 omniroute.test_live: the HTTPError body is read
under a bound, redacted and closed. T-3316 flowgraph.tail_events: the resume
offset reaches build_events on the uncached arms. T-3317 loops._default_prompt:
loop.md is read under a bound.
"""

import http.client
import urllib.error

import pytest

from archeus.core.redact import redact
from claude_sessions import flowgraph, loops, memory, omniroute


class _FailingThread:
    def __init__(self, *a, **k):
        pass

    def start(self):
        raise RuntimeError("can't start new thread")


def test_failed_thread_start_frees_the_background_refresh_slot(monkeypatch, tmp_path):
    root = memory.os.path.abspath(str(tmp_path))
    monkeypatch.setattr(memory, 'scan_lock_status', lambda p: None)
    monkeypatch.setattr(memory, 'load_memory', lambda p, f: {'entities': [1]})
    monkeypatch.setattr(memory.threading, 'Thread', _FailingThread)
    monkeypatch.setattr(memory, '_bg_active', set())

    assert memory.start_background_refresh(str(tmp_path), 'proj', 'proj') is None
    assert root not in memory._bg_active


class _Body:
    def __init__(self, data):
        self.data = data
        self.reads = []
        self.closed = False

    def read(self, n=-1):
        self.reads.append(n)
        return self.data if n < 0 else self.data[:n]

    def close(self):
        self.closed = True


def _probe_500(monkeypatch, body):
    err = urllib.error.HTTPError('http://127.0.0.1:9/v1/messages', 500, 'Internal Server Error',
                                 http.client.HTTPMessage(), body)

    def fake_urlopen(req, timeout=None):
        raise err

    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake_urlopen)
    return omniroute.test_live('http://127.0.0.1:9', api_key='SYNTHkey')


def test_error_body_is_read_under_a_bound_and_closed(monkeypatch):
    body = _Body(b'{"error":"synthetic router failure"}' + b' ' * 200000)
    ok, used, msg = _probe_500(monkeypatch, body)

    assert (ok, used) == (False, '')
    assert msg.startswith('HTTP 500: {"error":"synthetic router failure"}')
    assert body.reads and all(0 < n <= 4096 for n in body.reads), body.reads
    assert body.closed


def test_error_text_is_still_redacted(monkeypatch):
    raw = 'upstream said: Bearer sk-synthetictoken1234567890abcdef leaked here'
    body = _Body(raw.encode('utf-8'))
    ok, used, msg = _probe_500(monkeypatch, body)

    assert msg == 'HTTP 500: ' + redact(raw)[:200]
    assert 'sk-synthetictoken1234567890abcdef' not in msg


class _File:
    def __init__(self, text):
        self.text = text
        self.sizes = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        self.sizes.append(n)
        return self.text if n < 0 else self.text[:n]


def test_loop_md_is_read_under_a_bound(monkeypatch, tmp_path):
    f = _File('a' * 30000)
    monkeypatch.setattr(loops, 'open', lambda *a, **k: f, raising=False)

    out = loops._default_prompt({'path': str(tmp_path), 'cfgdir': str(tmp_path)})

    assert len(out) == 25000
    assert f.sizes and all(0 < n <= 26000 for n in f.sizes), f.sizes


@pytest.mark.xfail(strict=True, reason=(
    "OWNER: passing offset= into build_events breaks tests/test_fyq351_codex15.py, whose "
    "build_events fake takes no offset kwarg. Recommendation: owner lets that fake accept "
    "offset (then drop this xfail and apply the T-3316 flowgraph hunk)."))
def test_tail_events_passes_resume_offset_on_uncached_arm(monkeypatch, tmp_path):
    big = tmp_path / 'big.jsonl'
    big.write_bytes(b'x' * (flowgraph._TAIL_MEMO_MAX_BYTES + 1))
    seen = []

    def fake_build(path, *, harness='claude', limit=None, offset=0, tail_bytes=None):
        seen.append(offset)
        return iter([])

    monkeypatch.setattr(flowgraph, 'build_events', fake_build)
    out, nxt = flowgraph.tail_events(str(big), 12345)

    assert seen == [12345]
    assert out == [] and nxt == 12345
