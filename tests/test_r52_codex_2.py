"""Codex r52 finding 4: claude_sessions/gui.py Handler._refuse (line 634) takes a
POST's Content-Length with str.isdigit(), which accepts non-ASCII digits such as
U+00B2, and then calls int() on it, which raises ValueError. An unauthenticated
POST carrying that Content-Length must get the 403, not a dropped connection.
"""

import http.client
import threading

from claude_sessions import gui


_server = None
_port = None


def setup_module(module):
    global _server, _port
    _server = gui.make_server(0)
    _port = _server.server_address[1]
    threading.Thread(target=_server.serve_forever, daemon=True).start()


def teardown_module(module):
    _server.shutdown()
    _server.server_close()


def _post_with_length(value):
    conn = http.client.HTTPConnection('127.0.0.1', _port, timeout=10)
    try:
        conn.putrequest('POST', '/api/state', skip_host=True, skip_accept_encoding=True)
        conn.putheader('Host', '127.0.0.1:%d' % _port)
        conn.putheader('Content-Length', value)
        conn.endheaders()
        return conn.getresponse().status
    finally:
        conn.close()


def test_a_posts_ascii_content_length_without_token_is_refused_403():
    assert _post_with_length('0') == 403


def test_a_content_length_of_superscript_two_is_refused_403():
    assert _post_with_length(chr(0xB2)) == 403
