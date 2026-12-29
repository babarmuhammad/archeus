"""The TUI's transport to Core (p17-design-gate A3): HTTP and the event stream,
stdlib only. It invents no API semantics: a read returns Core's answer and the
event head it was read at, a refusal keeps Core's status, code and detail, and a
frame is handed on as it arrived. Loopback only: the address is 127.0.0.1 and
the port the discovery file names, and the token goes nowhere else.
"""

import contextlib
import http.client
import io
import json
import re
import socket
import threading
import time
import urllib.error
import urllib.request

from .._api import STREAM_PATH, endpoints

LOOPBACK = '127.0.0.1'
#: a marker `events()` yields when the stream answers, never a frame Core sends
OPENED = ' opened'
#: a marker `events()` yields for a frame whose data is not JSON: dropped, its id still advances
MALFORMED = ' malformed'
TIMEOUT_S = 10
#: creating a project and adding a folder search it first, which Core gives 20 s
SEARCH_TIMEOUT_S = 40
#: recording a snapshot reads every copy it cites and writes them in many commands; the
#: report of a run reads all its records
IMPORT_TIMEOUT_S = 900


def _searches(path):
    parts = path.split('/')
    return path == endpoints.create_project() or (
        len(parts) == 5 and path == endpoints.add_project_folder(parts[3]))


#: longer than Core's heartbeat (15 s), so a quiet stream is not a lost one
STREAM_TIMEOUT_S = 45
#: ASCII digits only: int() would also take '-1', '1_000' and non-ASCII digits
_DECIMAL = re.compile('[0-9]+')
#: the largest answer or error body read; a longer one is refused, never buffered whole
_ANSWER_MAX = 16 << 20
#: one stream line, newline included; an over-long line is dropped, never handed on
_LINE_MAX = 1 << 20
#: the data lines of one stream frame, summed; a longer frame is MALFORMED, never buffered whole
_FRAME_MAX = _ANSWER_MAX
#: the data lines of one stream frame, counted: an empty line costs a list slot, so bytes alone do not bound them
_FRAME_LINES_MAX = 1 << 16


def _body(r, mutating=False):
    try:
        raw = r.read(_ANSWER_MAX + 1)
        if len(raw) > _ANSWER_MAX:
            raise ValueError('answer over the size cap')
        return json.loads(raw or b'null')
    except (ValueError, RecursionError, OSError, http.client.HTTPException) as e:
        detail = {'why': type(e).__name__}
        # a 200 answer to a change that cannot be read: Core answered, so it may have applied it
        if mutating:
            detail['answered'] = True
            # the status Core sent: gui maps status 0 to "Core is not running"
            raise CoreError(getattr(r, 'status', 0) or 0, 'network', detail) from None
        raise CoreError(0, 'network', detail) from None


def _lines(r):
    """The wire lines of a stream, each at most _LINE_MAX bytes. An over-long line is
    read to its end and yielded as None, so no more than one chunk is ever held."""
    while True:
        raw = r.readline(_LINE_MAX + 1)
        if not raw:
            return
        if len(raw) <= _LINE_MAX:
            yield raw
            continue
        while raw and not raw.endswith(b'\n'):
            raw = r.readline(_LINE_MAX + 1)
        yield None


class CoreError(Exception):
    """Core refused, or could not be reached (status 0, code `network`)."""

    def __init__(self, status, code, detail=None):
        super().__init__('%s %s' % (status, code))
        self.status, self.code, self.detail = status, code, detail or {}

    def refusal(self):
        return {'status': self.status, 'code': self.code, 'detail': self.detail}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a, **_k):
        return None


class _DeadlineReader(io.RawIOBase):
    def __init__(self, raw, sock, deadline, clock=None):
        self.raw, self.sock, self.deadline = raw, sock, deadline
        self.clock = clock or time.monotonic

    def readable(self):
        return True

    def readinto(self, buffer):
        left = self.deadline - self.clock()
        if left <= 0:
            raise TimeoutError('Core request deadline')
        self.sock.settimeout(left)
        size = self.raw.readinto(buffer)
        if self.clock() >= self.deadline:
            raise TimeoutError('Core request deadline')
        return size

    def close(self):
        try:
            self.raw.close()
        finally:
            super().close()


class _DeadlineSocket:
    def __init__(self, sock, deadline, clock):
        self.sock, self.deadline, self.clock = sock, deadline, clock

    def __getattr__(self, name):
        return getattr(self.sock, name)

    def sendall(self, data):
        left = self.deadline - self.clock()
        if left <= 0:
            raise TimeoutError('Core request deadline')
        self.sock.settimeout(left)
        self.sock.sendall(data)

    def makefile(self, mode):
        # One raw read is one recv, so headers and chunk framing share the deadline too.
        raw = self.sock.makefile(mode, buffering=0)
        return io.BufferedReader(_DeadlineReader(raw, self.sock, self.deadline, self.clock))


