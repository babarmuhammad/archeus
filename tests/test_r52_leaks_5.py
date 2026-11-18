"""claude_sessions/failover.py _relay: the upstream connection must be closed when
the client is gone before the response headers are written. Codex review of the
leak fixes: the header writes run before the try/finally that closes conn, so a
BrokenPipeError there left the upstream connection open. The client and the
upstream are faked; every fake records close().
"""

import types

import pytest

from claude_sessions import failover


class _Resp:
    status = 200

    def getheader(self, name):
        return '5'

    def getheaders(self):
        return [('Content-Type', 'application/json')]

    def read(self, n):
        return b''


class _Conn:
    sock = None

    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


class _Client:
    def __init__(self, header_error):
        self.header_error = header_error
        self.close_connection = False
        self.wfile = types.SimpleNamespace(write=lambda b: len(b), flush=lambda: None)

    def send_response(self, code):
        if self.header_error is not None:
            raise self.header_error

    def send_header(self, k, v):
        pass

    def end_headers(self):
        pass


@pytest.mark.xfail(strict=True, reason="failover.py:306-322: the response headers are written before the try/finally in _relay (:322) that closes conn, so a client gone at header time leaves the upstream connection open")
def test_relay_closes_the_upstream_when_the_client_is_gone_before_the_headers(monkeypatch):
    conn = _Conn()
    client = _Client(BrokenPipeError('client went away'))
    with pytest.raises(BrokenPipeError):
        failover._Handler._relay(client, _Resp(), conn, {})
    assert conn.closed


def test_relay_closes_the_upstream_after_a_clean_relay():
    conn = _Conn()
    client = _Client(None)
    failover._Handler._relay(client, _Resp(), conn, {})
    assert conn.closed
