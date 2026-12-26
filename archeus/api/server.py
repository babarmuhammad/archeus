"""The HTTP transport (p3.5b design gate §4, §5).

`ThreadingHTTPServer` on 127.0.0.1 only. Every request runs the §4 pipeline,
in this order, each step failing closed:

    1 Host is exactly 127.0.0.1:<port>             403 host_not_allowed
    2 fetch metadata / Origin are same-origin      403 cross_site
    3 no token or access_token in the query        401 token_in_url
    4 body at most 1 MiB                           413 payload_too_large
    5 a known route, with its method               404 / 405
      the peer's origin is the user (any route but the public page)   403 origin_refused
    6 a live device credential (if the route has a scope)   401 unauthenticated
    7 the credential carries the route's scope     403 scope_required
      a local credential names the loopback Host    403 host_not_allowed
      a paired one names its remote host on a privileged route
                                                    403 remote_host_required
    8 a JSON object body; an idempotency_key on a keyed command   400
    9 the handler: ONE command through the writer, or ONE read query

so a refused request writes nothing. Requests and streams draw on separate
bounded pools (32 and 8), acquired without blocking. Every response — JSON,
static, the "SPA not built" page, an error, a stream — carries the security
headers. The request log records method, route template, status, duration and
device: never a header, a query string or a body.
"""

import concurrent.futures
import io
import itertools
import json
import logging
import os
import re
import secrets
import socket
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from ..core.application import errors, queries
from ..core.domain.values import Ref
from ..core.homes import scrub_shape
from ..core.redact import redact_json
from ..infra.eventlog import outbox
from . import auth, origin, presence, routes, sse
from .routes import Refused
from .schemas import Invalid, validate

MAX_BODY = 1 << 20
#: After refusing a body it will not read, the server keeps reading (and
#: discarding) this long and this much before it closes, so the refusal is
#: received instead of a reset (a socket closed with unread data sends RST).
LINGER_S = 2.0
LINGER_BYTES = 16 << 20
REQUEST_SLOTS = 32
#: connections, not requests: a body is read before a request slot is taken, so
#: each open connection holds a thread until its body arrives or it times out
MAX_CONNECTIONS = 64
#: how long a connection past the ceiling waits for a place: an answered request holds its
#: own until its thread has ended, which a busy machine delays
ACCEPT_WAIT_S = 1.0
#: the one authority route a tunnel reaches without a credential: the phone
#: pairs itself before it has one (the code is the credential)
TUNNEL_BOOTSTRAP = ('POST', '/v1/devices/pair/redeem')
COMMAND_TIMEOUT_S = 30.0
#: How long a client has, in all, to send its request line, headers and body before it
#: is dropped. A per-read timeout would let one byte at a time hold a connection for ever.
REQUEST_TIMEOUT_S = 30.0
#: a stream write that stalls this long (a reader that stopped reading) raises, and the
#: stream closes; the client reconnects, so a stalled one holds no thread for ever
STREAM_WRITE_TIMEOUT_S = 30.0
#: past this many clients, `saw` forgets the longest unseen (never a `recent` one)
SEEN_MAX = 1024
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static')

log = logging.getLogger('archeus.core')
_seen_lock = threading.Lock()

