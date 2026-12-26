"""T-1512: the uncovered branches of `archeus/cli/tui/client.py` 27-127 (CoreError, the no-redirect
handler, the deadline connection and handler, and `_error`), at tip d90db18a.

Ranked, each name is the branch its assertion catches:

  1 `_NoRedirect.redirect_request` 39-40       a 301, 302 or 307 surfaces as `http_<status>`
                                               and the redirect target is never requested
  2 `_NoRedirect` 38-40 with `_open` 111-113   the bearer token is not sent to a Location host
  3 `_DeadlineHTTPHandler.http_open` 104-106   the request's deadline and clock reach the connection
  4 `_DeadlineConnection.__init__` 92          a None clock falls back to time.monotonic
  5 `_DeadlineConnection.connect` 95-97        a deadline already past is a network CoreError
  6 `_OPENER` / `_DEADLINE_OPENER` 111-113    no deadline handler on the plain opener, the
                                               proxy map is empty whatever the environment says
  7 `_error` 118-122                          a non-JSON or list body yields detail {}
  8 `_error` 118-119                          an empty body yields `http_<status>`
  9 `CoreError.__init__` 32, `refusal` 34-35  a None detail becomes {} and refusal() carries it
 10 `_error` 123-124                          a passed deadline raises TimeoutError before mapping

Closest existing tests, for comparison only: tests/v1/tui/test_client.py (_error) and
tests/v1/unit/test_gaps5_cli_tui_client.py (deadline transport, which pins TimeoutError).

No socket is opened: `socket.create_connection` and `socket.socket` are replaced by a function
that fails, and each HTTP exchange goes through a handler that returns a canned response.
"""

import email.message
import io
import time
import urllib.error
import urllib.request
import urllib.response

import pytest

from archeus.cli.tui import client as C

PORT = 7337
TOKEN = 'tok_' + 'q' * 32


@pytest.fixture(autouse=True)
def no_socket(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError('no socket expected')
    monkeypatch.setattr(C.socket, 'create_connection', refuse)
    monkeypatch.setattr(C.socket, 'socket', refuse)


def _http_error(code, body=b'', url='http://127.0.0.1:7337/x'):
    return urllib.error.HTTPError(url, code, 'msg', {}, io.BytesIO(body))


class _Recording(urllib.request.HTTPHandler):
    """The connection seam: records each request and answers with the status it is given."""

    def __init__(self, status_for, log):
        super().__init__()
        self.status_for, self.log = status_for, log

    def http_open(self, req):
        self.log.append((req.full_url, req.get_header('Authorization')))
        status, location = self.status_for(len(self.log))
        headers = email.message.Message()
        if location:
            headers['Location'] = location
        resp = urllib.response.addinfourl(io.BytesIO(b''), headers, req.full_url, status)
        resp.msg = 'answer'
        return resp


def _core_with(monkeypatch, status_for):
    log = []
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), C._NoRedirect,
                                         _Recording(status_for, log))
    monkeypatch.setattr(C, '_OPENER', opener)
    return C.Core(PORT, TOKEN), log


@pytest.mark.parametrize('status', [301, 302, 307])
def test_a_redirect_surfaces_as_its_status_and_is_never_followed(monkeypatch, status):
    core, log = _core_with(monkeypatch, lambda n: (status, 'http://127.0.0.1:7338/elsewhere'))
    with pytest.raises(C.CoreError) as caught:
        core._open('GET', '/x')
    assert (caught.value.status, caught.value.code) == (status, 'http_%d' % status)
    assert len(log) == 1, 'the redirect target was requested'


def test_the_token_is_never_sent_to_a_location_host(monkeypatch):
    core, log = _core_with(monkeypatch, lambda n: (307, 'http://127.0.0.1:7338/steal'))
    with pytest.raises(C.CoreError):
        core._open('GET', '/x')
    assert [url for url, _ in log] == ['http://127.0.0.1:7337/x']
    assert log[0][1] == 'Bearer ' + TOKEN


def test_the_deadline_and_clock_reach_the_connection(monkeypatch):
    handler = C._DeadlineHTTPHandler()
    seen = {}

    def do_open(factory, req):
        seen['conn'] = factory('127.0.0.1:%d' % PORT, timeout=5)
        return 'answer'
    monkeypatch.setattr(handler, 'do_open', do_open)
    req = urllib.request.Request('http://127.0.0.1:%d/x' % PORT)
    req.deadline, req.clock = 9.0, (lambda: 1.0)
    assert handler.http_open(req) == 'answer'
    assert seen['conn'].deadline == 9.0
    assert seen['conn'].clock is req.clock


def test_a_none_clock_falls_back_to_monotonic(monkeypatch):
    handler = C._DeadlineHTTPHandler()
    seen = {}

    def do_open(factory, req):
        seen['conn'] = factory('127.0.0.1:%d' % PORT, timeout=5)
    monkeypatch.setattr(handler, 'do_open', do_open)
    req = urllib.request.Request('http://127.0.0.1:%d/x' % PORT)
    req.deadline, req.clock = 9.0, None
    handler.http_open(req)
    assert seen['conn'].clock is time.monotonic


def test_a_passed_deadline_before_connect_is_a_network_error_not_a_socket():
    core = C.Core(PORT, TOKEN)
    with pytest.raises(C.CoreError) as caught:
        core._open('GET', '/x', deadline=0.0, clock=lambda: 5.0)
    assert (caught.value.status, caught.value.code) == (0, 'network')
    assert caught.value.detail == {'why': 'URLError'}, 'urllib wraps the TimeoutError it raised'


def test_the_openers_hold_no_proxy_handler_so_the_environment_proxy_is_never_used(monkeypatch):
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:9')
    rebuilt = urllib.request.build_opener(urllib.request.ProxyHandler({}), C._NoRedirect)
    assert not any(isinstance(h, urllib.request.ProxyHandler) for h in rebuilt.handlers)
    assert not any(isinstance(h, urllib.request.ProxyHandler) for h in C._OPENER.handlers)
    assert C._DeadlineHTTPHandler not in [type(h) for h in C._OPENER.handlers]
    deadline_kinds = [type(h) for h in C._DEADLINE_OPENER.handlers]
    assert C._DeadlineHTTPHandler in deadline_kinds and C._NoRedirect in deadline_kinds


@pytest.mark.parametrize('body', [b'<html>', b'[1, 2]'])
def test_a_body_that_is_not_an_object_yields_empty_detail(body):
    err = C._error(_http_error(500, body))
    assert (err.code, err.detail) == ('http_500', {})


def test_an_empty_body_yields_the_status_code():
    err = C._error(_http_error(502, b''))
    assert (err.code, err.detail) == ('http_502', {})


def test_a_none_detail_becomes_an_empty_dict_in_the_refusal():
    err = C.CoreError(409, 'conflict', None)
    assert err.detail == {}
    assert err.refusal() == {'status': 409, 'code': 'conflict', 'detail': {}}


def test_a_passed_deadline_raises_timeout_before_the_error_is_mapped():
    body = b'{"error": "busy"}'
    with pytest.raises(TimeoutError, match='Core request deadline'):
        C._error(_http_error(500, body), deadline=0.0, clock=lambda: 1.0)
