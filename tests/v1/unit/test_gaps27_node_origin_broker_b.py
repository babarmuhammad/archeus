"""Card T-2174 (P20 probe): the origin native reader and the broker bridge, probed for
fail-open origin checks, hangs on a closed peer and framing a real client can trip.
Fakes only: a recording pipe, a scripted client socket, and a fake process table. The
bridge binds its own 127.0.0.1 port 0 listener the way the existing bridge tests do.

Passing probes pin correct edges no existing test names. Strict xfails name three
defects: origin_native.py:69 with :83-84 (a dead parent cuts the ancestry, and
outside_core still reads True, against attest.py:31-33), broker_bridge.py:295 with :171
(an Expect: 100-continue client is never told to continue), and broker_bridge.py:316-326
(a relay keeps its slot after the client has gone, until the upstream speaks).

Tests:
  test_a_dead_launcher_that_cuts_the_chain_is_not_read_as_outside_core   origin_native.py:69,83-84 (xfail)
  test_an_expect_100_continue_head_is_answered_before_the_body_is_waited_for  broker_bridge.py:295,171 (xfail)
  test_a_client_gone_while_the_upstream_is_silent_gives_its_slot_back    broker_bridge.py:316-326 (xfail)
  test_a_header_name_with_rfc_token_punctuation_is_accepted             broker_bridge.py:35,143
  test_obs_text_and_c1_bytes_are_clean_not_control                     broker_bridge.py:46,88-90
  test_a_head_request_with_a_zero_length_is_an_empty_body_and_frames_so  broker_bridge.py:158-177,180-186
"""

import io
import socket
import threading

import pytest

from archeus.node import broker_bridge as W
from archeus.node.origin_native import RawProcess, native_readers

SESSION = 1
CORE = 10
PEER = 4124


class _Api:
    """The api native_readers asks: a process table, no TCP rows needed for read_process."""

    def __init__(self, table):
        self.table = table

    def tcp_rows(self):
        return []

    def process(self, pid, jobs):
        return self.table.get(pid)

    def core_pid(self):
        return CORE

    def core_session(self):
        return SESSION


def _proc(parent, created, name, alive=True, in_jobs=False):
    return RawProcess(alive, created, parent, name, SESSION, in_jobs)


# ── origin_native: a dead launcher cuts the ancestry, and the peer reads outside Core ──

@pytest.mark.xfail(strict=True, reason='origin_native.py:69 with :83-84 a dead parent ends the walk '
                   'before Core, and outside_core reads True with no proof that no Core process '
                   'is an ancestor (attest.py:31-33 says True only when none is)')
def test_a_dead_launcher_that_cuts_the_chain_is_not_read_as_outside_core():
    table = {
        CORE: _proc(1, 5, 'python.exe', in_jobs=True),
        200: _proc(CORE, 20, 'wxc-exec.exe', alive=False),     # the launcher exited
        PEER: _proc(200, 100, 'claude.exe'),                  # outside every Job, same session
    }
    info = native_readers(_Api(table), core_port=5000, jobs=lambda: ()).read_process(PEER)
    assert info.outside_core is False


# ── broker_bridge: a client that waits for 100 Continue ──

class _Socket:
    """A client socket: *head* is the request head, *body* is what follows it. With *hold*
    the body is withheld until the bridge has sent a 100 Continue, the way a client that
    sent Expect behaves."""

    def __init__(self, head, body=b'', hold=False):
        self._head = io.BytesIO(head)
        self._body = io.BytesIO(body)
        self._hold = hold
        self.sent = bytearray()
        self.gone = False

    def makefile(self, mode):
        return self

    def readline(self, n=-1):
        return self._head.readline(n)

    def read(self, n=-1):
        if self._hold and b'100 Continue' not in self.sent:
            raise socket.timeout('the client waits for 100 Continue')
        return self._body.read(n)

    def sendall(self, data):
        if self.gone:
            raise OSError('the client went away')
        self.sent += data

    def settimeout(self, seconds):
        pass

    def shutdown(self, how):
        pass

    def recv(self, n):
        return b''


