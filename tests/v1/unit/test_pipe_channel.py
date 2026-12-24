"""Core's half of the frames on an execution's one pipe. `Relay` is the other end, in memory:
what it does is the contract the relay inside the container is written to."""
import collections
import http.client
import io
import threading
import time

import pytest

from archeus.node import broker as B
from archeus.node import pipe_channel as P
from v1.unit.test_broker_gaps import MODEL, UPSTREAM_KEY, Resp, broker, issued, request  # noqa: F401

WAIT = 5
pytestmark = pytest.mark.filterwarnings('error::pytest.PytestUnhandledThreadExceptionWarning')


class Relay:
    """Both the stream Core holds (read, write, close) and the peer that talks to it."""

    def __init__(self, room=None):
        self.inbox, self.closed, self.room = bytearray(), False, room
        self.frames, self._out = collections.deque(), bytearray()
        self.change = threading.Condition()

    # what Core calls
    def read(self, n):
        with self.change:
            self.change.wait_for(lambda: self.inbox or self.closed, WAIT)
            data = bytes(self.inbox[:min(n, 3)])        # a pipe gives what it has, not what was asked
            del self.inbox[:len(data)]
            return data

    def write(self, data):
        for at in range(0, len(data), 1000):    # in parts, as PipeStream does
            self._part(data[at:at + 1000])
            time.sleep(0)

    def _part(self, data):
        with self.change:
            if self.room is not None and not self.change.wait_for(
                    lambda: self.closed or self.room >= len(data), WAIT):
                raise AssertionError('a blocked write was never ended')
            if self.closed:
                raise BrokenPipeError('closed')
            if self.room is not None:
                self.room -= len(data)
            self._out += data
            while len(self._out) >= P.HEADER.size:
                kind, sid, size = P.HEADER.unpack(self._out[:P.HEADER.size])
                if len(self._out) < P.HEADER.size + size:
                    break
                self.frames.append((kind, sid, bytes(self._out[P.HEADER.size:P.HEADER.size + size])))
                del self._out[:P.HEADER.size + size]
            self.change.notify_all()

    def close(self):
        with self.change:
            self.closed = True
            self.change.notify_all()

    # what the relay does
    def raw(self, data):
        with self.change:
            self.inbox += data
            self.change.notify_all()

    def send(self, kind, sid, payload=b''):
        self.raw(P.HEADER.pack(kind, sid, len(payload)) + payload)

    def ask(self, sid, data):
        self.send(P.OPEN, sid)
        for at in range(0, len(data), P.MAX_FRAME):
            self.send(P.DATA, sid, data[at:at + P.MAX_FRAME])
        self.send(P.END, sid)

    def answer(self, sid):
        """(bytes, END or RESET) once the stream is over."""
        def over():
            return any(k in (P.END, P.RESET) and s == sid for k, s, _ in self.frames)
        with self.change:
            assert self.change.wait_for(over, WAIT), 'no end of stream %d' % sid
            mine = [(k, p) for k, s, p in self.frames if s == sid]
        return b''.join(p for _, p in mine), mine[-1][0]


@pytest.fixture
def channel():
    made = []

    def make(serve, *, relay=None, **kw):
        relay = relay or Relay()
        kw = {'streams': 3, 'request_bytes': 1 << 20, 'write_s': WAIT, **kw}
        ch = P.Channel(relay, serve, **kw)
        ch.thread = threading.Thread(target=ch.run, daemon=True)
        ch.thread.start()
        made.append(ch)
        return ch, relay
    yield make
    for ch in made:
        ch.close()
        ch.thread.join(WAIT)
        assert not ch.thread.is_alive()


def echo(rfile, write, abort):
    write(b'<' + rfile.read() + b'>')


def ended(ch):
    ch.thread.join(WAIT)
    return not ch.thread.is_alive()


def test_a_request_and_its_answer_cross_whole(channel):
    _, relay = channel(echo)
    big = bytes(range(256)) * 700                       # more than one frame each way
    relay.ask(1, big)
    assert relay.answer(1) == (b'<' + big + b'>', P.END)
    assert max(len(p) for _, _, p in relay.frames) <= P.MAX_FRAME


