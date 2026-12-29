"""R52 probe of the gui_api query int() sites with a 5000-digit value. The API
routes run inside gui._api, which answers a ValueError with 400, so a digit run
should be a 4xx and never a 5xx. The shim applies CPython's 4300-digit limit to
gui_api's own int() (the local interpreter has no limit).
"""

import builtins
import http.client
import threading

import pytest

from claude_sessions import gui, gui_api

_LIMIT = 4300
_BIG = '9' * 5000


def _limited_int(x, *args):
    if isinstance(x, str) and len(x) > _LIMIT:
        raise ValueError('Exceeds the limit (%d digits) for integer string conversion' % _LIMIT)
    return builtins.int(x, *args)


@pytest.fixture
def server(monkeypatch, tmp_path):
    from harness import Sandbox  # noqa: E402
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(gui_api, 'int', _limited_int, raising=False)
    srv = gui.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()
    srv.server_close()


@pytest.mark.parametrize('path', [
    '/api/transcript?enc=x&sid=y&offset=' + _BIG,
    '/api/transcript?enc=x&sid=y&limit=' + _BIG,
    '/api/usage/daily?days=' + _BIG,
    '/api/prompt-history?limit=' + _BIG,
    '/api/checkpoint/diff?a=' + _BIG + '&b=1',
])
def test_a_five_thousand_digit_query_value_is_a_client_error_not_a_server_error(path, server):
    conn = http.client.HTTPConnection('127.0.0.1', server, timeout=10)
    try:
        conn.request('GET', path, headers={
            'Host': '127.0.0.1:%d' % server,
            'Origin': 'http://127.0.0.1:%d' % server,
            'Sec-Fetch-Site': 'same-origin',
            'X-Archeus': gui.TOKEN})
        status = conn.getresponse().status
    finally:
        conn.close()
    assert status == 400, f'{path[:40]}: {status}'