class _Pipe:
    def __init__(self, reply=b''):
        self.sent = bytearray()
        self._reply = reply
        self.closed = False

    def sendall(self, data):
        self.sent += data

    def recv(self, n):
        out, self._reply = self._reply, b''
        return out

    def close(self):
        self.closed = True


class _NoTimer:
    """The deadline timer, which these probes never let fire."""

    def __init__(self, *args):
        pass

    def start(self):
        pass

    def cancel(self):
        pass


BODY = b'{"model":"claude-x","messages":[]}'


def _head(*lines):
    return ('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1')


@pytest.mark.xfail(strict=True, reason='broker_bridge.py:295 with :171 an Expect: 100-continue head is '
                   'never answered with 100 Continue, so the client holds its body until its own '
                   'timeout (curl waits one second) and the bridge then refuses with a 400')
def test_an_expect_100_continue_head_is_answered_before_the_body_is_waited_for():
    head = _head('POST /v1/messages HTTP/1.1', 'Host: 127.0.0.1:9', 'Authorization: Bearer brk_x',
                 'Content-Length: %d' % len(BODY), 'Expect: 100-continue')
    sock = _Socket(head, body=BODY, hold=True)
    pipe = _Pipe(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok')
    b = W.Bridge(lambda: pipe, timer=_NoTimer)
    try:
        b.serve(sock)
        assert sock.sent.startswith(b'HTTP/1.1 100 Continue')
    finally:
        b.close()


# ── broker_bridge: a client that goes away while the upstream is silent ──

class _SilentPipe:
    """Core's pipe after the request is relayed: it stays silent for a while, then ends."""

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.sent = bytearray()

    def sendall(self, data):
        self.sent += data

    def recv(self, n):
        self.entered.set()
        self.release.wait(2.0)
        return b''

    def close(self):
        pass


@pytest.mark.xfail(strict=True, reason='broker_bridge.py:316-326 after the relay starts nothing watches '
                   'the client, so a client that disconnects while Core is silent keeps its slot until '
                   'Core speaks or ends; with CONCURRENT=2 two such clients make the bridge busy')
def test_a_client_gone_while_the_upstream_is_silent_gives_its_slot_back():
    head = _head('POST /v1/messages HTTP/1.1', 'Host: 127.0.0.1:9', 'Authorization: Bearer brk_x',
                 'Content-Length: %d' % len(BODY))
    sock = _Socket(head, body=BODY)
    pipe = _SilentPipe()
    b = W.Bridge(lambda: pipe, concurrent=1, timer=_NoTimer)
    server = threading.Thread(target=b.serve, args=(sock,), daemon=True)
    try:
        server.start()
        assert pipe.entered.wait(2.0)           # the request is relayed; Core is silent
        sock.gone = True                        # the client closes its end
        server.join(0.5)
        assert not server.is_alive(), 'the slot is held while the silent upstream says nothing'
    finally:
        pipe.release.set()
        server.join(3.0)
        b.close()


# ── passing probes: correct edges no existing test names ──

def test_a_header_name_with_rfc_token_punctuation_is_accepted():
    req = W.read_request(io.BytesIO(_head('GET /v1/messages HTTP/1.1', 'X-Trace.id!_v: 1')))
    assert req.header('x-trace.id!_v') == '1'


def test_obs_text_and_c1_bytes_are_clean_not_control():
    assert W.clean('caf\xe9') and W.clean('\x85') and W.clean('\x9f')


def test_a_head_request_with_a_zero_length_is_an_empty_body_and_frames_so():
    req = W.read_request(io.BytesIO(_head('HEAD /v1/messages HTTP/1.1', 'Content-Length: 0')))
    assert req.method == 'HEAD' and req.body == b''
    assert b'Content-Length: 0' in W.frame(req)
