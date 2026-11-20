"""Owner question 89 (fyq17): `failover._Handler._relay` copies upstream response headers
verbatim, so an upstream that echoes the profile key in a header hands it back to the
client. The client holds the key already, but the relayed header should not carry it.
Bodies are untouched by decision. Strict xfail: fails under --runxfail for the reason in
its marker. The key is built from fragments so no literal credential sits in this file.
"""

import pytest

from claude_sessions import config as _c
from claude_sessions import failover

KEY = 'pk-' + 'Qx9Lm2Pz7Rt4Vb8Nw3Kd'


class _Resp:
    status = 200

    def getheader(self, name):
        return '5'

    def getheaders(self):
        return [('Content-Type', 'application/json'), ('X-Upstream-Echo', 'key=' + KEY)]

    def read(self, n):
        return b''


class _Conn:
    sock = None

    def close(self):
        pass


class _Client:
    close_connection = False

    def __init__(self):
        self.sent = []
        self.wfile = type('W', (), {'write': lambda self, b: len(b), 'flush': lambda self: None})()

    def send_response(self, code):
        pass

    def send_header(self, k, v):
        self.sent.append((k, v))

    def end_headers(self):
        pass


@pytest.mark.xfail(strict=True, reason='failover._relay copies an upstream response header '
                   'value unchanged (failover.py:309-314), so an upstream that echoes the '
                   'profile key returns it to the client')
def test_relay_redacts_the_profile_key_in_relayed_headers(monkeypatch):
    monkeypatch.setattr(failover, '_SERVING', 'p1')
    monkeypatch.setattr(_c, 'provider_profile',
                        lambda pid, s=None: {'id': 'p1', 'api_key': KEY} if pid == 'p1' else None)
    client = _Client()
    failover._Handler._relay(client, _Resp(), _Conn(), {})
    assert all(KEY not in v for _k, v in client.sent), client.sent
    assert ('Content-Type', 'application/json') in client.sent
