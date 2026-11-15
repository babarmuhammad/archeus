"""T-2054: HTTP probes for the GUI server in claude_sessions/gui.py (_Handler, _Server)
and its dispatch into claude_sessions/gui_api.py (call, check_params, BadRequest).

Source leaned on: gui.py:538-612 (_send, _host_ok, _fetch_metadata_ok, _token_ok,
_guard), 614-667 (do_GET), 741-760 (_serve_graph), 762-807 (_serve_flow), 809-857
(do_POST: Content-Length, body read, object check), 182-237 (_clean_profile),
883 (_api_launch opts), 921-976 (_api_settings), 996 (MAX_CONNECTIONS);
gui_api.py:945-975 (check_params, call); gui_html.py:36-57 (_scan_vendor).

Existing pins not repeated: tests/test_gui.py (token, query token, Host, fetch
metadata, non-ASCII token, /graph path, hardening headers) and
tests/test_gaps17_gui_d.py (server lifecycle). archeus/api/server.py has its own
Content-Length pins; the GUI handler is a separate class and is probed here.

Faked: the Sandbox (config tree and every path binding under tmp_path). Real HTTP on
127.0.0.1 with an ephemeral port and a client timeout, so a hang fails instead of
blocking. Nothing spawns a process and nothing leaves loopback.
"""

import http.client
import json
import os
import socket
import sys
import threading
from urllib.parse import urlencode

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from harness import Sandbox  # noqa: E402
from claude_sessions import gui, gui_html  # noqa: E402


def _serve():
    srv = gui.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def _exchange(port, path, method='GET', headers=(), body=None, half_close=False):
    """One request with exact header control. `headers` is a list of (name, value)
    pairs so one name can be sent twice, which http.client's request() cannot do."""
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    try:
        conn.connect()
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        if 'host' not in {n.lower() for n, _ in headers}:
            conn.putheader('Host', '127.0.0.1:%d' % port)
        for name, value in headers:
            conn.putheader(name, value)
        conn.endheaders()
        if body is not None:
            conn.send(body)
        if half_close:
            conn.sock.shutdown(socket.SHUT_WR)
        r = conn.getresponse()
        return r.status, r.read()
    finally:
        conn.close()


def _tok(*extra):
    return [('X-Archeus', gui.TOKEN)] + list(extra)


def _pairs(port):
    good = {'Host': '127.0.0.1:%d' % port, 'Origin': 'http://127.0.0.1:%d' % port,
            'Sec-Fetch-Site': 'same-origin', 'X-Archeus': gui.TOKEN}
    bad = {'Host': 'evil.example:%d' % port, 'Origin': 'http://evil.example',
           'Sec-Fetch-Site': 'cross-site', 'X-Archeus': '1'}
    return good, bad


def _dup_headers(name, first, second):
    """Two copies of one guarded header, plus a good token unless the token is the
    header under test."""
    h = [(name, first), (name, second)]
    if name != 'X-Archeus':
        h.append(('X-Archeus', gui.TOKEN))
    return h


# ── token and query-string token ─────────────────────────────

def test_the_token_header_must_match_exactly(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        for got in (None, '', gui.TOKEN[:-1], gui.TOKEN + 'x', 'X' + gui.TOKEN):
            h = [] if got is None else [('X-Archeus', got)]
            code, body = _exchange(port, '/api/state', headers=h)
            assert code == 403, got
            assert gui.TOKEN.encode() not in body
        assert _exchange(port, '/api/state', headers=_tok())[0] == 200
    finally:
        srv.shutdown()


def test_the_token_in_a_query_string_does_not_open_the_api(monkeypatch, tmp_path):
    """Only /, /graph and /flow read ?k=. Every guarded route takes the header only,
    so a token that ends up in a URL (history, a pasted link) is not a credential."""
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        assert _exchange(port, '/api/state?k=' + gui.TOKEN)[0] == 403
        assert _exchange(port, '/api/state?X-Archeus=' + gui.TOKEN)[0] == 403
    finally:
        srv.shutdown()


def test_a_request_carrying_the_token_in_its_query_writes_nothing_to_the_console(
        monkeypatch, tmp_path, capsys):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        _exchange(port, '/?k=' + gui.TOKEN)
        _exchange(port, '/graph?' + urlencode({'k': gui.TOKEN, 'path': str(tmp_path)}))
        _exchange(port, '/api/state?k=' + gui.TOKEN)
    finally:
        srv.shutdown()
    out = capsys.readouterr()
    assert gui.TOKEN not in out.out + out.err


# ── duplicated guarded headers ───────────────────────────────

@pytest.mark.parametrize('name', ['Host', 'Origin', 'Sec-Fetch-Site', 'X-Archeus'])
def test_a_bad_first_copy_of_a_guarded_header_is_refused(monkeypatch, tmp_path, name):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    good, bad = _pairs(port)
    try:
        code, _ = _exchange(port, '/api/state', headers=_dup_headers(name, bad[name], good[name]))
        assert code == 403
    finally:
        srv.shutdown()


@pytest.mark.parametrize('name', [
    pytest.param('Host', marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:572 _host_ok reads headers.get('Host'), the first copy only: a good "
        "Host sent first and a rebound Host second is served"))),
    pytest.param('Origin', marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:589 _fetch_metadata_ok reads headers.get('Origin'), the first copy only: "
        "a same-origin Origin first and a cross-site Origin second is served"))),
    pytest.param('Sec-Fetch-Site', marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:586 _fetch_metadata_ok reads headers.get('Sec-Fetch-Site'), the first copy "
        "only: same-origin first and cross-site second is served"))),
    pytest.param('X-Archeus', marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:609 _guard checks the first X-Archeus copy only: the right token followed "
        "by a wrong copy is served"))),
])
def test_a_conflicting_second_copy_of_a_guarded_header_is_refused(monkeypatch, tmp_path, name):
    """Two different values for one single-valued header is a malformed request.
    Judging only the first copy lets the second one ride along unchecked."""
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    good, bad = _pairs(port)
    try:
        code, _ = _exchange(port, '/api/state', headers=_dup_headers(name, good[name], bad[name]))
        assert code == 403
    finally:
        srv.shutdown()


