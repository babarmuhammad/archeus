"""T-2158: HTTP and SSE edges of `archeus/cli/tui/client.py` that the pinned client
tests leave open (test_gaps_cli_tui_client.py, test_gaps5_cli_tui_client.py,
test_gaps15_cli_tui_client_a.py, test_gaps27_tui_client_a.py,
test_gaps27_tui_round2_b.py, tests/v1/tui/test_client.py).

Strict xfails are open defects at the tip (client.py line numbers):
  X1  client.py:29        `_body` reads the answer with no size bound.
  X2  client.py:125       `_error` reads the error body with no size bound.
  X3  client.py:29-31     `_body` maps only ValueError: a deeply nested answer escapes
                          as RecursionError instead of a (0, network) refusal.
  X4  client.py:125-127   `_error` has the same gap for a deeply nested error body.
  X5  client.py:215-216   a non-decimal SSE `id` raises ValueError out of `events()`;
                          `Stream.run` reconnects with the old cursor and meets it again.
  X6  client.py:219-223   an empty `data:` line makes the frame's JSON empty and kills
                          the stream (SSE allows an empty data field).
  X7  client.py:207       a UTF-8 BOM on the first stream line stays in the first field
                          name, so `event:` is lost.
  X8  client.py:247-276   `Stream.run` catches OSError/ValueError/HTTPException only; a
                          RecursionError from one frame kills the thread silently.
  X9  client.py:206, 220  no bound on one SSE line or on its accumulated data; a 4 MiB
                          frame is handed on whole. (Owner question: which cap.)
  X10 client.py:187-190   the event head is read with int(), which takes '-1', '1_000'
                          and non-ASCII digits; a negative or odd head is accepted.
  X11 client.py:160,164-169  a token with a line break makes http.client raise a plain
                          ValueError whose text repeats the header value, token included;
                          it escapes `_open` (not a CoreError).
  X13 client.py:132       `detail` is passed through unchecked; a string detail reaches
                          main.py:723, which calls `.get` on it.
  X14 client.py:132       `code` is passed through unchecked; a non-string code reaches
                          every caller that compares or prints it.
  X15 client.py:193-195   `post()` has no total deadline, so a Core that drips its answer
                          holds the POST (estop included) for as long as it likes.
                          (Owner question: intended for estop?)

Passing pins (status PASS, no mark): a UTF-8 BOM on a JSON answer is read
(client.py:29); invalid UTF-8 in an answer is a network refusal (client.py:29-31);
an invalid UTF-8 byte in a frame is replaced and the frame still arrives (client.py:207);
an invalid UTF-8 error body keeps the HTTP status (client.py:124-127); a control
character in the path is a (0, network) refusal, the request never leaves the process
(client.py:164-173, via http.client InvalidURL); a non-serialisable POST body fails with
TypeError before any request is opened (client.py:159).

Reported only, pinned on purpose by existing tests: the backoff resets on every open
(client.py:255; test_gaps_cli_tui_client.py::test_the_backoff_doubles_to_its_cap_and_starts_again_after_an_open),
so a Core that accepts and drops at once is retried every 0.25 s; a malformed frame is a
lost stream that keeps the old cursor (client.py:223; test_a_malformed_frame_is_a_lost_stream...).

No socket, no thread, no sleep, no file or environment access. The HTTP layer is
faked at `client._OPENER` (or, for X11 and the path pin, the real opener with
`socket.create_connection` and `HTTPConnection.connect` guarded). The stream is run
on the test thread with a fake halt that records the backoff.
"""

import email.message
import http.client
import io
import socket
import urllib.error

import pytest

from archeus.cli.tui import client as C

PORT = 7337
TOKEN = 'tok_' + 'k' * 32
DEEP = 100000


class _Headers:
    def __init__(self, **kw):
        self._h = {k.lower(): v for k, v in kw.items()}

    def get(self, name, default=None):
        return self._h.get(name.lower(), default)


class _Resp:
    """One 200 answer: `body` for a read, `lines` for the stream; records read sizes."""

    def __init__(self, body=b'null', headers=None, lines=()):
        self.body, self.headers, self.lines = body, _Headers(**(headers or {})), list(lines)
        self.read_args = []

    def read(self, *args):
        self.read_args.append(args)
        return self.body

    def __iter__(self):
        return iter(self.lines)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Opener:
    def __init__(self, *answers):
        self.answers, self.reqs = list(answers), []

    def open(self, req, timeout=None):
        self.reqs.append(req)
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


class _RecFP(io.BytesIO):
    def __init__(self, body):
        super().__init__(body)
        self.reads = []

    def read(self, *args):
        self.reads.append(args)
        return super().read(*args)


