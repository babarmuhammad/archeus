"""R52 probes for claude_sessions/gui.py (the local HTTP handler's POST body framing)
and paths.py (session folder encoding and directory resolution for request paths).

Strict xfail names the source line it fails on:
  gui.py do_POST  a request framed with Transfer-Encoding: chunked and no
                  Content-Length is read as an empty body and routed, instead of
                  being refused like a body that cannot be framed

Every other probe is a branch no existing test names. The handler is driven as a
recording fake: no socket is opened and no route runs.
"""

import io
import os
from email.message import Message

import pytest

from claude_sessions import gui
from claude_sessions import paths


class _Fake:
    """Just enough of the handler for do_POST up to the route dispatch."""

    def __init__(self, headers, body, path='/nope'):
        self.headers = Message()
        for k, v in headers:
            self.headers[k] = v
        self.rfile = io.BytesIO(body)
        self.path = path
        self.close_connection = False
        self.sent = []

    def _guard(self):
        return True

    def _send(self, code, body=None, **_kw):
        self.sent.append(code)

    def _drain(self, n):
        self.rfile.read(n)


def _post(headers, body):
    h = object.__new__(gui._Handler)
    f = _Fake(headers, body)
    for name in ('headers', 'rfile', 'path', 'close_connection', 'sent'):
        setattr(h, name, getattr(f, name))
    h._guard = f._guard
    h._send = f._send
    h._drain = f._drain
    h.do_POST()
    return h.sent


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='gui.py do_POST:834 treats a chunked body with no Content-Length as an empty object and routes it, instead of refusing the framing')
def test_a_chunked_post_with_no_content_length_is_refused_not_routed_as_empty():
    sent = _post([('Transfer-Encoding', 'chunked')], b'5\r\n{"a":\r\n0\r\n\r\n')
    assert sent[:1] == [400]


@pytest.mark.parametrize('name, value, want', [
    ('UNC share', '\\\\server\\share\\my proj', '--server-share-my-proj'),
    ('drive letter', 'C:\\Users\\me\\app', 'C--Users-me-app'),
    ('spaces and dots', 'C:\\a b.c', 'C--a-b-c'),
])
def test_session_folder_encoding_maps_windows_paths_to_dashes(name, value, want):
    assert paths.encode_component(value) == want


def test_resolve_dir_refuses_a_regular_file_and_a_blank_string(tmp_path):
    f = tmp_path / 'afile.txt'
    f.write_text('x', encoding='utf-8')
    assert paths.resolve_dir(str(f)) == ''
    assert paths.resolve_dir('   ') == ''
    assert paths.resolve_dir(None) == ''


def test_resolve_dir_accepts_a_trailing_separator_and_returns_the_plain_path(tmp_path):
    d = tmp_path / 'proj'
    d.mkdir()
    assert paths.resolve_dir(str(d) + os.sep) == os.path.abspath(str(d))
