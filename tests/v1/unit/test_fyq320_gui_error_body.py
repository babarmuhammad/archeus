"""fyq320 (r53 triage T-9017 #5): an unexpected exception on the local GUI API answers 500
with the exception text in the body (gui.py:743, `{'error': str(e)}`). The body goes to the
token holder, and an exception can carry absolute paths or request values. The full
traceback is already logged, so the body names only the generic failure.
"""

import http.client
import threading

from claude_sessions import gui, gui_api


def _serve():
    srv = gui.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def _get(port, path):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    try:
        conn.request('GET', path, headers={'Host': '127.0.0.1:%d' % port,
                                           'X-Archeus': gui.TOKEN})
        resp = conn.getresponse()
        return resp.status, resp.read()
    finally:
        conn.close()


def test_an_unexpected_api_error_does_not_echo_its_text(monkeypatch):
    def explode(fn, q, body):
        raise RuntimeError('C:/secret/archeus-home/path')

    monkeypatch.setattr(gui_api, 'call', explode)
    srv, port = _serve()
    try:
        code, body = _get(port, '/api/state')
        assert code == 500
        assert b'C:/secret' not in body
        assert b'internal error' in body
    finally:
        srv.shutdown()