class _Halt:
    def __init__(self):
        self.flag, self.waited = False, []

    def is_set(self):
        return self.flag

    def set(self):
        self.flag = True

    def wait(self, delay):
        self.waited.append(delay)
        self.flag = True


class _Out:
    def __init__(self):
        self.got = []

    def put(self, item):
        self.got.append(item)


@pytest.fixture
def serve(monkeypatch):
    def make(*answers):
        o = _Opener(*answers)
        monkeypatch.setattr(C, '_OPENER', o)
        return o
    return make


@pytest.fixture
def no_wire(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError('a socket was opened')
    monkeypatch.setattr(socket, 'create_connection', refuse)
    monkeypatch.setattr(http.client.HTTPConnection, 'connect', refuse)


def _http_error(code, body):
    return urllib.error.HTTPError('http://127.0.0.1:%d/v1/x' % PORT, code, 'msg',
                                  email.message.Message(), io.BytesIO(body))


def _stream(serve, *lines):
    serve(_Resp(lines=lines))
    return [f for f in C.Core(PORT, TOKEN).events() if f['event'] != C.OPENED]


# ── pins: correct edges ──

def test_a_utf8_bom_on_a_json_answer_is_read(serve):
    serve(_Resp(body=b'\xef\xbb\xbf{"a": 1}'))
    assert C.Core(PORT, TOKEN).post('/v1/x', {}) == {'a': 1}


def test_a_non_utf8_answer_body_is_a_network_refusal(serve):
    serve(_Resp(body=b'{"a": "\xff"}'))
    with pytest.raises(C.CoreError) as ei:
        C.Core(PORT, TOKEN).post('/v1/x', {})
    assert (ei.value.status, ei.value.code) == (0, 'network')


def test_a_non_utf8_byte_in_a_frame_is_replaced_and_the_frame_still_arrives(serve):
    frames = _stream(serve, b'id: 1\n', b'event: x\n', b'data: {"s": "\xff"}\n', b'\n')
    assert frames == [{'id': 1, 'event': 'x', 'data': {'s': '�'}}]


def test_a_non_utf8_error_body_keeps_the_http_status_code(serve):
    serve(_http_error(500, b'\xff\xfe{'))
    with pytest.raises(C.CoreError) as ei:
        C.Core(PORT, TOKEN).get('/v1/x')
    assert (ei.value.status, ei.value.code) == (500, 'http_500')


def test_a_control_character_in_the_path_is_a_network_refusal_before_any_socket(no_wire):
    with pytest.raises(C.CoreError) as ei:
        C.Core(PORT, TOKEN).get('/v1/\nx')
    assert (ei.value.status, ei.value.code) == (0, 'network')


def test_a_body_that_is_not_json_serialisable_fails_before_any_request_is_opened(serve):
    o = serve()
    with pytest.raises(TypeError):
        C.Core(PORT, TOKEN).post('/v1/x', {'a': object()})
    assert o.reqs == []


# ── strict xfails: open defects ──

@pytest.mark.xfail(strict=True, reason='client.py:29 _body reads the answer with no size bound')
def test_an_answer_body_is_read_with_a_size_bound(serve):
    r = _Resp(body=b'{}')
    serve(r)
    C.Core(PORT, TOKEN).post('/v1/x', {})
    assert r.read_args and all(len(a) == 1 for a in r.read_args)


@pytest.mark.xfail(strict=True, reason='client.py:125 _error reads the error body with no size bound')
def test_an_error_body_is_read_with_a_size_bound(serve):
    fp = _RecFP(b'{"error": "conflict"}')
    serve(urllib.error.HTTPError('http://127.0.0.1:%d/v1/x' % PORT, 409, 'msg',
                                 email.message.Message(), fp))
    with pytest.raises(C.CoreError):
        C.Core(PORT, TOKEN).get('/v1/x')
    assert fp.reads and all(len(a) == 1 for a in fp.reads)


@pytest.mark.xfail(strict=True, reason='client.py:29-31 a deeply nested answer raises RecursionError, not a CoreError')
def test_a_deeply_nested_answer_is_a_network_refusal_not_a_crash(serve):
    serve(_Resp(body=b'[' * DEEP + b']' * DEEP))
    with pytest.raises(C.CoreError):
        C.Core(PORT, TOKEN).post('/v1/x', {})


@pytest.mark.xfail(strict=True, reason='client.py:125-127 a deeply nested error body raises RecursionError, not a CoreError')
def test_a_deeply_nested_error_body_is_a_refusal_with_its_status(serve):
    serve(_http_error(500, b'[' * DEEP + b']' * DEEP))
    with pytest.raises(C.CoreError) as ei:
        C.Core(PORT, TOKEN).get('/v1/x')
    assert ei.value.status == 500


@pytest.mark.xfail(strict=True, reason='client.py:215-216 a non-decimal SSE id raises ValueError out of events(); the cursor never moves')
def test_a_non_decimal_event_id_is_skipped_not_a_stream_break(serve):
    frames = _stream(serve, b'id: abc\n', b'event: x\n', b'data: {}\n', b'\n')
    assert frames == [{'event': 'x', 'data': {}}]


@pytest.mark.xfail(strict=True, reason='client.py:219-223 an empty data: line ends the stream (json.loads of empty text)')
def test_an_empty_data_line_does_not_end_the_stream(serve):
    frames = _stream(serve, b'id: 1\n', b'event: x\n', b'data:\n', b'\n',
                     b'id: 2\n', b'event: y\n', b'data: {}\n', b'\n')
    assert {'id': 2, 'event': 'y', 'data': {}} in frames


@pytest.mark.xfail(strict=True, reason='client.py:207 a UTF-8 BOM on the first stream line stays in the field name, so event: is lost')
def test_a_utf8_bom_on_the_first_stream_line_is_not_part_of_the_field_name(serve):
    frames = _stream(serve, b'\xef\xbb\xbfevent: x\n', b'data: {}\n', b'\n')
    assert frames == [{'event': 'x', 'data': {}}]


@pytest.mark.xfail(strict=True, reason='client.py:247-276 Stream.run does not catch RecursionError; one frame kills the thread')
def test_a_deeply_nested_frame_does_not_end_the_stream_thread(serve):
    serve(_Resp(lines=[b'data: ' + b'[' * DEEP + b']' * DEEP + b'\n', b'\n']))
    out = _Out()
    s = C.Stream(C.Core(PORT, TOKEN), out)
    s._halt = _Halt()
    s.run()
    assert ('signal', 'stream_lost') in out.got


@pytest.mark.xfail(strict=True, reason='client.py:206,220 no bound on one SSE line; a 4 MiB frame is handed on whole')
def test_a_single_oversized_frame_is_refused_not_buffered(serve):
    frames = _stream(serve, b'data: "' + b'a' * (4 << 20) + b'"\n', b'\n')
    assert frames == [], 'an oversized frame was handed on'


@pytest.mark.xfail(strict=True, reason='client.py:187-190 the event head is read with int(): accepts a negative or odd head')
@pytest.mark.parametrize('seq', ['-1', '1_000', '٥'], ids=['negative', 'underscore', 'arabic-digit'])
def test_the_event_head_is_only_plain_decimal(serve, seq):
    serve(_Resp(body=b'{}', headers={'X-Archeus-Seq': seq}))
    with pytest.raises(C.CoreError):
        C.Core(PORT, TOKEN).get('/v1/x')


@pytest.mark.xfail(strict=True, reason='client.py:160,164-169 a token with a line break makes http.client raise ValueError that repeats the token')
def test_a_token_with_a_line_break_is_a_refusal_that_does_not_echo_it(no_wire):
    tail = 'Qx9' + 'wK' * 6
    core = C.Core(PORT, 'tok_ab\ncd' + tail)
    with pytest.raises(C.CoreError) as ei:
        core.get('/v1/x')
    assert tail not in str(ei.value)


@pytest.mark.xfail(strict=True, reason='client.py:132 a string detail is passed through; main.py:723 then calls .get on it')
def test_a_refusal_detail_is_always_an_object(serve):
    serve(_http_error(409, b'{"error": "conflict", "detail": "boom"}'))
    with pytest.raises(C.CoreError) as ei:
        C.Core(PORT, TOKEN).get('/v1/x')
    assert isinstance(ei.value.detail, dict)


@pytest.mark.xfail(strict=True, reason='client.py:132 a non-string error code is passed through to every caller')
def test_a_refusal_code_is_always_a_string(serve):
    serve(_http_error(400, b'{"error": ["x"]}'))
    with pytest.raises(C.CoreError) as ei:
        C.Core(PORT, TOKEN).get('/v1/x')
    assert isinstance(ei.value.code, str)


@pytest.mark.xfail(strict=True, reason='client.py:193-195 post() has no total deadline; a dripping Core holds it forever')
def test_a_post_has_a_total_deadline(serve):
    o = serve(_Resp(body=b'{}'))
    C.Core(PORT, TOKEN).post('/v1/x', {})
    assert o.reqs[0].deadline is not None
