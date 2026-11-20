"""R52 owner question 110: _Handler._refuse (bad host, cross-site, missing token) reads a
refused POST's declared body before it replies, and drains up to MAX_DRAIN (8 MiB) of it
before any auth check. The owner decided the pre-auth drain is capped at 64 KiB and the
connection is closed above that.
"""

import io
from http.client import parse_headers

import pytest

from claude_sessions import gui


def _refusing_post(length):
    h = gui._Handler.__new__(gui._Handler)
    h.command = 'POST'
    h.headers = parse_headers(io.BytesIO(b'Content-Length: %d\r\n\r\n' % length))
    body = io.BytesIO(b'x' * length)
    h.rfile = body
    h.close_connection = False
    sent = []
    h._send = lambda code, payload: sent.append(code)
    return h, body, sent


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui.py _refuse drains up to MAX_DRAIN (8 MiB) of a refused POST body "
    "before any auth check and keeps the connection open; owner question 110"))
def test_a_refused_post_drains_at_most_64_kib_and_closes_above_it():
    h, body, sent = _refusing_post(1024 * 1024)
    h._refuse(403, {'error': 'bad host'})
    assert sent == [403]
    assert body.tell() <= 64 * 1024
    assert h.close_connection is True


def test_a_small_refused_post_body_is_drained_and_the_connection_kept():
    h, body, sent = _refusing_post(1000)
    h._refuse(403, {'error': 'bad host'})
    assert sent == [403]
    assert body.tell() == 1000
    assert h.close_connection is False
