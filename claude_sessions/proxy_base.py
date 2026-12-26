"""Shared machinery for archeus's local proxy daemons.

Two of them exist and they are deliberately separate programs: `failover.py`
relays bytes verbatim and only ever rewrites a request's `model`, while
`gateway.py` owns response framing because it translates between wire formats.
Merging them would put a re-serializer inside the module whose whole contract is
that it does not have one.

What they genuinely share is the boring half — a detached child process, a lock
file, a readiness handshake and a request guard — and that half is subtle enough
that a second hand-written copy would be a second set of the same bugs. So it
lives here once, parameterized by name.

The guard is the part worth reading. Both daemons forward the USER'S upstream
credential, so an unauthenticated request to either spends their quota, and both
listen on a fixed port that is published in this source file. "It's loopback"
excludes nobody: any page in any open tab can POST with `Content-Type:
text/plain` — a CORS-simple request, no preflight to block it — and any other
local process can too.
"""

import hmac
import json
import math
import os
import socket
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

from . import config as _c
from . import netsafe

netsafe.install()

READY_TIMEOUT = 15

#: ThreadingHTTPServer starts one thread per connection with no ceiling; past
#: this a connection is refused at once, never queued on the accept thread.
MAX_CONNECTIONS = 32


class Server(ThreadingHTTPServer):
    """The console window IS the feature for these daemons, so a session killed
    mid-turn may not fill it with tracebacks for a peer that simply went away.

    One class rather than one per daemon: the policy being shared is "which
    exceptions are the user's problem", and two copies of that is two answers —
    which is the same argument `config.log_request_error` itself is built on.
    """

    label = 'proxy'
    # SO_REUSEADDR on Windows lets a local process bind the port first and take
    # every request, bearer key included. Same policy as archeus/api/server.py.
    allow_reuse_address = not sys.platform.startswith('win')

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def server_bind(self):
        if sys.platform.startswith('win'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        _c.log_request_error(self.label, client_address)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            _c.log.warning('%s: connection refused, all %d slots busy', self.label, MAX_CONNECTIONS)
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()   # no thread started, so its finally never releases
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


HANDLER_TIMEOUT = 30    # seconds an idle keep-alive connection may hold its handler thread
HEADER_DEADLINE_S = 5   # seconds a request line and its headers may take, or the connection is cut


class _HeaderDeadline:
    """A connection that stays silent before its request line and headers are
    complete gets HEADER_DEADLINE_S, then its slot back. A recv timeout, not a
    timer that shuts the socket: on Windows shutdown() does not wake a recv
    blocked in another thread, so the handler thread would never end. Restored
    once the headers parse, so a slow body or a long upstream call keeps
    HANDLER_TIMEOUT. Ceiling: a client that drips a byte inside each window
    still holds its slot."""

    def handle_one_request(self):
        self.connection.settimeout(HEADER_DEADLINE_S)
        super().handle_one_request()

    def parse_request(self):
        ok = super().parse_request()
        self.connection.settimeout(self.timeout)
        return ok


def make_server(port, handler, label):
    """Bind 127.0.0.1:<port> (0 = ephemeral, used by tests)."""
    timeout = {} if getattr(handler, 'timeout', None) is not None else {'timeout': HANDLER_TIMEOUT}
    handler = type(handler.__name__, (_HeaderDeadline, handler), timeout)
    srv = Server(('127.0.0.1', port), handler)
    srv.label = label
    return srv


def _same_file(path, st):
    now = os.stat(path)
    return now.st_ino == st.st_ino and now.st_mtime_ns == st.st_mtime_ns


def _started_at(data):
    try:
        t = float((data or {}).get('started') or 0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return t if math.isfinite(t) and t <= time.time() else 0.0


class Daemon:
    """One named background proxy: its lock file, port, readiness marker and
    spawn/stop lifecycle.

    *name* separates everything — two daemons must not share a lock file, and
    the readiness marker is per-name on purpose: a bare connectivity check would
    happily trust any process squatting the port, including the OTHER daemon.
    """

    def __init__(self, name, serve_flag, label=None):
        self.name = name
        self.serve_flag = serve_flag
        self.label = label or name
        self.marker_path = '/__archeus_%s__/health' % name
        self.marker = ('archeus-%s' % name).encode('ascii')

    # ── lock file ──

    def lock_path(self):
        return os.path.join(os.path.dirname(_c.settings_file), '%s.lock' % self.name)

    def read_lock(self):
        p = self.lock_path()
        if not os.path.isfile(p):
            return None
        try:
            with open(p, encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    def write_lock(self, port):
        p = self.lock_path()
        try:
            rec = {'pid': os.getpid(), 'port': int(port), 'started': time.time(),
                   'ctime': _own_ctime()}
        except Exception:
            return
        # a reader holding the file for a moment fails the replace: one retry after it lets go
        if not _c.write_json_atomic(p, rec):
            time.sleep(0.2)
            _c.write_json_atomic(p, rec)

    def clear_lock(self):
        try:
            os.remove(self.lock_path())
        except Exception:
            pass

    def claim_spawn(self, port):
        """True if THIS caller may spawn the daemon; False if someone else already is.

        O_EXCL is the whole point: clearing the lock and then spawning lets two
        callers arriving together (two GUI tabs, or the TUI and the GUI at once)
        both conclude "not running" and both spawn, and the loser's server then
        fails to bind. The claim is written before the spawn, not by the child
        after it starts."""
        p = self.lock_path()
        payload = json.dumps({'pid': os.getpid(), 'port': int(port), 'started': time.time(),
                              'ctime': _own_ctime(), 'claim': True}).encode('utf-8')
        try:
            os.makedirs(os.path.dirname(p), exist_ok=True)
        except Exception:
            pass
        for _attempt in (0, 1):
            try:
                fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                data = self.read_lock()
                fresh = data and time.time() - _started_at(data) < READY_TIMEOUT
                if fresh or (data and pid_alive(data.get('pid')) is True and not _pid_reused(data)):
                    return False        # someone else is on it; go wait
                if data is None:
                    try:
                        judged = os.stat(p)
                    except OSError:
                        continue
                    if time.time() - judged.st_mtime >= READY_TIMEOUT:
                        # unreadable for longer than any claim takes to write: stale. Remove
                        # it only while it is still the file judged, so a claim written
                        # since is kept; the exclusive create below then retries.
                        try:
                            if _same_file(p, judged):
                                os.remove(p)
                        except FileNotFoundError:
                            pass
                        except OSError:
                            return True     # cannot remove it: spawn anyway, as before
                        continue
                if data is not None and self.read_lock() == data:     # a claim written since our read is not ours
                    self.clear_lock()            # stale claim from a dead run — retry once
                continue
            except Exception:
                return True             # can't lock at all; better to spawn than not
            try:
                os.write(fd, payload)
            finally:
                os.close(fd)
            return True
        return False        # both attempts lost to a claim whose payload is not readable yet

    # ── readiness ──

    def is_ready(self, port, timeout=2):
        try:
            with urllib.request.urlopen(
                    'http://127.0.0.1:%d%s' % (int(port), self.marker_path),
                    timeout=timeout) as r:
                return r.read(64).strip() == self.marker
        except Exception:
            return False

    def serves_marker(self, handler):
        """True when *handler* just answered the readiness probe. Called from the
        daemon's own do_GET before any guard, since the probe cannot carry a key."""
        if handler.path != self.marker_path:
            return False
        body = self.marker
        handler.send_response(200)
        handler.send_header('Content-Type', 'text/plain')
        handler.send_header('Content-Length', str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)
        return True

    # ── lifecycle ──

    def ensure(self, port, quiet=False, on_ready=None, extra_args=()):
        """(ok, message). Never raises. Reuses a live daemon; evicts a stale lock
        and respawns. *on_ready* supplies the success message.

        *extra_args* are appended to the child's argv after the port. That is how
        a daemon is PINNED to the provider profile it serves: the id travels in
        the spawn rather than being looked up from the settings once the child is
        running, so the child cannot be handed a different backend by an edit
        that lands between the spawn and its first request."""
        import subprocess
        import sys
        port = int(port)

        def _ok():
            return True, (on_ready() if on_ready else 'running')

        if self.is_ready(port):
            return _ok()

        data = self.read_lock()
        if data and pid_alive(data.get('pid')) is True and str(data.get('port')) == str(port):
            # Alive but not answering the marker yet — give it a moment.
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if self.is_ready(port):
                    return _ok()
                time.sleep(0.3)

        if not self.claim_spawn(port):
            deadline = time.monotonic() + READY_TIMEOUT
            while time.monotonic() < deadline:
                if self.is_ready(port):
                    return _ok()
                time.sleep(0.3)
            return False, '%s did not become ready on port %d' % (self.label, port)

        pkg_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = os.environ.copy()
        env['PYTHONPATH'] = pkg_parent + (
            os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
        cmd = [sys.executable, '-m', 'claude_sessions', self.serve_flag, str(port)]
        cmd += [str(x) for x in extra_args]
        try:
            if quiet:
                subprocess.Popen(
                    cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, env=env, cwd=pkg_parent,
                    creationflags=(getattr(subprocess, 'DETACHED_PROCESS', 0)
                                   | getattr(subprocess, 'CREATE_NO_WINDOW', 0)))
            else:
                # Pass NO std handles: specifying even one sets
                # STARTF_USESTDHANDLES, which makes the child inherit the
                # PARENT's stdout/stderr and defeats CREATE_NEW_CONSOLE — the log
                # would then be written into the TUI's alternate screen buffer
                # and corrupt it.
                subprocess.Popen(
                    cmd, env=env, cwd=pkg_parent,
                    creationflags=getattr(subprocess, 'CREATE_NEW_CONSOLE', 0))
        except Exception as e:
            _c.log.exception('%s: spawn failed', self.name)
            self.clear_lock()       # release the claim, or nothing may ever retry
            return False, 'could not start %s: %s' % (self.label, e)

        deadline = time.monotonic() + READY_TIMEOUT
        while time.monotonic() < deadline:
            if self.is_ready(port):
                return _ok()
            time.sleep(0.4)
        return False, ('%s did not come up on port %d — port may be in use by '
                       'another process' % (self.label, port))

    def stop(self):
        """(ok, message). Terminates the daemon named in the lock file. The lock
        goes only once the daemon is gone or its pid is another process's: a
        refused stop leaves it, or the daemon would be orphaned."""
        data = self.read_lock()
        pid = (data or {}).get('pid')
        if not pid:
            self.clear_lock()
            return True, 'no %s recorded' % self.label
        if data.get('claim'):       # the pid is the caller spawning the daemon, never the daemon
            if time.time() - _started_at(data) < READY_TIMEOUT or (
                    pid_alive(pid) is True and not _pid_reused(data)):
                return False, '%s is still starting' % self.label
            self.clear_lock()
            return True, 'no %s recorded' % self.label
        if pid_alive(pid) is False:
            self.clear_lock()
            return True, '%s already gone' % self.label
        # a crashed daemon's pid may now belong to a stranger: only the process
        # created when the lock was written is stopped
        from . import proc
        ctime = data.get('ctime')
        if proc.kill_pid_tree(pid, ctime):
            # a kill issued is not a daemon gone: the lock stays while the pid answers
            if pid_alive(pid) is not True:
                self.clear_lock()
                return True, 'stopped'
            return False, '%s pid %s is still running after the stop' % (self.label, pid)
        if ctime is None:
            # an old lock was written after its daemon started, so a pid that started
            # after the lock is a stranger's, and waiting on it would wedge every spawn.
            # A file's time can trail the clock by a tick, so a start within 2 s of the
            # lock is not told apart.
            started = proc.process_started_at(pid)
            if started is not None and os.path.getmtime(self.lock_path()) < started - 2:
                self.clear_lock()
                return True, 'pid %s started after the %s lock was written: lock cleared' % (pid, self.label)
            return False, ('the %s lock has no creation time (written by an older version) '
                           'and pid %s cannot be told from it; if pid %s is not the %s, '
                           'delete %s' % (self.label, pid, pid, self.label, self.lock_path()))
        now = proc.process_create_time(pid)
        if now is not None and now != ctime:
            self.clear_lock()
            return False, 'pid %s is not the %s that wrote the lock' % (pid, self.label)
        return False, 'could not stop pid %s' % pid


def _own_ctime():
    from . import proc
    return proc.process_create_time(os.getpid())


def pid_alive(pid):
    """True/False, or None when undeterminable (caller decides)."""
    from . import proc
    return proc.pid_alive(pid)


def _pid_reused(data):
    """True when the lock's pid is a live process other than the one that wrote the lock.
    A lock without a creation time cannot be told apart, so it is not reused. A start
    claim without one is reused once it is a day old: no spawn lasts that long, and
    a claim that never got its creation time must not block stop and claim_spawn forever."""
    from . import proc
    ctime = data.get('ctime')
    if ctime is None:
        if not data.get('claim'):
            return False
        try:
            raw = float(data.get('started') or 0)
        except (TypeError, ValueError, OverflowError):
            raw = 0.0
        # a start a day or more off the clock either way is garbage or long gone: released. A start
        # slightly ahead is a clock step back (13e0bf87) and is released a day after it, not never
        if not math.isfinite(raw):
            raw = 0.0
        return abs(time.time() - raw) > 86400
    now = proc.process_create_time(data.get('pid'))
    return now is not None and now != ctime


def guard(handler, key, marker_path, label):
    """True to proceed; otherwise a 403 has already been written.

    Three checks, cheapest first:

      Host    — a DNS-rebound request carries the attacker's hostname, so an
                allowlist here is the only real rebinding defense.
      browser — every browser sends at least one of Origin/Referer/Sec-Fetch-*
                on every fetch; Claude Code's HTTP client sends none. One check
                kills the whole browser-origin class, key or no key.
      bearer  — when a key is configured, require it. config.provider_env hands
                it to the session as ANTHROPIC_AUTH_TOKEN, which Claude Code
                sends as `Authorization: Bearer`.
    """
    hosts = handler.headers.get_all('Host') or ['']
    host = hosts[0].strip().lower()
    port = handler.server.server_address[1]
    if len(hosts) > 1 or host not in ('127.0.0.1:%d' % port, 'localhost:%d' % port,
                                      '[::1]:%d' % port):
        return deny(handler, label, 'bad host')
    if not handler.path.startswith('/'):
        # an absolute or authority-form target is forwarded as the path, and a proxy
        # upstream would route it to the host it names, not to the configured one
        return deny(handler, label, 'bad request target')
    for h in ('Origin', 'Sec-Fetch-Site', 'Sec-Fetch-Mode', 'Referer'):
        if any(handler.headers.get_all(h) or []):
            return deny(handler, label, 'browser-originated request')
    key = (key or '').strip()
    if key and not (handler.path == marker_path and handler.command == 'GET'):
        authz = handler.headers.get('Authorization') or ''
        if authz[:7].lower() == 'bearer ':
            authz = authz[7:]
        got = (handler.headers.get('x-api-key') or authz or '').strip()
        # bytes, not str: compare_digest raises TypeError on non-ASCII str. Both
        # sides are encoded the same injective way, so distinct credentials stay
        # distinct; 'surrogatepass' keeps a stray surrogate from raising.
        if not hmac.compare_digest(got.encode('utf-8', 'surrogatepass'),
                                   key.encode('utf-8', 'surrogatepass')):
            return deny(handler, label, 'bad credentials')
    return True


def deny(handler, label, why):
    # Drain the request body FIRST. The guard runs before anything reads it, so
    # replying and closing leaves unread bytes in the socket: on Windows that
    # surfaces as an RST the client sees instead of the 403, intermittently and
    # depending on timing. Draining costs a read of an already-buffered body and
    # makes the refusal arrive reliably.
    lengths = {v.strip() for v in handler.headers.get_all('Content-Length') or []}
    if len(lengths) > 1:
        handler.close_connection = True     # conflicting framing: no length to drain, as read_body
    cl = lengths.pop() if len(lengths) == 1 else ''
    n = int(cl) if cl.isascii() and cl.isdigit() and len(cl) <= 12 else 0    # no int() on an unbounded digit run
    if 'chunked' in ' '.join(handler.headers.get_all('Transfer-Encoding') or []).lower():
        handler.close_connection = True     # no length to drain: do not reuse the socket
    if cl not in ('', '0') and not 0 < n <= 1 << 20:
        handler.close_connection = True     # a declared body this will not drain stays unread
    if 0 < n <= 1 << 20 and not handler.close_connection:
        try:
            handler.rfile.read(n)
        except Exception:
            pass
    write_json(handler, 403, {'type': 'error', 'error': {
        'type': 'permission_error',
        'message': 'archeus %s: refused (%s)' % (label, why)}})
    return False


MAX_BODY = 64 * 1024 * 1024


def read_body(handler, label):
    """The request body, or None once a 400 or 413 has been written. Both proxies
    read through here: a body that cannot be framed (chunked, or Content-Length
    malformed or differing between duplicates) and one over MAX_BODY are refused,
    and the socket is closed, since bytes left unread would open the next request."""
    lengths = {v.strip() for k, v in handler.headers.items() if k.lower() == 'content-length'}
    te = ' '.join(v for k, v in handler.headers.items() if k.lower() == 'transfer-encoding')
    if 'chunked' in te.lower() or len(lengths) > 1 or not all(v.isascii() and v.isdigit() for v in lengths):
        handler.close_connection = True
        write_json(handler, 400, {'type': 'error', 'error': {
            'type': 'invalid_request_error',
            'message': 'archeus %s: refused (unframed or conflicting request body)' % label}})
        return None
    raw = lengths.pop() if lengths else '0'
    n = int(raw) if len(raw) <= 12 else MAX_BODY + 1    # no int() on an unbounded digit run
    if n > MAX_BODY:
        handler.close_connection = True
        write_json(handler, 413, {'type': 'error', 'error': {
            'type': 'request_too_large',
            'message': 'archeus %s: request body over %d bytes' % (label, MAX_BODY)}})
        return None
    try:
        body = handler.rfile.read(n) if n else b''
    except TimeoutError:
        handler.close_connection = True
        write_json(handler, 408, {'type': 'error', 'error': {
            'type': 'request_timeout',
            'message': 'archeus %s: request body not received in time' % label}})
        return None
    if len(body) != n:
        handler.close_connection = True
        write_json(handler, 400, {'type': 'error', 'error': {
            'type': 'invalid_request_error',
            'message': 'archeus %s: refused (request body shorter than its Content-Length)' % label}})
        return None
    return body


def write_json(handler, code, obj):
    try:
        body = json.dumps(obj, allow_nan=False).encode('utf-8')
    except ValueError:              # a NaN or Infinity is not JSON: refuse, never write it
        code, body = 502, b'{"type":"error","error":{"type":"api_error","message":"archeus: the reply held a non-finite number"}}'
    handler.send_response(code)
    handler.send_header('Content-Type', 'application/json')
    handler.send_header('Content-Length', str(len(body)))
    handler.end_headers()
    try:
        handler.wfile.write(body)
    except Exception:
        pass