def test_two_requests_run_side_by_side_and_never_mix(channel):
    both = threading.Barrier(2, timeout=WAIT)

    def serve(rfile, write, abort):
        word = rfile.read()
        both.wait()                                     # neither ends before the other began
        for _ in range(20):
            write(word * 1000)
    _, relay = channel(serve)
    relay.ask(1, b'aaaa')
    relay.ask(2, b'bbbb')
    assert relay.answer(1) == (b'aaaa' * 20000, P.END)
    assert relay.answer(2) == (b'bbbb' * 20000, P.END)


@pytest.mark.parametrize('how', ['abort', 'raise'])
def test_a_cut_answer_is_never_an_end_and_leaves_the_others_alone(channel, how):
    def serve(rfile, write, abort):
        if rfile.read() == b'cut':
            write(b'half')
            if how == 'raise':
                raise RuntimeError('boom')
            abort()
        else:
            write(b'whole')
    _, relay = channel(serve)
    relay.ask(1, b'cut')
    assert relay.answer(1) == (b'half', P.RESET)
    relay.ask(2, b'x')
    assert relay.answer(2) == (b'whole', P.END)


def test_a_request_the_relay_cuts_stops_its_answer(channel):
    began, cut, seen = threading.Event(), threading.Event(), []

    def serve(rfile, write, abort):
        rfile.read()
        write(b'one')
        began.set()
        assert cut.wait(WAIT)
        try:
            while True:
                write(b'more')
                time.sleep(0.001)
        except OSError as err:
            seen.append(type(err))
            raise
    _, relay = channel(serve)
    relay.ask(1, b'x')
    assert began.wait(WAIT)
    relay.send(P.RESET, 1)
    cut.set()
    assert relay.answer(1)[1] == P.RESET and seen == [BrokenPipeError]


def test_a_request_cut_before_it_was_whole_is_not_read_as_whole(channel):
    seen = []

    def serve(rfile, write, abort):
        try:
            seen.append(rfile.read())
        except OSError as err:
            seen.append(type(err))
            raise
    _, relay = channel(serve)
    relay.send(P.OPEN, 1)
    relay.send(P.DATA, 1, b'half')
    relay.send(P.RESET, 1)
    assert relay.answer(1) == (b'', P.RESET) and seen == [ConnectionResetError]


def test_the_pipe_ending_cuts_every_open_request(channel):
    waiting, seen = threading.Semaphore(0), []

    def serve(rfile, write, abort):
        waiting.release()
        try:
            rfile.read()
        except OSError as err:
            seen.append(type(err))
            waiting.release()
            raise
    ch, relay = channel(serve)
    relay.send(P.OPEN, 1)
    relay.send(P.OPEN, 2)
    assert waiting.acquire(timeout=WAIT) and waiting.acquire(timeout=WAIT)
    relay.close()
    assert ended(ch)
    assert waiting.acquire(timeout=WAIT) and waiting.acquire(timeout=WAIT)
    assert seen == [ConnectionResetError] * 2


def test_a_request_that_never_comes_whole_is_refused_at_its_deadline(channel):
    seen = []

    def serve(rfile, write, abort):
        try:
            rfile.read()
        except B.Refused as err:
            seen.append(err.status)
    _, relay = channel(serve, read_s=0.05)
    relay.send(P.OPEN, 1)
    relay.send(P.DATA, 1, b'half')
    relay.answer(1)
    assert seen == [408]


def test_a_request_over_its_limit_is_cut_and_its_later_frames_are_dropped(channel):
    ch, relay = channel(echo, request_bytes=10)
    relay.send(P.OPEN, 1)
    relay.send(P.DATA, 1, b'12345678')
    relay.send(P.DATA, 1, b'12345678')
    assert relay.answer(1) == (b'', P.RESET)
    relay.send(P.DATA, 1, b'late')
    relay.send(P.END, 1)
    relay.ask(2, b'ok')
    assert relay.answer(2) == (b'<ok>', P.END)


@pytest.mark.parametrize('more', [b'late', b'far more than the limit'])
def test_what_comes_after_the_end_of_a_request_is_no_part_of_it(channel, more):
    go = threading.Event()

    def serve(rfile, write, abort):
        first = rfile.read(1)
        assert go.wait(WAIT)
        write(first + rfile.read())
    _, relay = channel(serve, request_bytes=10)
    relay.ask(1, b'whole')
    relay.send(P.DATA, 1, more)
    relay.send(P.OPEN, 2)                   # read after it: by its answer the data has arrived
    relay.send(P.RESET, 2)
    relay.answer(2)
    go.set()
    assert relay.answer(1) == (b'whole', P.END)


