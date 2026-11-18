"""claude_sessions/gateway.py _stream: the upstream response must be closed when
the pinger thread cannot start or the translator cannot be built, after the
headers were already written. Codex review item 12 of the int29 sweep. The
upstream is faked and every fake records close().
"""

import urllib.request

import pytest

from claude_sessions import gateway


class _Resp:
    def __init__(self, lines=()):
        self.lines = list(lines)
        self.closes = 0

    def __iter__(self):
        return iter(self.lines)

    def close(self):
        self.closes += 1


class _Wfile:
    def write(self, data):
        return len(data)

    def flush(self):
        pass


class _Handler:
    _upstream_call = gateway._Handler._upstream_call
    _stream = gateway._Handler._stream

    def __init__(self):
        self.wfile = _Wfile()

    def send_response(self, code):
        pass

    def send_header(self, *a):
        pass

    def end_headers(self):
        pass


PROF = {'gateway_target_base_url': 'https://models.invalid/v1', 'gateway_target_api_key': 'k'}
BODY = {'model': 'm', 'max_tokens': 8, 'stream': True, 'messages': [{'role': 'user', 'content': 'hi'}]}


@pytest.mark.xfail(strict=True, reason="gateway.py:600-601: threading.Thread(...).start() runs outside the try/finally that closes resp, so a failed thread start leaves the upstream response open")
def test_stream_closes_the_upstream_response_when_the_pinger_cannot_start(monkeypatch):
    resp = _Resp(lines=[b'data: [DONE]\n'])
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: resp)

    class _NoThread:
        def __init__(self, *a, **k):
            pass

        def start(self):
            raise RuntimeError("can't start new thread")

    monkeypatch.setattr(gateway.threading, 'Thread', _NoThread)
    with pytest.raises(RuntimeError):
        _Handler()._stream(BODY, PROF)
    assert resp.closes == 1


@pytest.mark.xfail(strict=True, reason="gateway.py:602: StreamTranslator(...) runs outside the try/finally that closes resp, so a failed translator build leaves the upstream response open")
def test_stream_closes_the_upstream_response_when_the_translator_cannot_build(monkeypatch):
    resp = _Resp(lines=[b'data: [DONE]\n'])
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: resp)

    def no_translator(model):
        raise MemoryError('no room for a translator')

    monkeypatch.setattr(gateway, 'StreamTranslator', no_translator)
    with pytest.raises(MemoryError):
        _Handler()._stream(BODY, PROF)
    assert resp.closes == 1
