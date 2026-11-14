"""T-1804: probes for the branches of `archeus/cli/tui/client.py` that the existing
client tests do not pin (tests/v1/unit/test_gaps_cli_tui_client.py,
test_gaps15_cli_tui_client_a.py, test_gaps5_cli_tui_client.py, tests/v1/tui/test_client.py).

Covered here: a 200 answer that is valid JSON but not an object is handed on as sent;
a 200 answer that is not JSON at all, and a body that breaks off mid-read, must be a
CoreError (xfail: they escape as raw parser and transport errors, client.py:175-177);
a socket timeout while the body is read must be a CoreError too (xfail, same lines);
a refused connection and a 401 on the event stream surface from `events()` before any
marker is yielded (client.py:196-197, 163-166); a 307 on the stream is surfaced as its
status and its Location is never requested (client.py:38-40, 116-125); a POST refusal
keeps Core's code and detail and is not retried (client.py:186-188).

The transport is faked at the seam the module owns: `C._OPENER` is replaced by a fake
with `.open`, or, for the redirect probe, by a real `build_opener` whose only HTTP handler
is an in-memory one that answers with canned headers. No socket is opened: a guard fails
any `socket.create_connection` call. No thread, no sleep, no environment or file access.
Nothing here is platform-specific.
"""

import email.message
import http.client
import io
import json
import socket
import urllib.error
import urllib.request
import urllib.response

import pytest

from archeus.cli.tui import client as C

PORT = 7337
BASE = 'http://127.0.0.1:%d' % PORT
TOKEN = 'tok_' + 'w' * 32