def test_what_follows_the_request_does_not_hold_up_the_others(channel):
    """serve reads its request and no further; more bytes on that stream wait for nobody."""
    go = threading.Event()

    def serve(rfile, write, abort):
        if rfile.read(1) == b'a':
            assert go.wait(WAIT)
        write(b'done')
    _, relay = channel(serve)
    relay.send(P.OPEN, 1)
    for _ in range(12):
        relay.send(P.DATA, 1, b'a' * 60000)
    relay.ask(2, b'b')
    assert relay.answer(2) == (b'done', P.END)
    go.set()
    assert relay.answer(1) == (b'done', P.END)


def test_one_stream_too_many_is_cut_and_a_place_comes_back(channel):
    go = threading.Event()

    def serve(rfile, write, abort):
        assert go.wait(WAIT)
        write(b'ok')
    _, relay = channel(serve, streams=2)
    for sid in (1, 2, 3):
        relay.ask(sid, b'x')
    assert relay.answer(3) == (b'', P.RESET)
    go.set()
    assert relay.answer(1) == relay.answer(2) == (b'ok', P.END)
    relay.ask(4, b'x')
    assert relay.answer(4) == (b'ok', P.END)


def test_answers_whose_last_frame_is_stuck_do_not_pile_up(channel, monkeypatch):
    alive, most, lock = [0], [0], threading.Lock()
    answer = P.Channel._answer

    def counted(self, sid, request):
        with lock:
            alive[0] += 1
            most[0] = max(most[0], alive[0])
        try:
            answer(self, sid, request)
        finally:
            with lock:
                alive[0] -= 1
    monkeypatch.setattr(P.Channel, '_answer', counted)
    ch, relay = channel(echo, relay=Relay(room=0), write_s=1)      # the relay never reads
    for sid in range(1, 40):
        relay.send(P.OPEN, sid)
        relay.send(P.RESET, sid)
        time.sleep(0.01)
    assert ended(ch)
    assert 0 < most[0] <= 2 * 3


@pytest.mark.parametrize('frames', [
    [(9, 1, b'')], [(0, 1, b'')],
    [(P.DATA, 1, b'x')], [(P.END, 1, b'')], [(P.RESET, 1, b'')],        # never opened
    [(P.OPEN, 0, b'')], [(P.OPEN, 5, b''), (P.OPEN, 5, b'')], [(P.OPEN, 5, b''), (P.OPEN, 4, b'')],
    [(P.OPEN, 1, b'x')], [(P.OPEN, 1, b''), (P.DATA, 1, b'')], [(P.OPEN, 1, b''), (P.END, 1, b'x')],
    [(P.OPEN, 1, b''), (P.DATA, 1, b'x' * (P.MAX_FRAME + 1))]])
def test_what_is_no_frame_ends_the_pipe(channel, frames):
    ch, relay = channel(lambda rfile, write, abort: rfile.read())
    for frame in frames:
        relay.send(*frame)
    assert ended(ch) and relay.closed


def test_a_pipe_that_ends_inside_a_frame_ends_nothing_as_whole(channel):
    ch, relay = channel(echo)
    relay.send(P.OPEN, 1)
    relay.raw(P.HEADER.pack(P.DATA, 1, 10) + b'half')
    relay.close()
    assert ended(ch) and not [f for f in relay.frames if f[0] == P.END]


def test_a_relay_that_stops_reading_ends_the_pipe_and_frees_the_answer(channel):
    freed = threading.Event()

    def serve(rfile, write, abort):
        rfile.read()
        try:
            while True:
                write(b'x' * 1000)
        except OSError:
            freed.set()
            raise
    ch, relay = channel(serve, relay=Relay(room=5000), write_s=0.1)
    relay.ask(1, b'x')
    assert freed.wait(WAIT) and ended(ch) and relay.closed


def test_nothing_starts_once_the_channel_is_closed():
    started = []
    relay = Relay()
    ch = P.Channel(relay, lambda *a: started.append(1), streams=3, request_bytes=10, write_s=1)
    ch.close()
    ch.close()
    ch._take(P.OPEN, 1, b'')
    ch.run()
    assert not started and not ch._open


# ── with the real broker ──