NOT_BUILT = b"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Archeus</title></head>
<body><h1>The Archeus app is not built</h1>
<p>Core is running. Build the app once with <code>npm ci &amp;&amp; npm run build</code> in
<code>clients/app/</code>, then reload this page.</p></body></html>
"""


#: A fixed table, not `mimetypes`: on Windows that reads the registry, which can
#: map `.js` to `text/plain` — and with `nosniff` a browser then refuses to run
#: the SPA's module script at all.
TYPES = {'.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
         '.svg': 'image/svg+xml', '.png': 'image/png', '.ico': 'image/x-icon',
         '.woff2': 'font/woff2', '.json': 'application/json'}


class Raw:
    """A non-JSON response body."""

    def __init__(self, body, content_type, cache='no-store'):
        self.body, self.content_type, self.cache = body, content_type, cache


class Static:
    def __init__(self, directory=STATIC_DIR):
        self.dir = directory

    def index(self):
        try:
            with open(os.path.join(self.dir, 'index.html'), 'rb') as f:
                return 200, Raw(f.read(), 'text/html; charset=utf-8')
        except FileNotFoundError:
            return 200, Raw(NOT_BUILT, 'text/html; charset=utf-8')
        except OSError:
            raise Refused(404, 'not_found') from None

    #: The PWA files served at the root (p16-design-gate D6), by name only.
    ROOT = {'sw.js': 'text/javascript; charset=utf-8',
            'manifest.webmanifest': 'application/manifest+json'}

    def root_file(self, name):
        try:
            with open(os.path.join(self.dir, name), 'rb') as f:
                return 200, Raw(f.read(), self.ROOT[name])
        except OSError:
            raise Refused(404, 'not_found') from None

    def asset(self, name):
        assets = os.path.join(self.dir, 'assets')
        # membership in the directory listing, not path arithmetic: a name with
        # a separator or `..` is simply not in it. Matched by normcase, because NTFS
        # is case-insensitive, and the stored spelling is the one opened.
        try:
            listed = {os.path.normcase(n): n for n in os.listdir(assets)}
        except OSError:
            listed = {}
        stored = listed.get(os.path.normcase(name))
        path = os.path.join(assets, stored or name)
        if stored is None or not os.path.isfile(path):
            raise Refused(404, 'not_found')
        kind = TYPES.get(os.path.splitext(stored)[1].lower(), 'application/octet-stream')
        with open(path, 'rb') as f:
            return 200, Raw(f.read(), kind, cache='public, max-age=31536000, immutable')


def translate(e):
    """(status, code, detail, headers) for any exception a request can raise.
    Every string of the body is free text an application may build from a caller's
    value (a `%r` of a key or a path, a task label inside a guard reason), so secrets
    are redacted from the whole body first, then home paths are scrubbed: the one place
    they leave."""
    status, code, detail, headers = _translate(e)
    return status, code, _home_leaves(redact_json(detail)), headers


#: most characters of one string an error answer carries: room for every message Core
#: writes, not for a 900 000-character key or id sent back whole
ECHO_CAP = 300


def _home_leaves(v):
    """scrub_shape on every string leaf: a reason the application builds from a path
    sits under a key this module does not name, so the key is not the test. Then cut
    to ECHO_CAP, so a 900 000-character key or id is not sent back whole."""
    if isinstance(v, dict):
        return {k: _home_leaves(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_home_leaves(x) for x in v]
    s = scrub_shape(v)
    if isinstance(s, str) and len(s) > ECHO_CAP:
        return s[:ECHO_CAP] + '...(%d characters)' % len(s)
    return s


def _translate(e):
    """The §5.5 table. `GuardFailed`/`InvalidTransition` come before `ValueError`,
    which they (or their bases) are."""
    if isinstance(e, Refused):
        return e.status, e.code, e.detail, e.headers
    if isinstance(e, Invalid):
        return 400, 'invalid_request', ({'why': e.why} if e.field is None
                                        else {'field': e.field, 'why': e.why}), {}
    if isinstance(e, errors.GuardFailed):
        return 422, 'guard_failed', {'machine': e.machine, 'from': e.frm, 'to': e.to,
                                     'trigger': e.trigger, 'guard': e.result.guard,
                                     'reason': e.result.reason}, {}
    if isinstance(e, errors.InvalidTransition):
        detail = {'machine': e.machine, 'from': e.frm, 'to': e.to}
        if isinstance(e, errors.IllegalTrigger):
            detail['trigger'] = e.trigger
        return 422, 'invalid_transition', detail, {}
    if isinstance(e, errors.NotPermitted):
        pick = getattr(e, 'pick', None)
        return 403, 'not_permitted', dict({'why': str(e)}, **({'pick': pick} if pick else {})), {}
    if isinstance(e, errors.NotEligible):
        return 409, 'approval_not_eligible', {'approval_id': e.approval_id, 'why': e.why,
                                              'detail': e.detail}, {}
    if isinstance(e, errors.LineageRefused):
        # P13: a verification, merge or review whose lineage is not the one
        # durable state holds (p13-design-gate §20)
        return 422, 'refused', {'why': str(e)}, {}
    if isinstance(e, errors.PolicyDenied):
        # refused before anything was written: the decision that answers it
        # (a plan's denial, a dispatch's `unrecoverable`) is recorded by P9
        d = e.decision
        return 423, 'policy_denied', {'task': e.task_key, 'action_class': d.action.action_class,
                                      'decision': d.decision, 'reason': d.reason}, {}
    if isinstance(e, errors.VersionConflict):
        return 409, 'version_conflict', {'current': e.current}, {}
    if isinstance(e, errors.NotFound):
        return 404, 'not_found', {'id': str(e.args[0]) if e.args else None}, {}
    if isinstance(e, errors.CursorExpired):
        return 410, 'cursor_expired', {'reason': e.reason, 'floor': e.floor, 'head': e.head}, {}
    if isinstance(e, errors.Conflict):
        return 409, 'conflict', dict(e.detail, why=str(e)), {}
    if isinstance(e, errors.IdempotencyConflict):
        return 400, 'invalid_request', {'field': 'idempotency_key', 'why': str(e)}, {}
    if isinstance(e, (errors.WriterBusy, concurrent.futures.TimeoutError)):
        return 503, 'busy', {}, {'Retry-After': '1'}
    if isinstance(e, errors.WriterClosed):
        return 503, 'core_stopping', {}, {}
    if isinstance(e, ValueError):
        return 400, 'invalid_request', {'why': str(e)}, {}
    ref = secrets.token_hex(6)
    log.error('internal error %s', ref, exc_info=e)
    return 500, 'internal', {'ref': ref}, {}


def saw(seen, device_id):
    """Note in `Api.seen` that *device_id* just asked, keeping the dict near SEEN_MAX."""
    with _seen_lock:
        now = time.monotonic()
        seen[device_id] = (now, auth.now_iso())
        over = len(seen) - SEEN_MAX
        if over > 0:
            for d, (at, _) in sorted(seen.items(), key=lambda kv: kv[1])[:over]:
                if now - at >= presence.RECENT_S:
                    del seen[d]


class Api:
    """What the handlers reach: the database, the Missions actions (which carry
    the Policy port), the launch codes, the streams and Core's health."""

    def __init__(self, *, db, missions, port, health, version, conversations=None,
                 authorization=None, resources=None, executions=None, sessions=None,
                 heartbeat_s=15.0, launch_clock=time.monotonic, static_dir=STATIC_DIR,
                 command_timeout=COMMAND_TIMEOUT_S, remote_hosts=(),
                 attestor=auth.attest_user, schedule_faults=dict,
                 origin_backend=None, origin_registry=None,
                 origin_enforcement_enabled=origin.ORIGIN_ENFORCEMENT_ENABLED):
        if not isinstance(origin_enforcement_enabled, bool):
            raise TypeError('origin_enforcement_enabled is a bool, not %s'
                            % type(origin_enforcement_enabled).__name__)
        self.db, self.missions, self.health, self.version = db, missions, health, version
        #: () -> {automation id: why its schedule is quarantined} (the worker's, P21 D9)
        self.schedule_faults = schedule_faults
        self.conversations = conversations
        self.authorization = authorization
        self.resources = resources
        if executions is None:
            from ..core.application.executions import Executions
            executions = Executions(missions=missions)
        self.executions = executions
        # P12: the session service (the launcher and the adapters around each command)
        self.sessions = sessions
        from ..core.application.cleanup import Cleaner       # P22-43
        self.cleanup = Cleaner(db)
        # P13: the user's decisions on verifications and reviews
        from ..core.application.verification import Decisions
        self.decisions = Decisions(missions)
        # P19 S2: a person's plan edit, which routes nothing
        from ..core.application.work import Work
        self.work = Work(missions=missions, router=None)
        self.origin = auth.Origin(port, remote_hosts)
        self.launch = auth.LaunchCodes(clock=launch_clock)
        # P15 (p15-design-gate §5, §6, §13): pairing codes, step-up lockout, and
        # what this process has seen of each client — presence is transport
        # observation, per Core process, and nothing in core reads it
        self.pairing = auth.PairingCodes(clock=launch_clock)
        self.step_up = auth.StepUpFailures(clock=launch_clock)
        self.instance = secrets.token_hex(8)
        self.started_at = auth.now_iso()
        self.seen = {}                  # device id -> (monotonic, iso) of its last request
        self.static = Static(static_dir)
        self.stopping = False
        self.sse = sse.Streams(db, heartbeat_s=heartbeat_s, stopping=lambda: self.stopping)
        self.requests = threading.BoundedSemaphore(REQUEST_SLOTS)
        self.command_timeout = command_timeout
        self.attestor = attestor
        self.origin_enforcement_enabled = origin_enforcement_enabled
        if origin_backend is None:
            from ..node.origin_windows import WindowsOriginBackend
            origin_backend = WindowsOriginBackend()
        self.origin_backend = origin_backend
        self.origin_registry = (origin_registry if origin_registry is not None
                                else origin.UnapprovedRegistry())

    @property
    def isolated_dispatch_qualified(self):
        # Neither a switch nor synthetic evidence qualifies native confinement.
        return False

    def attest(self, peer):
        """The origin of *peer* (R1-A); an attestor that fails, or answers
        anything but a known origin, makes it undetermined: fail closed."""
        try:
            origin = self.attestor(peer)
        except Exception as e:
            log.warning('origin attestation failed: %s', type(e).__name__)
            return auth.UNDETERMINED
        return origin if origin in auth.ORIGINS else auth.UNDETERMINED

    def authenticate(self, header):
        token = auth.bearer(header)
        if token is None:
            return None, None
        h = auth.token_hash(token)
        with self.db.read() as conn:
            cred = queries.credential(conn, h)
        if not auth.live(cred, h):
            return None, None
        return {'principal_id': cred['principal_id'], 'device_id': cred['device_id'],
                'scopes': cred['scopes'], 'origin': cred['device_origin'],
                'paired': cred['device_paired']}, h