@pytest.fixture(autouse=True)
def no_socket(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError('no socket expected')
    monkeypatch.setattr(C.socket, 'create_connection', refuse)


class _Headers:
    def __init__(self, **kw):
        self._h = {k.lower(): v for k, v in kw.items()}

    def get(self, name, default=None):
        return self._h.get(name.lower(), default)


class _Resp:
    def __init__(self, body=b'null', lines=(), read_exc=None, headers=None):
        self.body, self.lines, self.read_exc = body, list(lines), read_exc
        self.headers = _Headers(**(headers or {}))

    def read(self):
        if self.read_exc is not None:
            raise self.read_exc
        return self.body

    def __iter__(self):
        return iter(self.lines)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Opener:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def open(self, req, timeout=None):
        self.calls.append({'method': req.method, 'url': req.full_url,
                           'headers': {k.lower(): v for k, v in req.headers.items()},
                           'timeout': timeout})
        if not self.answers:
            raise AssertionError('the client asked %s %d times; the test scripted fewer'
                                 % (req.full_url, len(self.calls)))
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


@pytest.fixture
def wire(monkeypatch):
    def make(*answers):
        o = _Opener(*answers)
        monkeypatch.setattr(C, '_OPENER', o)
        return o
    return make


def _core():
    return C.Core(PORT, TOKEN)


def _http_error(code, body=b''):
    return urllib.error.HTTPError(BASE + '/x', code, 'msg', {}, io.BytesIO(body))


def test_a_200_answer_that_is_valid_json_but_not_an_object_is_handed_on_as_sent(wire):
    """client.py:177-184 — the read returns Core's answer whatever its JSON shape; a list
    is not reshaped, and with no X-Archeus-Seq header the head is None."""
    wire(_Resp(body=b'[1, "two", null]'))
    data, head = _core().get('/v1/missions')
    assert data == [1, 'two', None] and head is None


@pytest.mark.xfail(strict=True, raises=json.JSONDecodeError,
                   reason='defect: archeus/cli/tui/client.py:177 json.loads runs outside '
                          'the _open except clauses, so a non-JSON 200 body escapes as '
                          'JSONDecodeError instead of CoreError')
def test_a_200_answer_that_is_not_json_is_a_refusal_and_not_a_raw_parse_error(wire):
    """client.py:177 — the body is read and parsed after `_open` has returned, so the
    `except` that maps transport failures to CoreError never sees a parse failure. The
    module's own contract (test_gaps_cli_tui_client.py:361-367: a broken answer is a
    refusal everywhere else) says a gateway page on a 200 is a CoreError too."""
    wire(_Resp(body=b'<html>gateway timeout</html>'))
    with pytest.raises(C.CoreError):
        _core().get('/v1/missions')


@pytest.mark.xfail(strict=True, raises=http.client.IncompleteRead,
                   reason='defect: archeus/cli/tui/client.py:175-177 r.read() is outside '
                          'the _open except clauses, so a body cut off mid-read escapes as '
                          'IncompleteRead instead of CoreError(0, network)')
def test_a_body_cut_off_mid_read_is_a_network_refusal(wire):
    """client.py:175-177 — a connection that drops after the headers is a transport failure;
    the caller only handles CoreError, so the raw HTTP exception must not reach it."""
    wire(_Resp(read_exc=http.client.IncompleteRead(b'{"missions"')))
    with pytest.raises(C.CoreError) as e:
        _core().get('/v1/missions')
    assert (e.value.status, e.value.code) == (0, 'network')


@pytest.mark.xfail(strict=True, raises=TimeoutError,
                   reason='defect: archeus/cli/tui/client.py:177 a socket timeout while the '
                          'body is read (no deadline set) escapes as TimeoutError instead of '
                          'CoreError(0, network) with why=TimeoutError')
def test_a_socket_timeout_while_the_body_is_read_is_a_network_refusal(wire):
    """client.py:177 — the open path maps a timeout to CoreError('TimeoutError'); the read path
    should answer the same way, or the TUI's status line dies on a slow Core."""
    wire(_Resp(read_exc=socket.timeout('timed out')))
    with pytest.raises(C.CoreError) as e:
        _core().get('/v1/missions')
    assert (e.value.status, e.value.code, e.value.detail) == (0, 'network', {'why': 'TimeoutError'})


def test_a_refused_connection_on_the_event_stream_is_a_network_refusal_before_any_marker(wire):
    """client.py:196 and 163-166 — the stream's open goes through the same mapping: a refused
    connection is CoreError(0, network, why) and `events()` never yields the OPENED marker."""
    wire(ConnectionRefusedError())
    got = []
    with pytest.raises(C.CoreError) as e:
        for f in _core().events():
            got.append(f)
    assert got == []
    assert (e.value.status, e.value.code, e.value.detail) == (
        0, 'network', {'why': 'ConnectionRefusedError'})
    assert TOKEN not in repr((str(e.value), e.value.detail))


def test_a_401_on_the_event_stream_yields_nothing_and_keeps_the_refusal(wire):
    """client.py:196 and 163-164 — a refused stream is raised as Core's own status and code,
    before any frame or OPENED marker; the Stream thread branches on that 401."""
    wire(_http_error(401, b'{"error": "unauthorized", "detail": {"why": "token"}}'))
    got = []
    with pytest.raises(C.CoreError) as e:
        for f in _core().events():
            got.append(f)
    assert got == []
    assert e.value.refusal() == {'status': 401, 'code': 'unauthorized',
                                 'detail': {'why': 'token'}}


def test_a_307_on_the_event_stream_is_surfaced_and_its_location_is_never_requested(monkeypatch):
    """client.py:38-40, 116-125 — the stream's opener is the no-redirect opener too: a 307
    comes back as its status with no detail, and the Location it names is never fetched, so
    the bearer token never reaches the host the redirect points at."""
    requested = []

    class _Redirecting(urllib.request.HTTPHandler):
        def http_open(self, req):
            requested.append(req.full_url)
            hdrs = email.message.Message()
            hdrs['Location'] = 'http://127.0.0.1:9/elsewhere'
            resp = urllib.response.addinfourl(io.BytesIO(b''), hdrs, req.full_url, 307)
            resp.msg = 'Temporary Redirect'
            return resp

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), C._NoRedirect,
                                         _Redirecting)
    monkeypatch.setattr(C, '_OPENER', opener)
    with pytest.raises(C.CoreError) as e:
        list(_core().events())
    assert (e.value.status, e.value.code, e.value.detail) == (307, 'http_307', {})
    assert requested == [BASE + '/v1/events/stream']


def test_a_post_refusal_keeps_cores_code_and_detail_and_is_never_retried(wire):
    """client.py:186-188, 116-125 — a refused write surfaces Core's code and detail on the first
    answer; the client does not replay a POST on its own."""
    o = wire(_http_error(409, json.dumps({'error': 'conflict',
                                          'detail': {'id': 'msn_1'}}).encode('utf-8')))
    with pytest.raises(C.CoreError) as e:
        _core().post('/v1/missions', {'title': 'x'})
    assert e.value.refusal() == {'status': 409, 'code': 'conflict', 'detail': {'id': 'msn_1'}}
    assert len(o.calls) == 1 and o.calls[0]['method'] == 'POST'
