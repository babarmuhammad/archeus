"""Gap probes for claude_sessions/proxy_base.py (T-1813).

Not yet pinned by tests/test_gaps3 (guard branches), tests/test_gaps7 (guard
credential compare), tests/test_gaps21 (is_ready, read_lock, serves_marker,
ensure happy and never-up paths) or tests/test_failover (claim, stop).

Probes: a duplicate Host header parsed by the stdlib is judged by its first
occurrence only (guard, :306); a chunked request body is not drained before the
refusal (deny, :334-341); Content-Length is parsed with int(), which accepts
signs and underscores (deny, :335); a presented credential is never echoed in
the refusal or logged (guard, :316-324; deny, :343-345); Server.handle_error
logs the peer address and label only, and says nothing for a peer that went
away (Server, :48-49; config.log_request_error); read_lock treats undecodable
bytes as absent (:84-89); write_lock swallows a failed write (:91-99); the
lock is written before the spawn and a stale claim is taken over (claim_spawn,
:115-139); a second claimer must not clear a claim written between its read and
its clear (:126-130, a defect); ensure clears its claim when Popen itself fails
(:225-228); ensure spawns with no std handles unless quiet (:209-224); a
non-integer port in a lock is outside ensure's contract (:187, a defect); stop
honours a fresh claim and clears a stale one (:247-251); is_ready reads the
marker through urlopen on 127.0.0.1 (:143-150).

Seams: every subprocess.Popen, urllib urlopen, os.open/os.makedirs failure and
pid_alive answer is faked; lock files live under tmp_path via the settings
path; request objects are recording fakes or stdlib HTTPMessage parsed from
bytes. No socket is opened and no process is started.
"""

import http.client
import io
import json
import logging
import os
import subprocess
import sys
import time
import types

import pytest

from claude_sessions import config as _c
from claude_sessions import proxy_base

PORT = 20131
LABEL = 'mine'
GOOD_HOST = '127.0.0.1:%d' % PORT
MARKER = '/__archeus_mine__/health'
TOKEN = 'SECRET-PROBE-TOKEN-42'


@pytest.fixture(autouse=True)
def _pin_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))


def _daemon():
    return proxy_base.Daemon(LABEL, '--mine')


def _sequence(*answers):
    it = iter(answers)
    return lambda port, timeout=2: next(it)


class _Headers:
    def __init__(self, init):
        self._d = {k.lower(): v for k, v in init.items()}

    def get(self, name, default=None):
        return self._d.get(name.lower(), default)

    def get_all(self, name, default=None):
        return [self._d[name.lower()]] if name.lower() in self._d else default


class _Handler:
    def __init__(self, headers, path='/v1/messages', port=PORT):
        self.headers = headers
        self.close_connection = False           # the stdlib's keep-alive default
        self.path = path
        self.server = types.SimpleNamespace(server_address=('127.0.0.1', port))
        self.reads = []
        self.code = None
        self.sent = {}
        self.out = bytearray()
        self.rfile = types.SimpleNamespace(read=self._read)
        self.wfile = types.SimpleNamespace(write=self._write)

    def _read(self, n):
        self.reads.append(n)
        return b''

    def _write(self, b):
        self.out += b
        return len(b)

    def send_response(self, code):
        self.code = code

    def send_header(self, name, value):
        self.sent[name.lower()] = value

    def end_headers(self):
        pass


class _Resp:
    def __init__(self, body):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        return self._body if n < 0 else self._body[:n]


# ── header parsing as the stdlib hands it over ───────────────

def test_a_duplicate_host_header_is_refused_not_judged_by_its_first_copy():
    """Source: proxy_base.py:306 reads one Host via headers.get, which returns
    the first occurrence. The stdlib server does not reject a second Host, so a
    request with the loopback Host first and an attacker Host second reaches
    guard. RFC 9112 3.2 requires a 400 for two Host fields."""
    raw = ('Host: %s\r\nHost: evil.example\r\nAuthorization: Bearer k\r\n\r\n'
           % GOOD_HOST).encode('latin-1')
    headers = http.client.parse_headers(io.BytesIO(raw))
    h = _Handler(headers)
    assert proxy_base.guard(h, 'k', MARKER, LABEL) is False


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/proxy_base.py:334-338 drains only a '
                          'Content-Length body; a chunked body is left unread so the '
                          'refusal can still be reset on Windows, the case :328-333 '
                          'says the drain prevents')
