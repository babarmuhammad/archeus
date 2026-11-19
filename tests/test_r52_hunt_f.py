"""Strict xfail probes from the GUI front-end and server defect hunt (hunt F).

Each probe states correct behaviour and fails today for the reason in its
reason string. A probe that starts passing is a signal to flip it to a plain test.
"""

import http.client
import threading
import urllib.parse

import pytest

from harness import Sandbox  # noqa: E402
from claude_sessions import gui


def _get(port, path):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    try:
        conn.request('GET', path, headers={'Host': '127.0.0.1:%d' % port})
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


@pytest.mark.xfail(strict=True, reason=(
    '/graph accepts any existing directory in ?path= and renders its file '
    'tree; it should refuse a directory that is not a known project folder, '
    'the way /flow refuses an unknown cfgdir'))
def test_graph_refuses_a_directory_that_is_not_a_project(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    (elsewhere / 'notes.txt').write_text('x', encoding='utf-8')
    srv = gui.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        query = urllib.parse.urlencode({'k': gui.TOKEN, 'path': str(elsewhere)})
        code, _body = _get(srv.server_address[1], '/graph?' + query)
        assert code == 400
    finally:
        srv.shutdown()
        srv.server_close()