class _DeadlineConnection(http.client.HTTPConnection):
    def __init__(self, *args, deadline, clock=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.deadline = deadline
        self.clock = clock or time.monotonic

    def connect(self):
        self.timeout = self.deadline - self.clock()
        if self.timeout <= 0:
            raise TimeoutError('Core request deadline')
        super().connect()
        self.sock = _DeadlineSocket(self.sock, self.deadline, self.clock)


class _DeadlineHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        def connection(host, **kwargs):
            return _DeadlineConnection(host, deadline=req.deadline, clock=req.clock, **kwargs)
        return self.do_open(connection, req)


#: no proxy from the environment and no followed redirect: the token goes to this
#: port and to nothing a header or a Location line names
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
_DEADLINE_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect,
                                              _DeadlineHTTPHandler)


def _error(e, deadline=None, clock=None):
    try:
        raw = e.read(_ANSWER_MAX + 1)
        body = json.loads(raw or b'{}') if len(raw) <= _ANSWER_MAX else {}
    except (ValueError, RecursionError, OSError, http.client.HTTPException):
        body = {}
    finally:
        with contextlib.suppress(Exception):    # a body-less error object must not replace the refusal
            e.close()    # a body over the cap is only part read: the pooled connection is done with
    if not isinstance(body, dict):
        body = {}
    if deadline is not None and (clock or time.monotonic)() >= deadline:
        raise TimeoutError('Core request deadline')
    error, detail = body.get('error'), body.get('detail')
    return CoreError(e.code, error if isinstance(error, str) and error else 'http_%d' % e.code,
                     detail if isinstance(detail, dict) else {})


class Core:
    """One Core on this computer, reached with the local token."""

    def __init__(self, port, token):
        self.base = 'http://%s:%d' % (LOOPBACK, port)
        self._token = token

    @classmethod
    def local(cls):
        """(Core, None) for the running Core, or (None, why) — the TUI never
        starts Core itself (A4)."""
        from ...infra import discovery
        state, info = discovery.discover()
        if state == 'not_running':
            return None, 'not_running'
        if state == 'unreadable':
            return None, 'unreadable'
        token = discovery.read_local_token()
        if token is None:
            return None, 'no_token'
        return cls(info['port'], token), None

    def rediscover(self):
        """Point this transport at the Core discovery names now: a restart may bring another port."""
        core, _ = Core.local()
        if core is not None:
            self.base, self._token = core.base, core._token

    def _open(self, method, path, body=None, headers=None, timeout=TIMEOUT_S, deadline=None,
              clock=None):
        data = json.dumps(body).encode('utf-8') if method == 'POST' else None
        h = {'Authorization': 'Bearer ' + self._token, 'Accept': 'application/json'}
        if data is not None:
            h['Content-Type'] = 'application/json'
        h.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        req.deadline = deadline
        req.clock = clock
        try:
            opener = _OPENER if deadline is None else _DEADLINE_OPENER
            return opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            try:
                err = _error(e, deadline, clock)
            except TimeoutError:
                # the error body outlived the deadline: Core answered with this status, keep it
                detail = {'why': 'TimeoutError', **({'answered': True} if method == 'POST' else {})}
                err = CoreError(e.code, 'network', detail)
            raise err from None
        except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as e:
            detail = {'why': type(e).__name__}
            # a refused connection never reached Core; any other failure of a POST may have sent it
            if method == 'POST' and not isinstance(getattr(e, 'reason', e), ConnectionRefusedError):
                detail['answered'] = True
            raise CoreError(0, 'network', detail) from None

    def get(self, path, timeout=None, *, deadline=None, clock=None):
        """(Core's answer, the event head it was read at)."""
        timeout = timeout or (IMPORT_TIMEOUT_S if path.startswith(endpoints.import_records() + '/')
                              else TIMEOUT_S)
        clock = clock or time.monotonic
        # total deadline: a Core that trickles bytes cannot hold the read past `timeout`
        deadline = clock() + timeout if deadline is None else min(deadline, clock() + timeout)
        if clock() >= deadline:
            raise CoreError(0, 'network', {'why': 'TimeoutError'})
        with self._open('GET', path, timeout=timeout, deadline=deadline, clock=clock) as r:
            seq = r.headers.get('X-Archeus-Seq')
            body = _body(r)
            if clock() >= deadline:
                raise TimeoutError('Core request deadline')
            try:
                if seq and not _DECIMAL.fullmatch(seq):
                    raise ValueError(seq)
                seq = int(seq) if seq else None
            except ValueError:
                raise CoreError(0, 'network', {'why': 'ValueError'}) from None
            return body, seq

    def post(self, path, body, timeout=None):
        timeout = timeout or (IMPORT_TIMEOUT_S if path == endpoints.import_records()
                              else SEARCH_TIMEOUT_S if _searches(path) else TIMEOUT_S)
        try:
            with self._open('POST', path, body, timeout=timeout,
                            deadline=time.monotonic() + timeout) as r:
                return _body(r, mutating=True)
        except TimeoutError:
            # only an answer read past the deadline gets here: Core replied, so it may have applied the change
            raise CoreError(0, 'network', {'why': 'TimeoutError', 'answered': True}) from None

    def events(self, last_id=None):
        """The raw event stream: yields frames {id?, event, data?}; a comment line
        is a heartbeat. Raises CoreError for a refused stream (401, 410)."""
        headers = {'Accept': 'text/event-stream'}
        if last_id is not None:
            headers['Last-Event-ID'] = str(last_id)
        with self._open('GET', STREAM_PATH, headers=headers, timeout=STREAM_TIMEOUT_S) as r:
            yield {'event': OPENED}            # the stream answered 200, before any frame
            frame, seen, comment, data, skip, size, lines = {'event': 'message'}, False, False, [], False, 0, 0
            for n, raw in enumerate(_lines(r)):
                if raw is None:
                    frame, seen, comment, skip, size, lines = {'event': 'message'}, False, False, True, 0, 0
                    data.clear()
                    continue
                line = raw.decode('utf-8', 'replace').rstrip('\r\n')
                if n == 0:
                    line = line.removeprefix(chr(0xfeff))
                if line:
                    if skip:
                        continue
                    if line.startswith(':'):
                        comment = True
                        continue
                    k, _, v = line.partition(':')
                    v = v[1:] if v.startswith(' ') else v
                    seen = True
                    if k == 'id':
                        # ASCII digits only (isdecimal takes other scripts), and an over-long id is ignored, never int()ed
                        if v.isascii() and v.isdigit() and len(v) <= 18:
                            frame['id'] = int(v)
                    elif k == 'event':
                        frame['event'] = v
                    elif k == 'data':
                        # the newline counts too, so empty data lines reach the cap
                        size += len(v) + 1
                        lines += 1
                        if size <= _FRAME_MAX and lines <= _FRAME_LINES_MAX:
                            data.append(v)
                    continue
                if skip:
                    skip = False
                    continue
                bad = size > _FRAME_MAX or lines > _FRAME_LINES_MAX
                why = 'frame over the size or line cap'
                if any(data) and not bad:
                    try:
                        frame['data'] = json.loads('\n'.join(data))
                    except (ValueError, RecursionError):
                        bad, why = True, 'data is not valid JSON'
                elif data:
                    seen = False
                if bad:
                    yield {'event': MALFORMED, 'reason': why, **({'id': frame['id']} if 'id' in frame else {})}
                elif seen:
                    yield frame
                elif comment:
                    yield {'event': 'heartbeat'}
                frame, seen, comment, data, size, lines = {'event': 'message'}, False, False, [], 0, 0
            if any(data):    # a frame cut off before its blank line still fails as malformed, never handed on
                yield {'event': MALFORMED, 'reason': 'stream ended before the frame was closed',
                       **({'id': frame['id']} if 'id' in frame else {})}