def test_a_chunked_denied_request_body_is_drained_before_the_refusal():
    """Source: proxy_base.py:334-338 computes n from Content-Length only, so a
    chunked request (no Content-Length) reads nothing and replies at once. The
    comment at :328-333 says draining is what makes the refusal arrive."""
    h = _Handler(_Headers({'Transfer-Encoding': 'chunked'}))
    assert proxy_base.deny(h, LABEL, 'bad host') is False
    assert h.reads, 'chunked body left unread before the 403'
    assert h.code == 403


def test_a_denied_request_whose_socket_is_closing_is_not_drained():
    """deny() sets close_connection when the framing is untrusted (chunked here), so
    the socket dies after the 403 and nothing is reused. A drain of the declared length
    then reads chunk framing, or the next pipelined request, on a socket about to close;
    worse, a body that never comes pins the thread."""
    h = _Handler(_Headers({'Content-Length': '1048576', 'Transfer-Encoding': 'chunked'}))
    assert proxy_base.deny(h, LABEL, 'bad host') is False
    assert h.close_connection is True and h.code == 403
    assert h.reads == []


def test_a_non_digit_content_length_drains_nothing():
    """Source: proxy_base.py:335-338. int() accepts a leading sign, underscores
    and surrounding space, so Content-Length '+5' or '1_0' makes deny call
    rfile.read(5) or rfile.read(10). The request framing says the body is empty,
    so the read blocks on bytes that never come."""
    for bad in ('+5', '1_0'):
        h = _Handler(_Headers({'Content-Length': bad}))
        assert proxy_base.deny(h, LABEL, 'bad host') is False
        assert h.reads == [], bad


def test_a_denied_body_left_undrained_closes_the_socket_before_the_403():
    """deny() drains only a body of 1..1 MiB. A larger declared body, or one whose
    Content-Length does not parse, is left unread on a keep-alive socket, and the next
    request is read from those bytes. Such a socket must close, as read_body does. A
    zero-length body has nothing to leave behind and keeps the socket."""
    for bad in ('2000000', '+5'):
        h = _Handler(_Headers({'Content-Length': bad}))
        assert proxy_base.deny(h, LABEL, 'bad host') is False
        assert h.close_connection is True, bad
    h = _Handler(_Headers({'Content-Length': '0'}))
    assert proxy_base.deny(h, LABEL, 'bad host') is False
    assert h.close_connection is False


# ── refusals never carry or log the credential ───────────────

def test_a_refused_credential_is_neither_echoed_in_the_403_nor_logged(caplog):
    """Source: proxy_base.py:316-324 compares the presented value and denies with
    a fixed message; deny (:343-345) writes only the label and the reason. The
    presented token must appear in neither the response body nor any log record,
    for either the bearer or the x-api-key carrier."""
    caplog.set_level(logging.DEBUG)
    for headers in ({'Host': GOOD_HOST, 'Authorization': 'Bearer ' + TOKEN},
                    {'Host': GOOD_HOST, 'x-api-key': TOKEN}):
        h = _Handler(_Headers(headers))
        assert proxy_base.guard(h, 'k', MARKER, LABEL) is False
        assert json.loads(bytes(h.out))['error']['message'] == \
            'archeus mine: refused (bad credentials)'
        assert TOKEN.encode() not in bytes(h.out)
    assert TOKEN not in caplog.text


def test_handle_error_logs_the_peer_and_label_but_never_the_request(caplog):
    """Source: proxy_base.py:48-49 hands the exception to config.log_request_error,
    which logs who (the label) and the peer address (config.py:92-95). The request
    object is never passed on, so header text cannot reach the log."""
    caplog.set_level(logging.DEBUG, logger='archeus')
    srv = types.SimpleNamespace(label='proxy')
    try:
        raise RuntimeError('boom')
    except RuntimeError:
        proxy_base.Server.handle_error(srv, 'REQ-HEADERS-SECRET', ('10.1.2.3', 5555))
    messages = [r.getMessage() for r in caplog.records if r.name == 'archeus']
    assert messages == ['proxy: request from 10.1.2.3 failed']
    assert 'REQ-HEADERS-SECRET' not in caplog.text


@pytest.mark.parametrize('exc_type', [ConnectionResetError, BrokenPipeError, ConnectionAbortedError])
def test_handle_error_is_silent_for_a_peer_that_went_away(caplog, exc_type):
    """Source: proxy_base.py:48-49 and config.py:72,92-93. A peer that closed the
    window mid-request is dropped, not logged as a fault."""
    caplog.set_level(logging.DEBUG, logger='archeus')
    srv = types.SimpleNamespace(label='proxy')
    try:
        raise exc_type('gone')
    except exc_type:
        proxy_base.Server.handle_error(srv, None, ('10.1.2.3', 5555))
    assert [r for r in caplog.records if r.name == 'archeus'] == []


