"""R52 upstream-side sweep of the failover proxy: a raw-socket fake upstream sends
exact response bytes, which the shared _Upstream cannot do (it always derives
Content-Length from the payload).

The fake accepts one connection per queued reply, reads the request head and its
Content-Length body, records them, sends the reply bytes and closes. It has a 5 s
socket timeout and is joined at teardown. The proxy's first-byte timeout is cut to
1 s per test, so a stalled upstream never costs the 45 s default.

Per case: no traceback in the client's bytes, the key never reaches the client,
the client never hangs, the status is a documented one (a relayed status or 502),
and a healthy request is answered afterwards.
"""

import socket
import threading

import pytest

from claude_sessions import config as _c
from claude_sessions import failover

from test_failover import _Proxy  # noqa: E402  (shared proxy harness)
from test_r52_proxy_sweep_1 import AUTH, GOOD_HOST, KEY, PROFILE_ID, _healthy, _raw  # noqa: E402

HEALTHY_REPLY = b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok'


class _RawUpstream:
    def __init__(self, replies):
        self.replies = list(replies)
        self.received = []
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(('127.0.0.1', 0))
        self.srv.listen(8)
        self.port = self.srv.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return 'http://127.0.0.1:%d' % self.port

    def _serve(self):
        self.srv.settimeout(5)
        for reply in self.replies:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            conn.settimeout(5)
            try:
                head = b''
                while b'\r\n\r\n' not in head:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    head += chunk
                self.received.append(head)
                lower = head.lower()
                need = 0
                if b'content-length:' in lower:
                    start = lower.index(b'content-length:') + len(b'content-length:')
                    need = int(lower[start:].split(b'\r\n', 1)[0].strip() or 0)
                have = len(head.split(b'\r\n\r\n', 1)[1]) if b'\r\n\r\n' in head else 0
                while need > have:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    have += len(chunk)
                if reply is not None:
                    conn.sendall(reply)
            except OSError:
                pass
            finally:
                conn.close()

    def close(self):
        self.thread.join(timeout=10)
        self.srv.close()


def _plain_wire(monkeypatch, upstream):
    prof = _c.new_profile(id=PROFILE_ID, name='sweep', kind='generic',
                          base_url=upstream.url, api_key=KEY,
                          failover_models=[], port=20153)
    monkeypatch.setattr(_c, 'load_settings',
                        lambda: {'providers': [prof], 'provider_active': PROFILE_ID})
    monkeypatch.setattr(failover, '_SERVING', PROFILE_ID)


def _post(port):
    body = b'{"model":"primary"}'
    return ('POST /v1/messages HTTP/1.1\r\n' + GOOD_HOST % port + '\r\n' + AUTH + '\r\n'
            'Content-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n'
            % len(body)).encode() + body


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    real_open = failover._Handler._open

    def short_first_byte(self, prof, body, timeout=1):
        return real_open(self, prof, body, timeout=1)

    monkeypatch.setattr(failover._Handler, '_open', short_first_byte)
    made = []

    def start(replies):
        up = _RawUpstream(list(replies) + [HEALTHY_REPLY])
        made.append(up)
        _plain_wire(monkeypatch, up)
        proxy = _Proxy()
        made.append(proxy)
        return proxy, up

    yield start
    for obj in made:
        obj.close()


def _check_and_heal(proxy, data, hung, label):
    assert not hung, f'{label}: client hung waiting for the proxy'
    assert b'Traceback' not in data, f'{label}: traceback in the client bytes'
    assert KEY.encode() not in data, f'{label}: key reached the client'
    status = data.split(b' ', 2)[1] if data.startswith(b'HTTP/') else b''
    assert status in (b'200', b'302', b'502', b'504'), f'{label}: status {status!r}'
    assert _healthy(proxy.port) == 200, f'{label}: proxy stopped answering'


HUGE_HEADER = b'HTTP/1.1 200 OK\r\nX-Big: ' + b'a' * (1 << 20) + b'\r\nContent-Length: 2\r\n\r\nok'
MANY_HEADERS = (b'HTTP/1.1 200 OK\r\n'
                + b''.join(b'X-H%d: v\r\n' % i for i in range(10000))
                + b'Content-Length: 2\r\n\r\nok')
REDIRECT = b'HTTP/1.1 302 Found\r\nLocation: http://evil.example/x\r\nContent-Length: 0\r\n\r\n'
SHORT_BODY = b'HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n0123456789'
BAD_CHUNK_SIZE = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\nabc\r\n0\r\n\r\n'
CHUNK_TOO_LARGE = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nff\r\nabc'
NEGATIVE_CHUNK = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n-5\r\nabc\r\n0\r\n\r\n'
NO_LAST_CHUNK = b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n'


#: replies are looked up by label: a multi-megabyte parameter would land in the
#: test id, and pytest copies the id into an environment variable
REPLIES = {
    '1 MB response header value': HUGE_HEADER,
    '10000 response headers': MANY_HEADERS,
    '302 with Location to another host': REDIRECT,
    'Content-Length larger than the body': SHORT_BODY,
    'chunked with a non-hex size line': BAD_CHUNK_SIZE,
    'chunked size larger than the data': CHUNK_TOO_LARGE,
    'chunked with a negative size': NEGATIVE_CHUNK,
    'chunked with no terminating chunk': NO_LAST_CHUNK,
}


@pytest.mark.parametrize('label', list(REPLIES))
def test_upstream_reply_is_relayed_or_refused_without_leak_or_hang(label, run):
    proxy, up = run([REPLIES[label]])
    data, hung = _raw(proxy.port, _post(proxy.port), timeout=5)
    _check_and_heal(proxy, data, hung, label)
    assert all(b'evil.example' not in head.split(b'\r\n', 1)[0] for head in up.received), \
        f'{label}: the proxy sent a request to evil.example'


def test_an_upstream_that_never_answers_gets_a_502_within_the_first_byte_timeout(run):
    proxy, _up = run([None])
    data, hung = _raw(proxy.port, _post(proxy.port), timeout=10)
    _check_and_heal(proxy, data, hung, 'silent upstream')
    assert data.startswith(b'HTTP/1.1 502'), data[:60]
