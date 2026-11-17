"""claude_sessions/failover.py `_Handler._open`: when the upstream reply cannot be read (here, a
header line over the http.client limit, raised by getresponse), the HTTP connection that was
already opened must be closed before the error goes up. A fake connection records close();
the host is `.invalid` and nothing connects."""

import http.client

import pytest

from claude_sessions import failover


class _Conn:
    closed = []

    def __init__(self, host, port=None, timeout=None):
        self.host, self.sock = host, None

    def request(self, *args, **kwargs):
        pass

    def getresponse(self):
        raise http.client.HTTPException('got more than 65536 bytes when reading header line')

    def close(self):
        _Conn.closed.append(self.host)


def _handler():
    h = object.__new__(failover._Handler)
    h.command, h.path = 'POST', '/v1/messages'
    h._upstream = lambda prof: 'http://upstream.invalid:9'
    h._fwd_headers = lambda length, prof: {}
    return h


@pytest.mark.xfail(strict=True, reason='failover.py:284-289 _Handler._open: the connection is '
                                       'opened and nothing closes it when getresponse() raises')
def test_a_failed_upstream_reply_closes_the_connection_it_opened(monkeypatch):
    _Conn.closed = []
    monkeypatch.setattr(http.client, 'HTTPConnection', _Conn)
    with pytest.raises(http.client.HTTPException):
        _handler()._open({}, b'{}')
    assert _Conn.closed == ['upstream.invalid']