# ── static paths ─────────────────────────────────────────────

@pytest.mark.parametrize('path', [
    '/vendor/../gui.py',
    '/vendor/..%2f..%2fgui.py',
    '/vendor/..%5c..%5cgui.py',
    '/vendor/%2e%2e/gui.py',
    '/vendor/..\\..\\gui.py',
    '/vendor/C:/Windows/win.ini',
    '/vendor/C:win.ini',
    '/vendor/\\\\server\\share\\x.js',
    '/vendor/NUL',
    '/vendor/CON.js',
    '/vendor/anime.esm.min.js%00.txt',
    '/vendor/',
])
def test_static_paths_that_escape_the_vendor_root_are_misses(monkeypatch, tmp_path, path):
    """The /vendor/ route is an allowlist lookup, so every escape spelling is a 404
    and none reaches the filesystem."""
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        code, body = _exchange(port, path)
        assert code == 404
        assert b'def ' not in body and b'import ' not in body
    finally:
        srv.shutdown()


def test_a_vendor_symlink_pointing_out_of_the_root_is_not_listed(monkeypatch, tmp_path):
    root = tmp_path / 'vendor'
    root.mkdir()
    outside = tmp_path / 'outside.txt'
    outside.write_text('not vendored', encoding='utf-8')
    try:
        (root / 'link.js').symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip('this platform will not make a symlink without privilege')
    (root / 'ok.js').write_text('1', encoding='utf-8')
    monkeypatch.setattr(gui_html, '_VENDOR', root)
    scanned = gui_html._scan_vendor()
    assert 'ok.js' in scanned
    assert 'link.js' not in scanned


# ── Content-Length and bodies ────────────────────────────────

@pytest.mark.parametrize('length', ['abc', '', '1.5', '0x10', '1e3'])
def test_a_malformed_content_length_is_400(monkeypatch, tmp_path, length):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        code, body = _exchange(port, '/api/nope', method='POST',
                               headers=_tok(('Content-Length', length)))
        assert code == 400
        assert b'bad content-length' in body
    finally:
        srv.shutdown()


def test_an_oversized_content_length_is_413_and_a_short_body_does_not_hang(monkeypatch, tmp_path):
    """Declared length far past MAX_BODY: the handler drains at most MAX_DRAIN and
    answers 413. The client's half-close ends the drain, so the test cannot block."""
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        code, body = _exchange(port, '/api/nope', method='POST',
                               headers=_tok(('Content-Length', str(10 ** 30))),
                               body=b'{}', half_close=True)
        assert code == 413
        assert b'body too large' in body
    finally:
        srv.shutdown()


@pytest.mark.parametrize('raw', [
    b'[1]', b'"x"', b'null', b'1', b'true', b'[]',
    b'\xff\xfe',
    pytest.param(b'{' * 5000, id='unclosed-object-5000'),
    pytest.param(b'[' * 100000, id='nested-arrays-100000'),
])
def test_a_body_that_is_not_a_json_object_is_400_before_any_route(monkeypatch, tmp_path, raw):
    """Checked before the route lookup, so even an unknown path gets the 400."""
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        code, _ = _exchange(port, '/api/nope', method='POST',
                            headers=_tok(('Content-Length', str(len(raw)))), body=raw)
        assert code == 400
    finally:
        srv.shutdown()


@pytest.mark.parametrize('key', ['headless_budget_usd', 'memory_max_calls',
                                 'memory_max_entities', 'side_w', 'nav_h'])
@pytest.mark.parametrize('value', [[1], {'a': 1}])
def test_settings_numeric_fields_given_a_container_are_not_a_500(monkeypatch, tmp_path, key, value):
    """Each numeric field is wrapped in try/except (TypeError, ValueError) in
    _api_settings, so a list or dict is a 400 or a clamped value, never a 500."""
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        raw = json.dumps({key: value}).encode()
        code, _ = _exchange(port, '/api/settings', method='POST',
                            headers=_tok(('Content-Length', str(len(raw)))), body=raw)
        assert code in (200, 400)
    finally:
        srv.shutdown()


