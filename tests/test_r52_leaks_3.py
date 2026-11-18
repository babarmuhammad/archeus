"""Unclosed-handle follow-ups from the Codex review of int29: failover._open must
close its connection when the send or the timeout setup fails, and audit_site
must close an HTTPError that urlopen raised before retrying. The network is
faked; the fakes record close().
"""

import http.client
import importlib.util
import socket
import types
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from claude_sessions import failover

ROOT = Path(__file__).resolve().parent.parent


class _Sock:
    def __init__(self, fail=None):
        self.fail = fail

    def settimeout(self, timeout):
        if self.fail is not None:
            raise self.fail


class _Conn:
    request_fail = None
    sock_fail = None
    made = []

    def __init__(self, host, port, timeout=None):
        self.sock = None
        self.closed = False
        _Conn.made.append(self)

    def request(self, *a, **k):
        if _Conn.request_fail is not None:
            raise _Conn.request_fail
        self.sock = _Sock(_Conn.sock_fail)

    def getresponse(self):
        return object()

    def close(self):
        self.closed = True


@pytest.fixture
def conns(monkeypatch):
    _Conn.made = []
    _Conn.request_fail = None
    _Conn.sock_fail = None
    monkeypatch.setattr(http.client, 'HTTPConnection', _Conn)
    return _Conn


def _handler():
    return types.SimpleNamespace(
        _upstream=lambda prof: 'http://models.invalid',
        command='POST', path='/v1/messages',
        _fwd_headers=lambda n, prof: {})


@pytest.mark.xfail(strict=True, reason="failover.py:285: conn.request sits outside the try in _open, so a failed send leaves the connection open")
def test_open_closes_the_connection_when_the_send_fails(conns):
    conns.request_fail = OSError('reset while sending')
    with pytest.raises(OSError):
        failover._Handler._open(_handler(), {}, b'{}')
    assert conns.made and conns.made[0].closed


@pytest.mark.xfail(strict=True, reason="failover.py:287-288: conn.sock.settimeout sits outside the try in _open, so a failed settimeout leaves the connection open")
def test_open_closes_the_connection_when_the_timeout_setup_fails(conns):
    conns.sock_fail = OSError('bad socket')
    with pytest.raises(OSError):
        failover._Handler._open(_handler(), {}, b'{}')
    assert conns.made and conns.made[0].closed


class _Body:
    def __init__(self):
        self.closes = 0

    def close(self):
        self.closes += 1


class _Resp:
    def __init__(self, fail_read=None):
        self.fail_read = fail_read
        self.closes = 0

    def read(self, n=-1):
        if self.fail_read is not None:
            raise self.fail_read
        return b'<'

    def close(self):
        self.closes += 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


@pytest.fixture
def audit(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('audit_site_r52_leaks_3', ROOT / 'tools' / 'audit_site.py')
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    (tmp_path / '.next').mkdir()
    monkeypatch.setattr(audit, 'WWW', str(tmp_path))

    class _Proc:
        def __init__(self, *a, **k):
            pass

        def poll(self):
            return None

        def kill(self):
            pass

    class _Sock:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def bind(self, addr):
            pass

        def getsockname(self):
            return ('127.0.0.1', 4321)

    import subprocess
    import time
    monkeypatch.setattr(subprocess, 'Popen', _Proc)
    monkeypatch.setattr(socket, 'socket', _Sock)
    monkeypatch.setattr(time, 'sleep', lambda s: None)
    return audit


@pytest.mark.xfail(strict=True, reason="tools/audit_site.py:239-243: an HTTPError raised by urlopen itself is retried without close, so its body stays open")
def test_serve_www_closes_the_http_error_it_retries(monkeypatch, audit):
    body = _Body()
    refused = urllib.error.HTTPError('http://127.0.0.1:4321/', 503, 'starting', {}, body)
    answers = iter([refused, _Resp()])

    def urlopen(url, timeout=None):
        item = next(answers)
        if isinstance(item, BaseException):
            raise item
        return item

    monkeypatch.setattr(urllib.request, 'urlopen', urlopen)
    audit._serve_www()
    assert body.closes == 1
