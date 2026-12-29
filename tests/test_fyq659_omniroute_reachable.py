"""is_reachable closes the HTTP error body it gets back (T-2440 F3).

OWNER pin (T-2440 F2): a 5xx answer is treated as "host answered" today; see the
xfail below. Owner decides whether a gateway 502/503 means the host is dead.
"""

import io
import urllib.error

import pytest

from claude_sessions import omniroute


def _http_error(code, body):
    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, code, 'err', None, body)
    return fake_urlopen


def test_is_reachable_closes_the_error_body(monkeypatch):
    body = io.BytesIO(b'{"error": "nope"}')
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', _http_error(404, body))

    assert omniroute.is_reachable('http://127.0.0.1:1') is True
    assert body.closed


@pytest.mark.xfail(strict=True, reason='OWNER: a 5xx from a gateway may mean the upstream is down; '
                                       'recommendation: only 4xx counts as "host answered"')
def test_is_reachable_false_for_a_gateway_5xx(monkeypatch):
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen',
                        _http_error(502, io.BytesIO(b'bad gateway')))
    assert omniroute.is_reachable('http://127.0.0.1:1') is False
