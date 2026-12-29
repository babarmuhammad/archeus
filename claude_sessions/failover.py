"""Failover proxy — retry a dead model instead of hanging on it.

Claude Code sends every conversation turn as a fresh POST /v1/messages, and when
one fails it retries the SAME request against the SAME model ~10x with backoff.
So a model deregistered upstream ("minimax-m3-free is not supported", HTTP 401)
or a tool schema the backing provider rejects (Gemini 400s on a JSON-Schema node
carrying `properties` without `"type": "object"` — e.g. Notion MCP's rich_text)
makes a session look frozen forever. Nothing retried a *different* model: Claude
Code has no such concept, and archeus only set ANTHROPIC_BASE_URL and walked
away.

This proxy sits between claude.exe and the real upstream. It does NOT translate
protocols — OmniRoute already speaks the Anthropic Messages API natively, so the
job is purely to forward bytes and, when a turn errors BEFORE any response body
byte has reached the client, rewrite the request's `model` and try the next
candidate. Request-level retry IS per-turn failover, because every turn is its
own request.

Runs as a DETACHED child process for the same reason as
memory.spawn_background_worker: the GUI launches sessions with
CREATE_NEW_CONSOLE (gui.py) and detached `cmd /c start` (gui_api.py), and the
user can then close archeus. An in-process thread would die with it and leave
every live session with connection-refused on every turn — strictly worse than
the bug being fixed. Unlike that worker this spawns with CREATE_NEW_CONSOLE, not
CREATE_NO_WINDOW: the original complaint was not "a model died", it was "I could
not see that a model died", so the routing log is the feature.
"""

import contextlib
import http.client
import json
import os
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler

from archeus.core.redact import redact

from . import config as _c
from . import proxy_base as _proxy
from .omniroute import _banner_url
from .render import clean

_CONNECT_TIMEOUT = 10      # upstream is loopback; this is a safety net only
_FIRST_BYTE_TIMEOUT = 45   # per candidate, waiting for status+headers
_TOTAL_BUDGET = 90         # wall clock across ALL candidates for one request
_IDLE_TIMEOUT = 300        # after the commit point: upstream silent this long ends the relay
_CHUNK = 65536
# a key refused or a quota spent says nothing about the model, so it is never learned
_NOT_A_MODEL_VERDICT = (401, 403, 429)
# the account itself refused (forbidden, quota): no other candidate is sent with this key
_ACCOUNT_REFUSED = (403, 429)
# an account that refused us is skipped by routing for this long; a 429 names its own window
_COOL_REFUSED = 60
_COOL_CAP = 900
_cooling = {}              # profile id -> time.monotonic() deadline
_LOG_MAX = 1 << 20


def _cooldown(status, retry_after):
    if status != 429:
        return _COOL_REFUSED
    try:
        secs = int(retry_after)
    except (TypeError, ValueError):
        return _COOL_REFUSED
    return _COOL_REFUSED if secs < 0 else min(secs, _COOL_CAP)

#: lock file, readiness marker, spawn/stop — shared with gateway.py, which is a
#: SIBLING and not a mode of this module: it re-serializes response bodies and
#: this one must never be able to.
#:
#: ONE DAEMON PER PROFILE, named after it. `Daemon` derives the lock file and
#: the readiness marker from the name, so two profiles get both for free — and
#: both are load-bearing: a bare connectivity check on a port would happily
#: trust whatever is squatting it, including the OTHER profile's proxy, and a
#: shared lock would let one profile's daemon be reported as the other's.
def _daemon(prof):
    return _proxy.Daemon('failover-%s' % (prof or {}).get('id', ''),
                         '--failover-serve', 'failover proxy')


#: The profile THIS process serves, pinned by argv at spawn (serve_cli) and
#: never re-chosen. The handler re-reads the profile by this id on every
#: request, so editing its URL still takes effect immediately — but no request
#: can ever be answered with another profile's upstream or credential, which is
#: what a singleton reading the global settings per request used to do.
_SERVING = ''