class Stream(threading.Thread):
    """Keeps the one event stream open (the SPA's `lead`, api/stream.ts) and
    posts what happens to *out*: ('signal', name) for the connection machine,
    ('frame', frame) for invalidation. Reconnects with Last-Event-ID; a 410 or a
    `cursor_expired` frame means re-read everything (a resync)."""

    def __init__(self, core, out):
        super().__init__(daemon=True, name='archeus-tui-stream')
        self.core, self.out = core, out
        self._halt = threading.Event()

    def stop(self):
        self._halt.set()

    def run(self):
        last, delay, reread = None, 0.25, False
        while not self._halt.is_set():
            try:
                if last is None:
                    # p15 §13.3: start from the head read first, so a commit made before the
                    # stream opens is replayed; what was read before it is read again
                    reread = True
                    seq = self.core.get(endpoints.sync())[1]
                    last = None if seq is None else str(seq)
                for f in self.core.events(last):
                    if self._halt.is_set():
                        return
                    if f['event'] == OPENED:
                        if reread:
                            reread = False
                            self.out.put(('signal', 'resync'))
                        self.out.put(('signal', 'stream_open'))
                    elif f['event'] == 'cursor_expired':
                        last = None
                        self.out.put(('signal', 'resync'))
                    elif f['event'] == MALFORMED:
                        if f.get('id') is not None:
                            last = f['id']
                    elif f['event'] not in ('shutdown', 'heartbeat'):
                        if f.get('id') is not None:
                            last = f['id']
                        self.out.put(('frame', f))
                        delay = 0.25
            except CoreError as e:
                if e.status == 401:
                    self.out.put(('signal', 'unauthorized'))    # the last item: waits for room, never dropped
                    return
                if e.status == 410:
                    last = None
                    self.out.put(('signal', 'resync'))
            except (OSError, socket.timeout, ValueError, RecursionError, http.client.HTTPException):
                pass
            if self._halt.is_set():
                return
            self.out.put(('signal', 'stream_lost'))
            try:
                self.core.rediscover()
            except Exception:   # a failed discovery read keeps the last endpoint; it must not end the thread
                pass
            self._halt.wait(delay)
            delay = min(delay * 2, 8.0)