def _no_dupes(pairs):
    if len({k for k, _ in pairs}) != len(pairs):
        raise ValueError('a duplicate JSON key')
    return dict(pairs)


class _Reader(socket.SocketIO):
    """The request socket, with one deadline over all its reads while armed."""
    deadline = None

    def __init__(self, sock):
        super().__init__(sock, 'r')
        self.sock = sock

    def readinto(self, buffer):
        if self.deadline is not None:
            left = self.deadline - time.monotonic()
            if left <= 0:
                raise socket.timeout('the request took too long')
            self.sock.settimeout(left)
        return super().readinto(buffer)


class Handler(BaseHTTPRequestHandler):
    timeout = REQUEST_TIMEOUT_S
    reader = None                   # armed per request once `handle` has a socket

    def setup(self):
        self.context = origin.ConnectionContext(
            self.request, self.request.getsockname(), self.client_address,
            '%s:%d' % (self.server.api.instance, next(self.server.accept_generations)))
        self.evidence = None
        self.evidence_acquired = False
        self.origin_backend = self.server.api.origin_backend
        self.origin_registry = self.server.api.origin_registry
        if self.server.api.origin_enforcement_enabled:
            self.transport_evidence()          # bound at accept, before the peer sends a byte
        super().setup()

    def handle(self):
        self.rfile.close()          # reads go through `_Reader` instead
        self.reader = _Reader(self.connection)
        self.rfile = io.BufferedReader(self.reader)
        super().handle()

    def handle_one_request(self):
        self.reader.deadline = time.monotonic() + self.timeout
        super().handle_one_request()

    def _read_done(self):
        """The request is in: what follows (the answer, a stream) is not under its deadline."""
        if self.reader is not None:
            self.reader.deadline = None
            self.connection.settimeout(self.timeout)

    def finish(self):
        try:
            super().finish()
        finally:
            if self.evidence_acquired:
                try:
                    origin.bounded(self.origin_backend.release, self.context, self.evidence)
                except Exception:
                    log.warning('origin release failed')

    def transport_evidence(self):
        backend = self.origin_backend
        try:
            if not self.evidence_acquired:
                self.evidence_acquired = True
                self.evidence = origin.bounded(backend.attest, self.context)
            if (origin.validate_evidence(self.context, self.evidence)
                    and origin.bounded(backend.valid, self.context, self.evidence) is True
                    and self.origin_registry.approved(self.context, self.evidence) is True):
                return self.evidence
        except Exception:
            log.warning('origin observation failed')
        return origin.OriginEvidence()

    def origin_allows(self, credential_origin=None, tunnel_route=True):
        host = self.headers.get('Host')
        return origin.authorize_transport(
            self.attested, local_host=self.api.origin.local_host(host),
            remote_host=host in self.api.origin.remote,
            credential_origin=credential_origin, tunnel_route=tunnel_route)

    def _own_revoke(self, route):
        """A device may revoke itself with its own token whatever its scopes:
        giving up its own access cannot raise anyone's privilege (owner decision
        14 Nov 2026). Revoking any other device still needs `admin`."""
        return ((route.method, route.path) == ('POST', '/v1/devices/{id}/revoke')
                and self.params.get('id') == self.principal['device_id'])

    def origin_holds(self):
        """A stream's re-check (S2): the connection's evidence is still valid and
        approved, and still passes the policy for this request's credential."""
        if not self.api.origin_enforcement_enabled:
            return True
        self.attested = self.transport_evidence()
        return self.origin_allows(self.principal['origin'])

    server_version = 'archeus'
    sys_version = ''

    # ── the request object handlers see ──

    def answered(self):
        """Whether `run` would answer this request's key from its stored row."""
        key = '%s:%s' % (self.principal['principal_id'], self.body['idempotency_key'])
        with self.api.db.read() as conn:
            return queries.answered(conn, key)

    def run(self, fn, kwargs, *, actor_id=None, keyed=True):
        actor = Ref('user_device', actor_id or self.principal['principal_id'])
        key = self.body.get('idempotency_key') if keyed else None
        if key is not None:
            key = '%s:%s' % (actor.id, key)     # the writer's key table is global
        fut = self.api.db.writer.submit(fn, dict(kwargs, actor=actor), idempotency_key=key)
        out = fut.result(self.api.command_timeout)
        self.replayed, self.proven = fut.replayed, fut.proven
        return out

    def start_stream(self):
        self.connection.settimeout(STREAM_WRITE_TIMEOUT_S)
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        for k, v in auth.security_headers().items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.flush()
        self._status = 200

    def write(self, data):
        try:
            self.wfile.write(data)
            self.wfile.flush()
        except socket.timeout as e:
            # a stalled client, the same as one that went away; not a command timeout
            raise ConnectionError('stream write stalled') from e

    # ── plumbing ──

    def log_message(self, *args):
        pass                                    # our own line, in _serve

    def send_error(self, code, message=None, explain=None):
        """The stdlib's own refusals (a malformed request line, a URI too long)
        carry our headers and shape too."""
        self._read_done()
        self._respond(code, {'error': 'invalid_request' if code == 400 else 'http_%d' % code,
                             'detail': {}})

    def _respond(self, status, obj, headers=None):
        if isinstance(obj, Raw):
            body, ctype, cache = obj.body, obj.content_type, obj.cache
        else:
            try:
                body = json.dumps(obj, separators=(',', ':'), allow_nan=False).encode('utf-8')
            except ValueError:          # a NaN or Infinity is not JSON: refuse, never write it
                status, body = 500, b'{"error":"the reply held a non-finite number"}'
            ctype, cache = 'application/json', 'no-store'
        try:
            self.send_response(status)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            for k, v in dict(auth.security_headers(cache), **(headers or {})).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)
        except OSError:
            pass                                # the client went away
        self._status = status

    def _length(self):
        """The body length, or None when the framing is not one the server reads: a
        Content-Length that is not a run of ASCII digits (a negative one included: a
        body it cannot frame would desync keep-alive), repeated, or beside a
        Transfer-Encoding (never decoded here)."""
        values = self.headers.get_all('Content-Length') or ['0']
        text = values[0].strip() or '0'
        if (len(values) > 1 or self.headers.get('Transfer-Encoding') is not None
                or not re.fullmatch(r'[0-9]+', text)):
            return None
        # int() raises past CPython's digit limit; no real length has 19 digits
        digits = text.lstrip('0')
        if len(digits) > 18:
            return MAX_BODY + 1
        return int(digits or '0')

    def _refuse(self, status, code, detail=None, headers=None):
        self._respond(status, {'error': code, 'detail': detail or {}}, headers)

    def _body(self, route, raw):
        if route.request_schema is None:
            return {}
        try:
            body = json.loads(raw.decode('utf-8'), object_pairs_hook=_no_dupes) if raw else {}
        except (UnicodeDecodeError, ValueError, RecursionError):
            raise Invalid(None, 'the body is not JSON') from None
        if not isinstance(body, dict):
            raise Invalid(None, 'the body is a JSON object')
        if route.idempotent == 'required':
            key = body.get('idempotency_key')
            if not (isinstance(key, str) and key.strip()):
                raise Invalid('idempotency_key', 'is required on every command')
        validate(body, route.request_schema)
        return body

    def _serve(self):
        started = time.monotonic()
        self._status, self.principal, self.body, self.token_hash = None, None, {}, None
        self.attested = None
        self._unread = False
        self.api = self.server.api
        self.peer = self.client_address
        template, slot = '-', None
        try:
            length = self._length()
            # read first, bounded, so every refusal (the Host check included)
            # reaches a client that is still sending: answering with the body
            # unread resets the socket. The refusals keep §4's order below.
            try:
                raw = (self.rfile.read(length)
                       if length is not None and 0 < length <= MAX_BODY else b'')
            except socket.timeout:
                self.close_connection = True
                return                          # a stalled client is dropped, not answered
            self._read_done()
            if length is None or length > MAX_BODY:
                self.close_connection = self._unread = True
            hosts = self.headers.get_all('Host') or [None]
            if len(hosts) > 1 or not self.api.origin.host_ok(hosts[0]):
                raise Refused(403, 'host_not_allowed',
                              {'why': 'open Archeus at %s' % self.api.origin.origin})
            if not self.api.origin.fetch_ok(self.headers):
                raise Refused(403, 'cross_site')
            url = urlsplit(self.path)
            self.query = parse_qs(url.query, keep_blank_values=True)
            if {'token', 'access_token'} & {k.casefold() for k in self.query}:
                raise Refused(401, 'token_in_url')
            if length is None:
                raise Invalid('Content-Length', 'is not a number')
            if length > MAX_BODY:
                raise Refused(413, 'payload_too_large')
            route, self.params = routes.match(self.command, url.path)
            template = route.path
            if self.api.stopping:
                raise Refused(503, 'core_stopping')
            if route.path != routes.STREAM:
                if not self.api.requests.acquire(blocking=False):
                    raise Refused(503, 'busy', headers={'Retry-After': '1'})
                slot = self.api.requests
            tunnel_route = (routes.CLASS.get((route.method, route.path)) != 'authority'
                            or (route.method, route.path) == TUNNEL_BOOTSTRAP)
            if routes.CLASS.get((route.method, route.path), 'privileged') != 'public':
                # R1-A (T-053 P1, P7): decided before any credential or code is
                # read, so a refusal spends no code and writes nothing
                if self.api.origin_enforcement_enabled:
                    self.attested = self.transport_evidence()
                    if not self.origin_allows(tunnel_route=tunnel_route):
                        raise Refused(403, 'origin_refused', {'origin': self.attested.origin})
                else:
                    self.attested = self.api.attest(self.peer)
                    if self.attested != auth.USER:
                        raise Refused(403, 'origin_refused', {'origin': self.attested})
            extra = {}
            if route.scope is not None:
                credentials = self.headers.get_all('Authorization') or []
                self.principal, self.token_hash = self.api.authenticate(
                    credentials[0] if len(credentials) == 1 else None)
                if self.principal is None:
                    raise Refused(401, 'unauthenticated')
                if route.scope not in self.principal['scopes'] and not self._own_revoke(route):
                    raise Refused(403, 'scope_required', {'scope': route.scope})
                host = self.headers.get('Host')
                if self.principal['origin'] != 'paired':
                    if not self.api.origin.local_host(host):
                        # a local credential (the CLI's, a launch-code browser) is
                        # honoured on this machine only; through a tunnel a client
                        # is a paired one (p15-design-gate §8.4, D21)
                        raise Refused(403, 'host_not_allowed',
                                      {'why': 'pair this client to use Archeus remotely'})
                elif ((route.method, route.path) in routes.PRIVILEGED
                        and host not in self.api.origin.remote):
                    # a paired credential's privileged effects come only through
                    # a configured remote host (branch P); on the loopback Host
                    # it keeps observe and ordinary routes (T-053 Q4-A)
                    raise Refused(403, 'remote_host_required',
                                  {'why': 'a paired client does this through its remote host'})
                if (self.principal.get('paired', True)
                        and (route.method, route.path) not in routes.PAIRED_ADMIN):
                    # fyq1815: no `admin` here, neither for the route nor for a check inside it
                    self.principal['scopes'] = tuple(
                        s for s in self.principal['scopes'] if s != 'admin')
                    if route.scope == 'admin':
                        raise Refused(403, 'host_not_allowed', {'why': 'only from this machine'})
                if (self.api.origin_enforcement_enabled
                        and not self.origin_allows(self.principal['origin'], tunnel_route)):
                    raise Refused(403, 'origin_refused')
                saw(self.api.seen, self.principal['device_id'])
                if route.method == 'GET' and route.path != routes.STREAM:
                    # read BEFORE the handler's own read: the body reflects at
                    # least this seq (p15-design-gate §13, P25)
                    with self.api.db.read() as conn:
                        extra['X-Archeus-Seq'] = str(outbox.head(conn))
            if (self.headers.get('X-Archeus-Queued') is not None
                    and (route.method, route.path) not in routes.REPLAYABLE):
                # a command replayed from an offline queue is refused unless
                # the server declared it replayable (p15-design-gate §12, D18)
                raise Refused(409, 'queued_intent_refused',
                              {'why': 'send it again only once your user has seen the '
                                      'current state and asked for it'})
            self.body = self._body(route, raw)
            out = route.handler(self)
            if out is not None:
                self._respond(out[0], out[1], extra)
        except concurrent.futures.TimeoutError as e:
            # a command timing out, not the client: an OSError since 3.11
            if self._status is None:
                self._refuse(*translate(e))
        except ConnectionError:
            pass                                # a stream's client went away
        except Exception as e:
            if self._status is None:
                status, code, detail, headers = translate(e)
                self._refuse(status, code, detail, headers)
        finally:
            if slot is not None:
                slot.release()
            log.info('%s %s %s %.0fms %s', self.command, template, self._status,
                     (time.monotonic() - started) * 1000,
                     (self.principal or {}).get('device_id') or '-')
            if self._unread:
                self._linger()

    def _linger(self):
        """A lingering close: the answer is sent, so stop writing and read
        what the client is still sending until it stops, LINGER_S passes or
        LINGER_BYTES have gone by. Bounded both ways, so a client that sends
        forever costs at most that."""
        deadline, left = time.monotonic() + LINGER_S, LINGER_BYTES
        try:
            self.connection.shutdown(socket.SHUT_WR)
            while left > 0 and time.monotonic() < deadline:
                self.connection.settimeout(max(0.01, deadline - time.monotonic()))
                chunk = self.rfile.read1(65536)
                if not chunk:
                    return
                left -= len(chunk)
        except OSError:
            pass

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _serve


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # SO_REUSEADDR on Windows lets a second socket bind a port already in use,
    # which would hide a collision and invite a squatter: exclusive instead.
    # On POSIX it only lets a restart bind past the last run's TIME_WAIT
    # connections; a live listener still refuses it.
    allow_reuse_address = not sys.platform.startswith('win')

    def __init__(self, api, port):
        self.api = api
        self.accept_generations = itertools.count()
        self._connections = threading.BoundedSemaphore(MAX_CONNECTIONS)
        super().__init__(('127.0.0.1', port), Handler)

    def process_request(self, request, client_address):
        if not self._connections.acquire(timeout=ACCEPT_WAIT_S):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._connections.release()     # no thread started, so its finally never releases
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._connections.release()

    def server_bind(self):
        if sys.platform.startswith('win'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # TCPServer's bind, not HTTPServer's: that one then resolves
        # getfqdn('127.0.0.1') for a CGI-only server_name, a reverse DNS
        # lookup that stalled Core startup on macOS for over 30 s
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = '127.0.0.1', self.server_address[1]