# ── lock file ────────────────────────────────────────────────

def test_read_lock_treats_undecodable_bytes_as_no_lock():
    """Source: proxy_base.py:84-89. A lock damaged to invalid UTF-8 raises inside
    the open/json block, which the bare Exception catch turns into None."""
    d = _daemon()
    with open(d.lock_path(), 'wb') as f:
        f.write(b'\xff\xfe{"pid": 1}')
    assert d.read_lock() is None


def test_write_lock_records_pid_port_and_creation_time_and_swallows_a_failed_write(monkeypatch):
    """Source: proxy_base.py:91-99. A successful write round-trips the pid, the
    int port and the creation time; a failure (makedirs raising) is swallowed and
    leaves no lock behind."""
    d = _daemon()
    d.write_lock('4321')
    data = d.read_lock()
    assert data['pid'] == os.getpid() and data['port'] == 4321
    assert 'ctime' in data and 'claim' not in data

    d.clear_lock()

    def refuse(*a, **k):
        raise PermissionError('denied')

    monkeypatch.setattr(os, 'makedirs', refuse)
    d.write_lock(4321)
    assert not os.path.exists(d.lock_path())


def test_claim_spawn_refuses_a_fresh_claim_and_leaves_it_untouched():
    """Source: proxy_base.py:126-129. A claim younger than READY_TIMEOUT belongs
    to another caller; this caller must go and wait, and the file stays as it was."""
    d = _daemon()
    before = {'pid': 1, 'port': 4321, 'started': time.time(), 'claim': True}
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        json.dump(before, f)
    assert d.claim_spawn(4321) is False
    assert d.read_lock() == before


def test_claim_spawn_takes_over_a_stale_claim_and_records_itself_before_spawning(monkeypatch):
    """Source: proxy_base.py:107-139. A claim whose pid is dead and whose start is
    older than READY_TIMEOUT is cleared and retaken; the new file carries this
    process's pid and claim=True, written by the caller, not the child."""
    monkeypatch.setattr(proxy_base, 'pid_alive', lambda pid: False)
    d = _daemon()
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        json.dump({'pid': 99999999, 'port': 4321, 'started': 0}, f)
    assert d.claim_spawn(4321) is True
    data = d.read_lock()
    assert data['pid'] == os.getpid() and data['claim'] is True and data['port'] == 4321