def brokered(b, principal='archeus.x', endpoint=None):
    return lambda rfile, write, abort: b.serve(rfile, write, principal, endpoint, abort=abort)


def test_the_broker_answers_over_the_channel(channel):
    b, calls = broker()
    _, token, _ = issued(b)
    _, relay = channel(brokered(b))
    relay.ask(1, request(token=token).read())
    out, how = relay.answer(1)
    assert out.startswith(b'HTTP/1.1 200') and out.endswith(b'ok') and how == P.END
    assert UPSTREAM_KEY.encode() not in out and len(calls) == 1
    relay.ask(2, request(token='brk_wrong').read())
    out, how = relay.answer(2)
    assert out.startswith(b'HTTP/1.1 401') and how == P.END and len(calls) == 1


def test_an_upstream_that_breaks_in_the_middle_is_a_cut_answer(channel):
    class Breaks(Resp):
        def read1(self, n):
            if self._c:
                return self._c.pop(0)
            raise http.client.IncompleteRead(b'')
    b, _ = broker(send=lambda *a: Breaks(chunks=(b'data: half',)))
    _, token, _ = issued(b)
    _, relay = channel(brokered(b))
    relay.ask(1, request(token=token).read())
    out, how = relay.answer(1)
    assert out.endswith(b'data: half') and how == P.RESET


def upstream(raw):
    """What http.client makes of *raw* and then the end of the connection."""
    class Sock:
        def makefile(self, mode):
            return io.BytesIO(raw)
    resp = http.client.HTTPResponse(Sock(), method='POST')
    resp.begin()
    return resp


@pytest.mark.parametrize('head, body, whole', [
    (b'200 OK\r\nContent-Length: 9', b'{"cut":', False),
    (b'200 OK\r\nContent-Length: 7', b'{"cut":', True),
    (b'200 OK\r\nTransfer-Encoding: chunked', b'7\r\n{"cut":\r\n', False),
    (b'200 OK\r\nTransfer-Encoding: chunked', b'7\r\n{"cut":\r\n0\r\n\r\n', True),
    (b'200 OK\r\nX: y', b'{"cut":', True)])                # no length: its end is all there is
def test_an_answer_shorter_than_it_said_is_cut(channel, head, body, whole):
    b, _ = broker(send=lambda *a: upstream(b'HTTP/1.1 ' + head + b'\r\n\r\n' + body))
    _, token, _ = issued(b)
    _, relay = channel(brokered(b))
    relay.ask(1, request(token=token).read())
    out, how = relay.answer(1)
    assert out.endswith(b'{"cut":') and how == (P.END if whole else P.RESET)


def test_an_error_body_shorter_than_it_said_is_not_passed_on():
    b, _ = broker(send=lambda *a: upstream(
        b'HTTP/1.1 400 Bad\r\nContent-Length: 99\r\n\r\n{"cut":'))
    _, token, _ = issued(b)
    out = []
    row = b.serve(request(token=token), out.append, 'archeus.x')
    assert row['status'] == 400 and b''.join(out).endswith(b'Content-Length: 0\r\nConnection: close\r\n\r\n')


class Refuses(Exception):
    """Like Win32Error: not an OSError."""


def test_a_frame_that_went_out_in_part_ends_the_pipe(channel):
    class Breaks(Relay):
        def write(self, data):
            if data[0] == P.DATA:
                self._part(data[:20])
                raise Refuses('second part')
            super().write(data)
    ch, relay = channel(lambda rfile, write, abort: write(b'x' * 100), relay=Breaks())
    relay.ask(1, b'')
    assert ended(ch) and relay.closed and not relay.frames
    assert len(relay._out) == 20                        # nothing was written into the broken frame


def test_a_pipe_that_refuses_to_close_is_logged_and_raises_nowhere(channel, caplog):
    class Stays(Relay):
        def close(self):
            super().close()
            raise Refuses('CancelIoEx')
    ch, relay = channel(echo, relay=Stays())
    relay.send(9, 1)
    assert ended(ch) and relay.closed
    assert 'could not be closed' in caplog.text


def test_a_read_that_fails_in_windows_ends_the_pipe(channel):
    class Fails(Relay):
        def read(self, n):
            raise Refuses('ReadFile')
    ch, relay = channel(echo, relay=Fails())
    assert ended(ch) and relay.closed