def test_a_provider_context_tokens_that_is_not_a_number_is_400(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    raw = b'{"name": "p", "kind": "generic", "base_url": "http://example.test", "context_tokens": "abc"}'
    try:
        code, _ = _exchange(port, '/api/provider/save', method='POST',
                            headers=_tok(('Content-Length', str(len(raw)))), body=raw)
        assert code == 400
    finally:
        srv.shutdown()


@pytest.mark.parametrize('field, value', [
    pytest.param('context_tokens', [1], marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:224 _clean_profile int(body.get('context_tokens') or 0) raises TypeError "
        "on a list; _api maps only BadRequest and ValueError to 400, so it is a 500"))),
    pytest.param('failover_models', 5, marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:229 _clean_profile iterates body['failover_models'] when it is not a str; "
        "an int raises TypeError, a 500 instead of a 400"))),
    pytest.param('failover_models', True, marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:229 _clean_profile iterates a bool failover_models: TypeError, a 500 "
        "instead of a 400"))),
])
def test_a_provider_field_of_the_wrong_type_is_400_not_500(monkeypatch, tmp_path, field, value):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    doc = {'name': 'p', 'kind': 'generic', 'base_url': 'http://example.test', field: value}
    raw = json.dumps(doc).encode()
    try:
        code, _ = _exchange(port, '/api/provider/save', method='POST',
                            headers=_tok(('Content-Length', str(len(raw)))), body=raw)
        assert code == 400
    finally:
        srv.shutdown()


@pytest.mark.parametrize('opts', [
    pytest.param([1], marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:883 _api_launch calls .items() on body['opts']; a list raises "
        "AttributeError, which _api turns into a 500 instead of a 400"))),
    pytest.param('x', marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:883 _api_launch calls .items() on body['opts']; a string raises "
        "AttributeError, a 500 instead of a 400"))),
    pytest.param(5, marks=pytest.mark.xfail(strict=True, reason=(
        "gui.py:883 _api_launch calls .items() on body['opts']; an int raises "
        "AttributeError, a 500 instead of a 400"))),
])
def test_a_launch_with_opts_that_is_not_an_object_is_400(monkeypatch, tmp_path, opts):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    raw = json.dumps({'path': str(tmp_path), 'enc': 'X--x', 'opts': opts}).encode()
    try:
        code, _ = _exchange(port, '/api/launch', method='POST',
                            headers=_tok(('Content-Length', str(len(raw)))), body=raw)
        assert code == 400
    finally:
        srv.shutdown()


@pytest.mark.xfail(strict=True, reason=(
    "gui.py:813-831 int() accepts '-1' and rfile.read(-1) reads to EOF: a negative length "
    "is an unbounded read, not a 400 (archeus/api/server.py treats it as no body)"))
def test_a_negative_content_length_is_refused(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        code, _ = _exchange(port, '/api/nope', method='POST',
                            headers=_tok(('Content-Length', '-1')), body=b'{}', half_close=True)
        assert code == 400
    finally:
        srv.shutdown()


# ── graph and flow query parameters ──────────────────────────

@pytest.mark.parametrize('enc', ['..', 'a/b'])
def test_graph_refuses_a_traversal_enc_as_400(monkeypatch, tmp_path, enc):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        code, body = _exchange(port, '/graph?' + urlencode(
            {'k': gui.TOKEN, 'path': str(tmp_path), 'enc': enc}))
        assert code == 400
        assert b'bad enc' in body
    finally:
        srv.shutdown()


@pytest.mark.xfail(strict=True, reason=(
    "gui.py:751 store.project_folder raises ValueError for enc 'C:' and the blanket "
    "except at gui.py:759 turns it into a 500 that echoes the message; _serve_flow "
    "maps the same ValueError to 400 (gui.py:803)"))
def test_graph_maps_a_non_encoded_enc_to_400_not_500(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        code, _ = _exchange(port, '/graph?' + urlencode(
            {'k': gui.TOKEN, 'path': str(tmp_path), 'enc': 'C:'}))
        assert code == 400
    finally:
        srv.shutdown()


def test_flow_refuses_a_device_name_enc_and_a_foreign_cfgdir(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    srv, port = _serve()
    try:
        code, _ = _exchange(port, '/flow?' + urlencode(
            {'k': gui.TOKEN, 'enc': 'CON', 'sid': 'aaaa0000'}))
        assert code == 400
        code, body = _exchange(port, '/flow?' + urlencode(
            {'k': gui.TOKEN, 'enc': 'X--a', 'sid': 'aaaa0000',
             'cfgdir': str(tmp_path / 'elsewhere')}))
        assert code == 400
        assert b'unknown config dir' in body
    finally:
        srv.shutdown()


# ── connection handling ──────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "gui.py:538 _Handler sets no timeout (BaseHTTPRequestHandler.timeout is None): a POST "
    "that stops mid-body holds one of the MAX_CONNECTIONS slots (gui.py:996) forever"))
def test_a_stalled_request_has_a_socket_timeout(monkeypatch, tmp_path):
    assert gui._Handler.timeout is not None
