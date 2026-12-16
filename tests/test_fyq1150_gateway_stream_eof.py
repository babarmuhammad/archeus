"""A gateway stream whose upstream body ends without [DONE] after a data event
is a broken stream (PV-12: mid-stream errors raised, never a complete reply).
Driven off byte buffers and a fake upstream: no network, no real model."""

import io

import pytest

from claude_sessions import gateway


class _Upstream:
    def __init__(self, body):
        self._fp = io.BytesIO(body)
        self.closes = 0

    def readline(self, n=-1):
        return self._fp.readline(n)

    def __iter__(self):
        return iter(self._fp)

    def close(self):
        self.closes += 1


class _Client:
    class connection:
        @staticmethod
        def settimeout(seconds):
            pass

    def __init__(self, body):
        self.wfile = io.BytesIO()
        self._body = body

    def send_response(self, code):
        pass

    def send_header(self, key, value):
        pass

    def end_headers(self):
        pass

    def _upstream_call(self, body, prof):
        return _Upstream(self._body)


TWO_EVENTS = (b'data: {"choices":[{"delta":{"content":"a"}}]}\n\n'
              b'data: {"choices":[{"delta":{"content":"b"}}]}\n\n')
BODY = {'model': 'm', 'messages': []}


def _relay(body):
    client = _Client(body)
    gateway._Handler._stream(client, BODY, {}, {})
    return client.wfile.getvalue()


def test_iter_sse_raises_when_the_body_ends_after_data_without_done():
    with pytest.raises(ConnectionError):
        list(gateway.iter_sse(io.BytesIO(TWO_EVENTS)))


def test_iter_sse_still_finishes_quietly_on_done():
    assert list(gateway.iter_sse(io.BytesIO(TWO_EVENTS + b'data: [DONE]\n\n'))) == [
        {'choices': [{'delta': {'content': 'a'}}]},
        {'choices': [{'delta': {'content': 'b'}}]}]


def test_stream_ending_without_done_after_data_sends_an_error_not_a_normal_finish():
    out = _relay(TWO_EVENTS)
    assert b'event: error\n' in out, 'a cut-off stream was closed as a complete reply'
    assert b'message_delta' not in out
    assert out.index(b'event: error\n') < out.index(b'event: message_stop\n')
    assert out.endswith(b'event: message_stop\ndata: {"type":"message_stop"}\n\n')


def test_stream_ending_with_done_still_finishes_normally():
    out = _relay(TWO_EVENTS + b'data: [DONE]\n\n')
    assert b'event: error' not in out
    assert b'message_delta' in out


def test_stream_ending_without_done_before_any_data_takes_the_existing_path():
    assert _relay(b'') == _relay(b'data: [DONE]\n\n')
    assert b'event: error' not in _relay(b'')


def test_iter_sse_accepts_a_body_that_ends_after_a_finish_reason_without_done():
    body = (b'data: {"choices": [{"delta": {"content": "hi"}}]}\n\n'
            b'data: {"choices": [{"delta": {}, "finish_reason": "stop"}]}\n\n')
    assert len(list(gateway.iter_sse(io.BytesIO(body)))) == 2