def test_claim_spawn_proceeds_without_a_lock_when_the_lock_cannot_be_created(monkeypatch):
    """Source: proxy_base.py:132-133. When os.open fails for a reason other than an
    existing file, the caller spawns anyway ('better to spawn than not'). No lock
    file is produced."""
    d = _daemon()
    real_open = os.open

    def fail_for_our_lock(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(d.lock_path()):
            raise PermissionError('no lock for you')
        return real_open(path, *a, **k)

    monkeypatch.setattr(os, 'open', fail_for_our_lock)
    assert d.claim_spawn(4321) is True
    assert not os.path.exists(d.lock_path())


def test_a_claimer_does_not_clear_a_claim_another_caller_wrote_after_its_read(monkeypatch):
    """Source: proxy_base.py:122-139. Caller B reads a stale claim (:126), caller A
    clears it and takes its own O_EXCL claim, then B runs clear_lock (:130) and
    removes A's fresh claim, retries and returns True. Both callers then spawn
    the daemon, which is the double spawn O_EXCL exists to stop (:107-114)."""
    monkeypatch.setattr(proxy_base, 'pid_alive', lambda pid: False)
    a = _daemon()
    b = _daemon()
    with open(b.lock_path(), 'w', encoding='utf-8') as f:
        json.dump({'pid': 99999999, 'port': 4321, 'started': 0}, f)

    real_read = b.read_lock
    a_won = []

    def read_then_lose_the_race():
        data = real_read()
        if not a_won:
            a_won.append(a.claim_spawn(4321))
        return data

    monkeypatch.setattr(b, 'read_lock', read_then_lose_the_race)
    assert b.claim_spawn(4321) is False
    assert a_won == [True]


# ── ensure: spawn wiring and its failure paths ───────────────

def test_ensure_clears_its_claim_when_the_spawn_itself_fails(monkeypatch):
    """Source: proxy_base.py:225-228. A Popen failure is reported as a message,
    and the claim written at :195 is released so a later caller can retry."""
    d = _daemon()
    monkeypatch.setattr(d, 'is_ready', _sequence(False))

    def no_such_exe(*a, **k):
        raise OSError('no such exe')

    monkeypatch.setattr(subprocess, 'Popen', no_such_exe)
    ok, msg = d.ensure(4321)
    assert ok is False
    assert msg == 'could not start mine: no such exe'
    assert not os.path.exists(d.lock_path())


def test_ensure_spawns_with_no_std_handles_unless_quiet(monkeypatch):
    """Source: proxy_base.py:209-224. A non-quiet spawn passes no stdin/stdout/
    stderr at all: giving one makes the child inherit the parent's handles and
    writes its log into the TUI screen (:217-221). A quiet spawn sends all three
    to DEVNULL. Both run from the package's parent with PYTHONPATH set first."""
    pkg_parent = os.path.dirname(os.path.dirname(os.path.abspath(proxy_base.__file__)))
    seen = []

    def record(cmd, **kw):
        seen.append((cmd, kw))

    for quiet in (False, True):
        d = _daemon()
        d.clear_lock()
        monkeypatch.setattr(d, 'is_ready', _sequence(False, True))
        monkeypatch.setattr(subprocess, 'Popen', record)
        assert d.ensure(4321, quiet=quiet) == (True, 'running')
        cmd, kw = seen[-1]
        assert cmd[:3] == [sys.executable, '-m', 'claude_sessions'] and cmd[-2:] == ['--mine', '4321']
        assert kw['cwd'] == pkg_parent
        assert kw['env']['PYTHONPATH'].split(os.pathsep)[0] == pkg_parent
        if quiet:
            assert kw['stdin'] is subprocess.DEVNULL
            assert kw['stdout'] is subprocess.DEVNULL and kw['stderr'] is subprocess.DEVNULL
        else:
            assert not {'stdin', 'stdout', 'stderr'} & set(kw)


def test_ensure_does_not_raise_on_a_lock_with_a_non_integer_port(monkeypatch):
    """Source: proxy_base.py:186-187. A lock that names a live pid with a port that
    is not an integer makes int() raise ValueError inside ensure, against the
    'Never raises' contract in its docstring (:168)."""
    monkeypatch.setattr(proxy_base, 'pid_alive', lambda pid: True)
    d = _daemon()
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        json.dump({'pid': os.getpid(), 'port': 'abc'}, f)
    monkeypatch.setattr(d, 'is_ready', lambda port, timeout=2: False)
    ok, _msg = d.ensure(4321)
    assert ok is False


# ── stop: claim branches ─────────────────────────────────────

def test_stop_reports_a_fresh_claim_as_still_starting_and_clears_a_stale_one():
    """Source: proxy_base.py:242-251. The pid in a claim is the spawning caller, so
    stop never kills it: a fresh claim is refused with the lock kept, and a stale
    one is cleared. No lock at all is reported as nothing recorded."""
    d = _daemon()
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        json.dump({'pid': 1, 'claim': True, 'started': time.time()}, f)
    assert d.stop() == (False, 'mine is still starting')
    assert os.path.exists(d.lock_path())

    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        json.dump({'pid': 1, 'claim': True, 'started': 0}, f)
    assert d.stop() == (True, 'no mine recorded')
    assert not os.path.exists(d.lock_path())

    assert d.stop() == (True, 'no mine recorded')


# ── readiness over urlopen ───────────────────────────────────

def test_is_ready_reads_the_marker_on_loopback_and_refuses_anything_else(monkeypatch):
    """Source: proxy_base.py:143-150. The probe goes to 127.0.0.1 at the daemon's
    own marker path, trims the body, and matches only this daemon's marker; another
    daemon's marker, a transport error and a missing body are all not ready."""
    d = _daemon()
    seen = []
    replies = {'mine': _Resp(b'archeus-mine\n'), 'other': _Resp(b'archeus-other')}

    def fake_urlopen(url, timeout=None):
        seen.append(url)
        if url.endswith('/other'):
            return replies['other']
        if url.endswith('/gone'):
            raise OSError('refused')
        return replies['mine']

    monkeypatch.setattr(proxy_base.urllib.request, 'urlopen', fake_urlopen)
    assert d.is_ready(4321) is True
    assert seen == ['http://127.0.0.1:4321' + MARKER]
    assert d.is_ready(4321) is True

    replies['mine'] = replies['other']
    assert d.is_ready(4321) is False

    monkeypatch.setattr(d, 'marker_path', '/gone')
    assert d.is_ready(4321) is False
