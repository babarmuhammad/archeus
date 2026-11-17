"""R52 int-length sweep of claude_sessions: int() on digit runs that come from outside
input, with no length cap.

CPython 3.11+ (and 3.10.7+ with the backport) refuses to convert a string of more
than 4300 digits to int and raises ValueError. The local interpreter (3.10.6) has
no such limit, so each probe installs the same limit as a shim in the module that
calls int(): a module-level name shadows the builtin, so the probe fails the same
way on every Python. Strict xfails name the source line.
"""

import builtins
import io
from email.message import Message
from types import SimpleNamespace

import pytest

from claude_sessions import gui
from claude_sessions import proxy_base
from claude_sessions import versions

_LIMIT = 4300


def _limited_int(x, *args):
    if isinstance(x, str) and len(x) > _LIMIT:
        raise ValueError('Exceeds the limit (%d digits) for integer string conversion' % _LIMIT)
    return builtins.int(x, *args)


@pytest.fixture
def digit_limit(monkeypatch):
    def install(module):
        monkeypatch.setattr(module, 'int', _limited_int, raising=False)
    return install


# versions.py:114 and :122 (_ver_key orders registry version strings)
@pytest.mark.xfail(strict=True, raises=ValueError, reason='versions.py:114,122 _ver_key calls int() on a digit run with no length cap')
def test_a_version_with_a_five_thousand_digit_run_is_ordered_not_raised(digit_limit):
    digit_limit(versions)
    versions._ver_key('1.' + '9' * 5000)


class _Headers:
    def __init__(self, pairs):
        self.m = Message()
        for k, v in pairs:
            self.m[k] = v

    def items(self):
        return self.m.items()

    def get_all(self, name, default=None):
        return self.m.get_all(name, default)

    def get(self, name, default=None):
        return self.m.get(name, default)


# proxy_base.py:386 (read_body parses Content-Length with int() after an isdigit check only)
@pytest.mark.xfail(strict=True, raises=ValueError, reason='proxy_base.py:386 read_body calls int() on an all-digit Content-Length of any length')
def test_a_body_with_a_five_thousand_digit_content_length_is_refused_not_raised(digit_limit):
    digit_limit(proxy_base)

    class H:
        pass

    h = H()
    h.headers = _Headers([('Content-Length', '9' * 5000)])
    h.rfile = io.BytesIO(b'')
    h.close_connection = False
    h.wfile = io.BytesIO()
    h.send_response = lambda code: setattr(h, 'code', code)
    h.send_header = lambda *_a: None
    h.end_headers = lambda: None
    assert proxy_base.read_body(h, 'probe') is None
    assert h.code in (400, 413)


# gui.py:628 (_refuse parses a Content-Length before a refused POST; added in c65945ba)
@pytest.mark.xfail(strict=True, raises=ValueError, reason='gui.py:628 _refuse calls int() on an all-digit Content-Length of any length before answering the refusal')
def test_a_refused_post_with_a_five_thousand_digit_content_length_is_still_refused(digit_limit):
    digit_limit(gui)
    h = object.__new__(gui._Handler)
    h.headers = Message()
    h.headers['Host'] = 'evil.example:1'
    h.headers['Content-Length'] = '9' * 5000
    h.command = 'POST'
    h.rfile = io.BytesIO(b'')
    h.close_connection = False
    h.server = SimpleNamespace(server_address=('127.0.0.1', 1))
    sent = []
    h._send = lambda code, body=None, **_k: sent.append(code)
    h._drain = lambda n: None
    assert h._guard() is False
    assert sent == [403]