def _serving_daemon():
    """The Daemon object for the profile this process serves.

    Built from `_SERVING` rather than kept as a second global, and the marker is
    read OFF it rather than re-formatted here: `Daemon` derives both the lock
    path and the marker from the name, and a second copy of that format is a
    second thing to keep in step with it."""
    return _daemon({'id': _SERVING})


def _marker_path():
    return _serving_daemon().marker_path


def _marker():
    return _serving_daemon().marker

_HOP_BY_HOP = frozenset((
    'host', 'content-length', 'connection', 'proxy-connection', 'keep-alive',
    'proxy-authenticate', 'proxy-authorization', 'te', 'trailer',
    'transfer-encoding', 'upgrade', 'accept-encoding',
    'x-api-key', 'authorization',
))

_print_lock = threading.Lock()


def log_path():
    return os.path.join(os.path.dirname(_c.settings_file), 'failover.log')


def _cut_socket(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


@contextlib.contextmanager
def _deadline(conn, seconds):
    """Cut conn's socket if the block outlives seconds. cancel() cannot stop a callback
    that already started, so the cut checks a flag under the same lock the block-exit
    takes: a late callback sees the block closed and does nothing."""
    lock = threading.Lock()
    state = {'open': True, 'fired': False}

    def cut():
        with lock:
            if state['open'] and conn.sock is not None:
                state['fired'] = True
                _cut_socket(conn.sock)

    timer = threading.Timer(seconds, cut)
    timer.start()
    try:
        yield state
    finally:
        with lock:
            state['open'] = False
        timer.cancel()


def _emit(line):
    try:
        # an upstream error body can echo the profile key (_brief): never print or log it
        key = _SERVING and ((_c.provider_profile(_SERVING) or {}).get('api_key') or '')
    except Exception:
        key = ''
    if key:
        line = line.replace(key, '[redacted]')
    with _print_lock:
        try:
            print(line, flush=True)
        except Exception:
            pass
        try:
            p = log_path()
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if os.path.isfile(p) and os.path.getsize(p) > _LOG_MAX:
                # keep one generation: this log is the sole record of which model failed and why
                try:
                    os.replace(p, p + '.1')
                except OSError:
                    pass    # held open by another process: keep appending, retry on the next line
            with open(p, 'a', encoding='utf-8') as f:
                f.write(line + '\n')
        except Exception:
            pass


def candidates(primary, prof):
    """Ordered model ids to try: the requested one first, then this profile's
    fallbacks, deduped with order preserved. Strips because the settings file is
    hand-editable and a whitespace-only entry is truthy."""
    out, seen = [], set()
    for m in [primary] + _c.failover_models_of(prof):
        m = str(m or '').strip()
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


def enabled(prof):
    return bool(_c.failover_models_of(prof))


def port_of(prof):
    return _c._usable_port((prof or {}).get('port')) or _c.PROFILE_PORT_BASE


def base_url(prof):
    return 'http://127.0.0.1:%d' % port_of(prof)


# ── lifecycle ────────────────────────────────────────────────

def lock_path(prof):
    return _daemon(prof).lock_path()


def is_ready(prof, timeout=2):
    return _daemon(prof).is_ready(port_of(prof), timeout=timeout)


_pid_alive = _proxy.pid_alive


def ensure_running(prof):
    """(ok, base_url) or (False, message). Never raises. Reuses a live daemon;
    evicts a stale lock and respawns."""
    if not prof:
        return False, 'no provider profile'
    return _daemon(prof).ensure(port_of(prof),
                                quiet=bool(prof.get('failover_quiet')),
                                on_ready=lambda: base_url(prof),
                                extra_args=[prof['id']])


def stop_running(prof):
    """(ok, message). Terminates the daemon named in this profile's lock file."""
    return _daemon(prof).stop()


def serve_cli(port, pid=''):
    """The detached daemon's entry point. *pid* is the profile id it serves.

    A missing profile is a REFUSAL, never a fall back to the active one. This
    process is dispatched in main.run() BEFORE migrate_settings, so it can be
    looking at a settings file that predates the profile list entirely — and
    guessing there would route a session at an upstream nobody chose, which is
    the whole failure this daemon-per-profile design removes."""
    global _SERVING
    prof = _c.provider_profile(pid) if pid else _c.active_provider()
    if not prof:
        _emit('archeus failover: no such provider profile %r — refusing to start'
              % (pid or '(active)'))
        return 1
    _SERVING = prof['id']
    try:
        port = int(port or port_of(prof))
    except ValueError:
        _emit('archeus failover: port %r is not a number' % (port,))
        return 1
    try:
        srv = make_server(port)
    except Exception as e:
        _emit('archeus failover: cannot bind port %d: %s' % (port, e))
        return 1
    _daemon(prof).write_lock(port)
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(
            'archeus failover :%d  %s' % (port, prof.get('name') or ''))
    except Exception:
        pass
    cands = ', '.join(_c.failover_models_of(prof)) or '(none)'
    _emit('')
    _emit('archeus failover  :%d  %s -> %s'
          % (port, prof.get('name') or '?', _banner_url(_c.provider_upstream(prof))))
    _emit('candidates: %s' % cands)
    _emit('%-8s  %-28s %-22s %7s  %s' % ('time', 'request', 'model', 'took', 'result'))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _daemon(prof).clear_lock()
    return 0


# ── proxy ────────────────────────────────────────────────────

def make_server(port=0):
    """Bind 127.0.0.1:<port> (0 = ephemeral, used by tests)."""
    return _proxy.make_server(port, _Handler, 'failover')


class _Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 30            # a client that stalls mid-request must not hold its thread

    def log_message(self, *a):
        pass

    # ── plumbing ──

    def _guard(self):
        """See proxy_base.guard — same three checks, same reasons, shared with
        the gateway daemon so the two cannot drift apart on the one thing that
        keeps a web page out of the user's upstream quota."""
        return _proxy.guard(self, (self._profile() or {}).get('api_key'),
                            _marker_path(), 'failover')

    def _deny(self, why):
        return _proxy.deny(self, 'failover', why)

    def _profile(self):
        """THIS daemon's profile, re-read per request so an edit to its URL or
        candidates takes effect without a restart — but looked up by the id
        pinned at spawn, so it can never resolve to a different backend."""
        return _c.provider_profile(_SERVING)

    def _upstream(self, prof):
        return _c.provider_upstream(prof).rstrip('/')

    def _fwd_headers(self, length, prof):
        listed = {t.strip().lower() for v in self.headers.get_all('Connection') or []
                  for t in v.split(',')}
        h, names = {}, {}
        for k, v in self.headers.items():
            lk = k.lower()
            if lk in _HOP_BY_HOP or lk in listed:
                continue
            if lk not in names:
                names[lk] = k
                h[k] = v
            else:
                h[names[lk]] += ('; ' if lk == 'cookie' else ', ') + v
        h['Content-Length'] = str(length)
        key = (prof or {}).get('api_key') or ''
        if key:
            h['Authorization'] = 'Bearer ' + key
            h['x-api-key'] = key
        return h

    def _open(self, prof, body, timeout=_FIRST_BYTE_TIMEOUT):
        """Send upstream and read status+headers ONLY. The response body is left
        untouched — returning from here is the last point at which a retry is
        still possible."""
        u = urllib.parse.urlsplit(self._upstream(prof))
        if u.path.rstrip('/').endswith('/v1') and self.path.startswith('/v1/'):
            # a profile saved before the save-time refusal: never send /v1/v1/...
            raise OSError('provider base_url ends in /v1; save it as the host root')
        cls = (http.client.HTTPSConnection if u.scheme == 'https'
               else http.client.HTTPConnection)
        conn = cls(u.hostname, u.port, timeout=min(_CONNECT_TIMEOUT, timeout))
        try:
            conn.request(self.command, u.path.rstrip('/') + self.path, body=body,
                         headers=self._fwd_headers(len(body or b''), prof))
            sock = conn.sock
            if sock is not None:
                sock.settimeout(timeout)
            # a per-read timeout never fires on a slow drip of header lines: the deadline
            # cuts the socket when the time for this candidate runs out
            with _deadline(conn, timeout) as cut:
                try:
                    resp = conn.getresponse()
                except Exception:
                    if not cut['fired']:
                        raise
            if cut['fired']:    # on POSIX the cut reads as the end of the headers, not as an error
                raise TimeoutError('candidate deadline timed out')
            # getresponse() detaches the socket from a close-delimited (SSE) reply, and
            # _relay must still bound that socket after the commit point
            conn.sock = sock
            return conn, resp
        except BaseException:
            conn.close()
            raise

    def _json(self, code, payload):
        data = json.dumps(payload).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _relay(self, resp, conn, extra):
        """Stream the committed response through verbatim. The ONLY place that
        writes a proxied body — once here, no retry is possible."""
        try:
            self.send_response(resp.status)
            streaming = resp.getheader('Content-Length') is None
            key = (_c.provider_profile(_SERVING) or {}).get('api_key') or ''
            for k, v in resp.getheaders():
                if k.lower() in ('transfer-encoding', 'connection'):
                    continue
                if resp.status == 204 and k.lower() == 'content-length':
                    continue        # RFC 9110: a 204 has no body, so it must not declare one
                # an upstream that echoes the profile key must not hand it back in a header
                self.send_header(k, v.replace(key, '[redacted]') if key else v)
            for k, v in extra.items():
                self.send_header(k, v)
            if streaming:
                # ponytail: close-delimited SSE relay rather than re-emitting chunked
                # framing. Costs one handshake per turn, and Claude Code already opens
                # a fresh request per turn. Upgrade path: emit real chunked framing.
                self.close_connection = True
            self.end_headers()
            if conn.sock is not None:
                conn.sock.settimeout(_IDLE_TIMEOUT)     # long turns stay open; a dead stream does not
        except Exception:
            conn.close()
            raise
        try:
            while True:
                chunk = resp.read1(_CHUNK)      # read(n) would hold a streamed reply until n bytes or EOF
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass                            # client left; long past the commit point
        except TimeoutError:
            self.close_connection = True    # upstream idle past _IDLE_TIMEOUT: close the client too
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _passthrough(self, body):
        prof = self._profile()
        t0 = time.monotonic()
        try:
            conn, resp = self._open(prof, body)
        except Exception as e:
            self._note('-', time.monotonic() - t0, 'UNREACHABLE %s' % redact(str(e)))
            self._json(502, {'type': 'error', 'error': {
                'type': 'api_error',
                'message': 'archeus failover: upstream unreachable: %s' % redact(str(e))}})
            return
        if resp.status in _NOT_A_MODEL_VERDICT:
            _cooling[_SERVING] = time.monotonic() + _cooldown(resp.status, resp.getheader('Retry-After'))
        self._relay(resp, conn, {})

    def _learn(self, model, ok, detail):
        """Feed real outcomes back into the shared model cache — free, whereas
        probing for the same knowledge spends free-tier quota."""
        try:
            from . import omniroute
            omniroute.record_result(model, ok, detail)
        except Exception:
            pass                    # never let bookkeeping break a live turn

    def _note(self, model, secs, result):
        _emit('%-8s  %-28s %-22s %6.1fs  %s' % (
            time.strftime('%H:%M:%S'),
            clean('%s %s' % (self.command, self.path[:22])),
            clean(model)[:22], secs, clean(result)))

    # ── verbs ──

    def do_GET(self):
        if not self._guard():
            return
        marker = _marker()
        if self.path == _marker_path():
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.send_header('Content-Length', str(len(marker)))
            self.end_headers()
            self.wfile.write(marker)
            return
        self._passthrough(None)

    def do_POST(self):
        if not self._guard():
            return
        body = _proxy.read_body(self, 'failover')
        if body is None:
            return
        if self.path.split('?')[0] in ('/v1/messages', '/v1/messages/count_tokens'):
            self._failover(body)
        else:
            self._passthrough(body)

    # ── the point of the whole module ──

    def _failover(self, body):
        prof = self._profile()
        try:
            parsed = json.loads(body)
        except Exception:
            self._passthrough(body)
            return
        if not isinstance(parsed, dict) or 'model' not in parsed:
            self._passthrough(body)
            return

        cands = candidates(parsed['model'], prof)
        if _cooling.get(_SERVING, 0) > time.monotonic():
            self._note('-', 0, 'ACCOUNT COOLING DOWN after a refusal')
            self._json(502, {'type': 'error', 'error': {
                'type': 'failover_exhausted',
                'message': 'archeus failover: the account is cooling down after a refusal',
                'attempts': [{'model': m, 'error': 'skipped: account cooling down'} for m in cands]}})
            return
        if len(cands) <= 1:
            self._passthrough(body)
            return

        t0 = time.monotonic()
        tried = []
        for i, model in enumerate(cands):
            if i and time.monotonic() - t0 > _TOTAL_BUDGET:
                tried.append({'model': model, 'error': 'skipped: budget exhausted'})
                break
            parsed['model'] = model
            out = json.dumps(parsed).encode('utf-8')
            a0 = time.monotonic()
            last = (i == len(cands) - 1)
            budget = min(_FIRST_BYTE_TIMEOUT, _TOTAL_BUDGET - (time.monotonic() - t0))
            try:
                conn, resp = self._open(prof, out, timeout=budget)
            except Exception as e:
                took = time.monotonic() - a0
                why = 'TIMEOUT' if isinstance(e, (TimeoutError, OSError)) and 'timed out' in str(e).lower() else redact(str(e))[:60]
                self._note(model, took, '%s -> next' % (why or 'ERROR'))
                tried.append({'model': model, 'error': why})
                continue
            if resp.status in _NOT_A_MODEL_VERDICT:
                _cooling[_SERVING] = time.monotonic() + _cooldown(resp.status, resp.getheader('Retry-After'))
            if resp.status >= 400 and not last and resp.status not in _ACCOUNT_REFUSED:
                detail = b''
                try:
                    # error bodies are small JSON, never SSE; bounded by the same candidate deadline
                    with _deadline(conn, budget - (time.monotonic() - a0)):
                        detail = resp.read(4096)
                except Exception:
                    pass
                try:
                    conn.close()
                except Exception:
                    pass
                took = time.monotonic() - a0
                msg = _brief(detail, (prof or {}).get('api_key') or '')
                self._note(model, took, 'HTTP %s %s -> next' % (resp.status, msg))
                tried.append({'model': model, 'status': resp.status, 'error': msg})
                _c.log.warning('failover: %s -> HTTP %s (%s), next candidate',
                               model, resp.status, msg)
                if resp.status not in _NOT_A_MODEL_VERDICT:
                    self._learn(model, False, 'HTTP %s: %s' % (resp.status, msg))
                continue
            self._note(model, time.monotonic() - a0,
                       '%s  served' % resp.status if resp.status < 400
                       else 'HTTP %s (last candidate)' % resp.status)
            if resp.status not in _NOT_A_MODEL_VERDICT:
                self._learn(model, resp.status < 400, 'HTTP %s' % resp.status)
            extra = {'X-Archeus-Attempts': str(i + 1)}
            if model.isascii() and model.isprintable():
                extra['X-Archeus-Model'] = model
            self._relay(resp, conn, extra)
            return

        self._note('-', time.monotonic() - t0, 'ALL %d CANDIDATES FAILED' % len(tried))
        # 502 + a distinguishable error type so callers can tell "proxy gave up"
        # apart from a per-model upstream error, and so the client always
        # receives a response on exhaustion — a silent close is how the `claude`
        # CLI ends up hanging forever.
        self._json(502, {'type': 'error', 'error': {
            'type': 'failover_exhausted',
            'message': 'archeus failover: every candidate model failed',
            'attempts': tried}})


def _brief(raw, key=''):
    # one line, and the profile key masked before the cut so no fragment of it survives
    def short(text):
        text = redact(text)
        if key:
            text = text.replace(key, '[redacted]')
        return ' '.join(text.splitlines())[:70]
    try:
        d = json.loads(raw)
        m = (d.get('error') or {}).get('message') or d.get('message') or ''
        if m:
            return short(str(m))
    except Exception:
        pass
    return short(raw.decode('utf-8', 'replace').strip())
