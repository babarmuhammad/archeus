"""PV-20 provider broker, Core side (PV20-08 §1; T-050): how an isolated execution reaches
its model without ever holding a provider credential.

    CLI -> execution-local HTTP bridge -> named pipe -> this broker -> the pinned provider

Core owns the upstream credential, the policy and the pipe. Each process generation gets
one grant, bound to (core instance, execution, process, isolated principal, route decision,
account, model) and named by a fresh `brk_` token whose sha256 alone is recorded. Every
request is checked again here: the token, the principal the pipe observed, that the
generation is still the live one (`live`, Core's database answer), the endpoint, the model,
the limits. The bridge is untrusted transport; nothing it says is believed.

Native operations - creating the pipe with its descriptor, launching the bridge inside the
execution's Job, observing a pipe client's principal - are the injected `transport`'s. The
shipped `NativeTransport` refuses all of them, and there is no TCP fallback: until the
native backend exists and N3 proves it, no grant can be issued (fail closed).

The MXC transport (PV-20 B10, `broker_listener`) is the one deliberate loopback listener: the
execution's MXC policy names it as its network proxy (the only reach N3 evidenced), one
listener per grant, each connection attested at accept. It is a transport a composition root
passes in, never a default, and nothing here switches it on.

Off unless `BROKER_DISPATCH_ENABLED`, which only the composition root sets (PV20-17
activates complete admission at once, never the broker alone).

Known limits, recorded (PV20-09 review round 4):
- S5 (PV20-09 review): the terms and the account's health are rechecked in the manager's
  `broker_live`, on every request.
- Owner decision (PV20-09 round 5): the per-token concurrency share is a cap, not a
  reservation. While other grants hold the pool, a grant gets 503.
- The upstream credential is an allow-list: only an `sk-ant-api` key is sent, matched
  case-insensitively. Subscription login tokens (sk-ant-oat, sk-ant-ort) and every other
  shape are refused before any request leaves.
- Same-host clients can hold the bridge's connection slots. That is a denial of service to
  the execution's own CLI only, not a leak.
- Forwarded headers: only the named FORWARD set goes upstream, and every occurrence of
  every forwarded value must be free of an `sk-ant-` token that is not an API key, or the
  request is refused (PV20-09 round 6).
- The key scrub (round 6) covers the key in four forms: as itself, case-folded, in base64,
  and as JSON \\u escapes. It applies to error bodies, the response headers and the reason
  phrase, and to the 200 stream through a sliding window. Limit, owner decision: a partial
  key, or the key URL-encoded, hex-encoded, spaced or reversed, is not caught.
- Stream latency: a relayed stream holds back the last (longest form - 1) bytes, about
  167 bytes for a key of 28 characters, until more data or the end arrives. On a match the
  stream is cut and the grant is revoked; no further bytes are relayed.
"""

import base64
import hashlib
import hmac
import http.client
import ipaddress
import json
import logging
import re
import secrets
import socket
import ssl
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from ..core.domain import ids
from . import attest as _attest
from . import broker_bridge as wire

BROKER_DISPATCH_ENABLED = False
PREFIX = ids.TOKEN_PREFIXES['broker']

#: what a broker grant forwards (PV20-08 §1): the Anthropic messages endpoint, and the
#: CLI's reachability probe, answered here. Every other target is a local 404.
MESSAGES = '/v1/messages'
HELLO = '/api/hello'
#: the upstream credential: one API key, as a header value
_KEY = re.compile(r'[!-~]+')
#: response headers never relayed back into the boundary
_DROP_BACK = {'connection', 'keep-alive', 'proxy-connection', 'proxy-authenticate', 'te',
              'trailer', 'transfer-encoding', 'upgrade', 'set-cookie', 'content-length'}
#: the audit keeps the last rows only: a client can send requests without end
AUDIT_MAX = 1024
#: in-flight requests the broker holds across all grants; one grant may hold a quarter of
#: them (a cap, not a reservation: owner decision, PV20-09 round 5)
POOL = 8
#: how long the agent's bridge may take to send one request, head and body together, and
#: how long the upstream's name may take to resolve; checked between reads (a read blocked
#: inside the native pipe is the transport's to bound)
READ_DEADLINE_S = 30.0
RESOLVE_TIMEOUT_S = 10.0
# ponytail: two lookups at once; a hung resolver keeps its slot, so later https upstreams get 502 until it returns
RESOLVE_SLOTS = threading.BoundedSemaphore(2)
#: an upstream error body is relayed at most this long, and only if it holds no key, or not at all
ERROR_BODY_MAX = 64 * 1024
#: the only upstream credential the broker sends: an API key (PV20-08b, owner allow-list,
#: PV20-09 round 5). Matched case-insensitively; every other credential is refused
_API_KEY = 'sk-ant-api'
#: a whole API key, and the `sk-ant-` sequences that must each start one (PV20-09 rounds 6, 7)
_API_TOKEN = re.compile(r'sk-ant-api[0-9]{2}-[a-z0-9_-]+', re.I)
_SK_ANT = re.compile(r'sk-ant-', re.I)


class Refused(Exception):
    """A request or grant the broker will not serve: *status* is what the client gets."""

    def __init__(self, status, why):
        super().__init__(why)
        self.status = status


class _Cut(Exception):
    """A relayed response ended early (cap, deadline, grant ended, key leaked) after its head
    was sent: *sent* bytes went out, and the connection is reset rather than closed cleanly."""

    def __init__(self, status, sent):
        super().__init__(status, sent)
        self.status, self.sent = status, sent


class BrokerUnavailable(Exception):
    """A native operation the broker needs does not exist (yet): nothing starts."""


class BrokerClosed(BrokerUnavailable):
    """Core is stopping: nothing starts now, and the next Core may start it."""


@dataclass(frozen=True)
class BrokerLimits:
    """Core-authored policy, never the execution's to choose. `max_requests` has no
    default on purpose: a grant without a request ceiling is refused at issue."""
    max_requests: int = None
    max_headers: int = wire.MAX_HEADERS
    max_header_bytes: int = wire.MAX_HEADER_BYTES
    max_body: int = wire.MAX_BODY
    concurrent: int = wire.CONCURRENT
    max_response: int = 1 << 30
    idle_s: float = 120.0
    deadline_s: float = 1800.0


_COUNT_LIMITS = ('max_requests', 'max_headers', 'max_header_bytes', 'max_body', 'concurrent',
                 'max_response')
_DURATION_LIMITS = ('idle_s', 'deadline_s')


def _well_formed(limits):
    """Every BrokerLimits field of *limits* is usable: counts are positive ints (bool is an
    int, so it is refused), durations are finite positive numbers. Checked before any
    comparison, since NaN makes every `>` false and would pass a ceiling check."""
    return (all(type(getattr(limits, f)) is int and getattr(limits, f) > 0 for f in _COUNT_LIMITS)
            and all(_attest._finite(getattr(limits, f)) and getattr(limits, f) > 0
                    for f in _DURATION_LIMITS))


@dataclass(frozen=True)
class Upstream:
    """Where a grant's requests go: the account's pinned provider. `kind` is `https`, or
    `provider_proxy` for a registered proxy at an exact loopback http endpoint."""
    url: str
    kind: str = 'https'


@dataclass(frozen=True)
class BrokerBinding:
    core_instance: str
    execution_id: str
    process_seq: int
    principal: str              # the isolated principal the pipe must observe
    route_decision_id: str
    account_id: str
    harness_id: str
    model: str
    upstream: Upstream
    limits: BrokerLimits = field(default_factory=BrokerLimits)


def new_token():
    return '%s_%s' % (PREFIX, secrets.token_urlsafe(32))


def forwarded_headers(pairs):
    """The client's forwardable headers by lower-case name; a name sent more than once
    keeps every value, joined in the order sent."""
    out = {}
    for k, v in pairs:
        if wire.forwarded(k):
            name = k.lower()
            out[name] = '%s, %s' % (out[name], v) if name in out else v
    return out


def digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


PIPE_PREFIX = 'archeus.pv20.broker.'


def pipe_name(b, nonce):
    """The pipe's logical name: Core's values only, so an execution cannot choose it."""
    return '%s%s.%s.%d.%s' % (PIPE_PREFIX, b.core_instance, b.execution_id,
                                                b.process_seq, nonce)


_NAT64 = ipaddress.ip_network('64:ff9b::/96')


def _global(addr):
    ip = ipaddress.ip_address(addr)
    if ip.version == 6 and ip in _NAT64:
        # a NAT64 gateway carries the embedded IPv4 address, so that one decides
        ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip.is_global


def check_destination(up, resolve=None):
    """The addresses *up* may be reached at, or Refused. https to public addresses only;
    a provider proxy only at an exact loopback http endpoint. Resolved here, and the
    connection goes to these addresses, so a name cannot re-resolve somewhere else."""
    try:
        u = urlsplit(up.url)
        port = u.port
    except ValueError:
        raise Refused(403, 'the upstream is not a plain host URL') from None
    if u.username or u.password or u.fragment or u.query or not u.hostname:
        raise Refused(403, 'the upstream is not a plain host URL')
    if up.kind == 'provider_proxy':
        try:
            ip = ipaddress.ip_address(u.hostname)
        except ValueError:
            raise Refused(403, 'a provider proxy is named by a loopback address') from None
        if u.scheme != 'http' or not ip.is_loopback or port is None:
            raise Refused(403, 'a provider proxy is an exact loopback http endpoint')
        return [str(ip)]
    if up.kind != 'https' or u.scheme != 'https':
        raise Refused(403, 'the upstream is not https')
    resolve = resolve or (lambda host, port: [a[4][0] for a in socket.getaddrinfo(
        host, port, type=socket.SOCK_STREAM)])
    found = []

    def look():
        try:
            found.append(resolve(u.hostname, port or 443))
        except Exception:
            pass
        finally:
            RESOLVE_SLOTS.release()
    if not RESOLVE_SLOTS.acquire(blocking=False):
        raise Refused(502, 'the upstream does not resolve')
    lookup = threading.Thread(target=look, daemon=True)
    try:
        lookup.start()
    except BaseException:
        RESOLVE_SLOTS.release()         # the thread that would release it never ran
        raise
    lookup.join(RESOLVE_TIMEOUT_S)
    if not found:
        raise Refused(502, 'the upstream does not resolve')
    addrs = sorted(set(found[0]))
    try:
        public = bool(addrs) and all(_global(a) for a in addrs)
    except ValueError:
        public = False
    if not public:
        raise Refused(403, 'the upstream resolves to a non-public address')
    return addrs


class _Pinned(http.client.HTTPSConnection):
    """HTTPS to an address already checked, verifying the certificate for the name."""

    def __init__(self, host, addr, port, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._addr = addr

    def connect(self):
        sock = socket.create_connection((self._addr, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def send_upstream(up, addrs, method, path, headers, body, timeout):
    """One request to the pinned upstream; the response object (a redirect is returned,
    never followed). No proxy variable is read: http.client reads none."""
    u = urlsplit(up.url)
    if up.kind == 'provider_proxy':
        conn = http.client.HTTPConnection(addrs[0], u.port, timeout=timeout)
    else:
        conn = _Pinned(u.hostname, addrs[0], u.port or 443, timeout)
    base = u.path.rstrip('/')
    try:
        conn.request(method, base + path, body=body, headers=headers)
        resp = conn.getresponse()
    except BaseException:
        conn.close()
        raise
    resp.conn = conn                # _forward closes the connection with the response
    return resp


class NativeTransport:
    """The native pipe backend's operations. Not built: each refuses, so no grant exists
    and nothing falls back to TCP (PV20-08 §1; owner 2026-10-21, fail closed)."""

    def create(self, name, principal):
        raise BrokerUnavailable('the native broker pipe is not built (N3 has not run)')

    def launch_bridge(self, endpoint, binding):
        raise BrokerUnavailable('the bridge cannot be launched inside the Job yet')

    def cancel(self):
        pass

    def close(self, endpoint):
        pass


class _Deadline:
    """*f*, refusing the request once the clock passes *end*."""

    def __init__(self, f, clock, end):
        self._f, self._clock, self._end = f, clock, end

    def _read(self, data):
        now = self._clock()
        if not _attest._finite(now) or not _attest._finite(self._end) or now > self._end:
            raise Refused(408, 'the request took too long to arrive')
        return data

    def readline(self, n):
        return self._read(self._f.readline(n))

    def read(self, n):
        return self._read(self._f.read(n))


class Broker:
    """Grants, by token digest, and the per-connection serve. *live(binding, digest)* is
    Core's recheck on every request: the generation is the execution's current one, its
    recorded digest is this one, the terms, account and ceilings still allow it.
    *credentials(binding)* returns the upstream's authentication headers and
    *upstream_of(account_id)* its pinned `Upstream`, both Core-held: no Core-held store of
    provider keys exists yet, so neither has a default and the composition root that
    switches the broker on must supply both. *limits* is Core's policy; its default has no
    request ceiling, so a broker made without one issues nothing."""

    def __init__(self, *, core_instance, live, credentials, upstream_of, limits=None,
                 transport=None, resolve=None, send=send_upstream, clock=time.monotonic,
                 audit=None, pool=POOL):
        self.core_instance = core_instance
        self._live, self._credentials, self.upstream_of = live, credentials, upstream_of
        self.limits = limits or BrokerLimits()
        self.transport = transport or NativeTransport()
        self._resolve, self._send, self._clock = resolve, send, clock
        self.audit = audit if audit is not None else deque(maxlen=AUDIT_MAX)
        self._pool, self._share = pool, max(1, pool // 4)
        self._in_flight = 0         # across all grants, against the pool
        self.busy_refused = 0       # 503s for the pool or a grant's share, counted
        self._pending = {}
        self._grants = {}           # digest -> grant
        # digests issued and never presented; outlives revoke
        self._unasked = set()       # ponytail: one per such launch until Core restarts
        self._closed = False
        self._lock = threading.Lock()
        self._issuing = []          # the threads inside `issue`, which close waits for
        self._drained = threading.Condition(self._lock)

    # ── grants ──

    def issue(self, binding):
        """(token, digest, endpoint, address) for a new process generation, or Refused /
        BrokerUnavailable: then the CLI must not start. Any earlier grant of the
        execution is revoked first: one live generation."""
        if binding.core_instance != self.core_instance:
            raise Refused(403, 'a binding from another Core instance')
        if not (type(self.limits.max_requests) is int and self.limits.max_requests > 0):
            raise Refused(403, 'no request ceiling in Core policy: the grant is refused')
        if not _well_formed(self.limits):
            raise Refused(403, 'a malformed Core policy limit: the grant is refused')
        if not (type(binding.limits.max_requests) is int and binding.limits.max_requests > 0):
            raise Refused(403, 'no request ceiling: the grant is refused')
        limits = binding.limits
        if not _well_formed(limits):
            raise Refused(403, 'a malformed binding limit: the grant is refused')
        over = [f for f in _COUNT_LIMITS + _DURATION_LIMITS
                if getattr(limits, f) > getattr(self.limits, f)]
        if over:
            raise Refused(403, f'a binding ceiling above Core policy ({", ".join(over)}): '
                               'the grant is refused')
        if not all(isinstance(v, str) and v for v in (
                binding.principal, binding.execution_id, binding.account_id,
                binding.harness_id, binding.model)):
            raise Refused(403, 'a binding with an empty principal, execution, account, '
                               'harness or model')
        me = threading.get_ident()
        with self._lock:
            if self._closed:
                raise BrokerClosed('the broker is closed')
            self._issuing.append(me)
        try:
            return self._issue(binding)
        except Exception as err:
            with self._lock:
                closed = self._closed
            if closed and not isinstance(err, BrokerClosed):
                raise BrokerClosed('the broker is closed') from err
            raise
        finally:
            with self._lock:
                self._issuing.remove(me)
                self._drained.notify_all()

    def _issue(self, binding):
        check_destination(binding.upstream, self._resolve)
        self.revoke(binding.execution_id)
        token = new_token()
        d = digest(token)
        with self._lock:
            if self._closed:
                raise BrokerClosed('the broker is closed')
        endpoint = self.transport.create(pipe_name(binding, secrets.token_hex(8)),
                                         binding.principal)
        with self._lock:
            closed = self._closed
            if not closed:
                self._pending[id(endpoint)] = endpoint
        if closed:
            self.transport.close(endpoint)
            raise BrokerClosed('the broker is closed')
        try:
            address = self.transport.launch_bridge(endpoint, binding)
        except BaseException:
            with self._lock:
                self._pending.pop(id(endpoint), None)
            self.transport.close(endpoint)
            raise
        with self._lock:
            self._pending.pop(id(endpoint), None)
            closed = self._closed
            stale = [] if closed else [
                self._grants.pop(k) for k, g in list(self._grants.items())
                if g['binding'].execution_id == binding.execution_id]
            if not closed:
                self._grants[d] = {'binding': binding, 'endpoint': endpoint, 'requests': 0,
                                   'active': 0, 'address': address}
                self._unasked.add(d)
        if closed:
            # A launch already in flight may finish after close drained its endpoint.
            self.transport.close(endpoint)
            raise BrokerClosed('the broker is closed')
        for g in stale:
            self.transport.close(g['endpoint'])
        return token, d, endpoint, address

    def revoke(self, execution_id):
        with self._lock:
            gone = [d for d, g in self._grants.items()
                    if g['binding'].execution_id == execution_id]
            grants = [self._grants.pop(d) for d in gone]
        for g in grants:
            self.transport.close(g['endpoint'])
        return len(grants)

    def reach(self, execution_id):
        """The address (the pipe name) the live grant of *execution_id* is reached at, or None."""
        with self._lock:
            return next((g['address'] for g in self._grants.values()
                         if g['binding'].execution_id == execution_id), None)

    def unused(self, token_digest):
        """True when this broker issued the grant and its holder never presented it. False
        for a grant it does not know, as after a Core restart."""
        with self._lock:
            return token_digest in self._unasked

    def sweep(self, live_ids):
        """Revoke every grant whose execution is no longer live: every end path, without
        each one having to remember."""
        with self._lock:
            ids = {g['binding'].execution_id for g in self._grants.values()}
        return sum(self.revoke(x) for x in ids - set(live_ids))

    def revoke_all(self):
        with self._lock:
            ids = {g['binding'].execution_id for g in self._grants.values()}
        return sum(self.revoke(x) for x in ids)

    def close(self, *, deadline=None):
        """Revoke grants and drain issues until the shared stop deadline."""
        me = threading.get_ident()
        with self._drained:
            self._closed = True
        self.transport.cancel()
        with self._drained:
            drained = self._drained.wait_for(
                lambda: all(t == me for t in self._issuing),
                timeout=None if deadline is None else max(0.0, deadline - time.monotonic()))
        with self._lock:
            pending = list(self._pending.values())
            self._pending.clear()
        for endpoint in pending:
            self.transport.close(endpoint)
        revoked = self.revoke_all()
        if not drained:
            logging.getLogger(__name__).warning("broker drain timed out; admission is closed")
        return revoked

    def authorize(self, token, principal, endpoint=None):
        """The grant *token* names, for a client the pipe observed as *principal*; with an
        *endpoint*, only a grant issued at that endpoint."""
        if not (isinstance(token, str) and token.startswith(PREFIX + '_')):
            raise Refused(401, 'not a broker token')
        d = digest(token)
        with self._lock:
            g = next((v for k, v in self._grants.items()
                      if hmac.compare_digest(k.encode(), d.encode())), None)
        if g is None:
            raise Refused(401, 'the broker token is unknown or revoked')
        if not (isinstance(principal, str) and principal == g['binding'].principal):
            raise Refused(403, 'the pipe client is not the execution it was issued to')
        if endpoint is not None and g['endpoint'] is not endpoint:
            raise Refused(403, 'the token was issued at another endpoint')
        if not self._live(g['binding'], d):
            self.revoke(g['binding'].execution_id)
            raise Refused(401, 'the grant is no longer the live generation')
        return g, d

    # ── one pipe connection ──

    def serve(self, rfile, write, principal, endpoint=None, abort=None):
        """Serve one request read from *rfile*, writing the response with *write*;
        *principal* is what the native backend observed for the pipe client, *endpoint*
        the one it arrived at (a grant answers nowhere else). Never
        raises: every refusal is a local response, and any other error is a local 500
        that carries no text of it. The head is checked before the body is read. Each
        message request (POST /v1/messages) counts against the grant's ceiling whatever
        its body; the hello probe and refused endpoints do not count. A response cut
        after it began calls *abort* (the connection is reset, so the client cannot
        take the cut for a complete body). Returns the audit row."""
        row = {'execution_id': None, 'model': None, 'endpoint': None, 'status': None,
               'bytes_in': 0, 'bytes_out': 0, 'duration_ms': 0}
        t0 = self._clock()
        held = {}
        written = []

        def put(data):
            written.append(1)
            write(data)

        def admit(head):
            row['endpoint'] = ('%s %s' % (head.method, head.path))[:200]
            g, d = self.authorize(_bearer(head), principal, endpoint)
            b = g['binding']
            held.update(g=g, d=d, b=b)
            with self._lock:
                self._unasked.discard(d)
            size = len(head.method) + len(head.target) + 13 + sum(
                len(k) + len(v) + 4 for k, v in head.headers) + 2
            if len(head.headers) > b.limits.max_headers or size > b.limits.max_header_bytes:
                raise wire.BadRequest('the head is over the grant ceiling')
            row['execution_id'], row['model'] = b.execution_id, b.model
            if head.method == 'HEAD' and head.path == HELLO and not head.query:
                held['hello'] = True
                return 0
            if not (head.method == 'POST' and head.path == MESSAGES
                    and head.query in ('', 'beta=true')):
                raise Refused(404, 'not a brokered endpoint')
            with self._lock:
                if g['requests'] >= b.limits.max_requests:
                    raise Refused(429, 'the grant has used its requests')
                if g['active'] >= b.limits.concurrent:
                    raise Refused(429, 'too many requests at once')
                if g['active'] >= self._share:
                    self._busy('this grant holds its share of the broker')
                if self._in_flight >= self._pool:
                    self._busy('the broker is busy')
                g['requests'] += 1
                g['active'] += 1
                self._in_flight += 1
                held['active'] = True
            return b.limits.max_body

        try:
            req = wire.read_request(_Deadline(rfile, self._clock, t0 + READ_DEADLINE_S),
                                   admit=admit)
            row['bytes_in'] = len(req.body)
            if held.get('hello'):
                put(wire.local_reply(204, 'No Content'))
                row['status'] = 204
                return row
            _model_of(req.body, held['b'].model)
            row['status'], row['bytes_out'] = self._forward(req, held['b'], held['d'], put,
                                                            t0)
        except wire.BadRequest as r:
            row['status'] = r.status
            _reply(write, r.status, 'Refused')
        except Refused as r:
            row['status'] = r.status
            _reply(write, r.status, 'Refused')
        except _Cut as cut:             # the response had begun: it is reset, never ended as complete
            row['status'], row['bytes_out'] = cut.status, cut.sent
            if abort is not None:
                abort()
        except Exception as err:
            wire.log_failure(err, 'broker request failed after its response began' if written
                             else 'broker request failed; answered 500')
            row['status'] = 500
            if not written:         # once a response is open, an error ends it, never starts another
                _reply(write, 500, 'Internal Error')
            elif abort is not None:
                abort()
        finally:
            if held.get('active'):
                with self._lock:
                    held['g']['active'] -= 1
                    self._in_flight -= 1
            row['duration_ms'] = int((self._clock() - t0) * 1000)
            self.audit.append(row)
        return row

    def _busy(self, why):
        """A 503 for the pool or a grant's share; the caller holds the lock."""
        self.busy_refused += 1
        raise Refused(503, why)

    def _forward(self, req, b, d, write, t0):
        if d not in self._grants:       # a revoked grant resolves nothing and fetches no credential
            raise Refused(401, 'the grant is no longer the live generation')
        addrs = check_destination(b.upstream, self._resolve)
        creds = self._credentials(b)
        one = isinstance(creds, dict) and set(creds) == {'x-api-key'}
        key = creds['x-api-key'] if one else None
        if not (isinstance(key, str) and _KEY.fullmatch(key)):
            raise Refused(403, 'the upstream credential is not one API key')
        if not key.lower().startswith(_API_KEY):
            raise Refused(403, 'the upstream credential is not an sk-ant-api key')
        fwd = [v for k, v in req.headers if wire.forwarded(k)]
        flat = ''.join(re.sub(r'[\s,;:"\']', '', v) for v in fwd)     # split across headers too
        if any(_foreign_credential(v) for v in fwd + [flat]):
            raise Refused(403, 'a forwarded header carries a credential that is not an API key')
        headers = forwarded_headers(req.headers)
        headers['x-api-key'] = key
        headers['Content-Length'] = str(len(req.body))
        if d not in self._grants or not self._live(b, d):
            raise Refused(401, 'the grant is no longer the live generation')
        try:
            resp = self._send(b.upstream, addrs, req.method, req.target, headers, req.body,
                              b.limits.idle_s)
        except (OSError, http.client.HTTPException):
            # never retried: the request may already have reached the provider
            write(wire.local_reply(502, 'Bad Gateway'))
            return 502, 0
        try:
            return self._relay(resp, b, d, key, write, t0)
        finally:
            # send_upstream attaches its connection; closing it closes the response too
            conn = getattr(resp, 'conn', None)
            if conn is not None:
                conn.close()

    def _relay(self, resp, b, d, key, write, t0):
        if 300 <= resp.status < 400:
            write(wire.local_reply(502, 'Bad Gateway'))   # a redirect is never followed
            return 502, 0
        reason = resp.reason or ''
        if not wire.clean(reason) or _leaks(reason, key):
            reason = ''                 # a status line with a control character or the key: not relayed
        out = ['HTTP/1.1 %d %s' % (resp.status, reason)]
        flat = ''
        for k, v in resp.getheaders():
            line = '%s: %s' % (k, v)
            if k.lower() in _DROP_BACK or not wire.clean(line) or _leaks(line, key):
                continue
            joined = flat + re.sub(r'[\s,;:"\']', '', v)
            if _leaks(joined, key):
                continue                # the key split across headers: the later part dropped
            flat = joined
            out.append(line)
        if resp.status >= 400:
            # an error body is read under the grant's deadline and liveness, like a stream;
            # it is relayed whole and without the key, or not at all
            buf, whole = bytearray(), False
            while True:
                if (self._clock() - t0 > b.limits.deadline_s or d not in self._grants
                        or not self._live(b, d)):
                    break
                chunk = resp.read1(65536) if hasattr(resp, 'read1') else resp.read(65536)
                if not chunk:
                    whole = not _short(resp)
                    break
                buf += chunk
                if len(buf) > ERROR_BODY_MAX:
                    break
            body = bytes(buf) if whole and not _leaks(buf, key) else b''
            out += ['Content-Length: %d' % len(body), 'Connection: close']
            write(('\r\n'.join(out) + '\r\n\r\n').encode('latin-1') + body)
            return resp.status, len(body)
        out.append('Connection: close')
        write(('\r\n'.join(out) + '\r\n\r\n').encode('latin-1'))
        # the key may be split across chunks: only the tail that could still start a form is held
        forms = tuple(f.lower() for f in _forms(key))
        held, sent, got = b'', 0, 0
        while True:
            if (self._clock() - t0 > b.limits.deadline_s or d not in self._grants
                    or not self._live(b, d)):
                raise _Cut(resp.status, sent)   # the grant ended or the deadline passed mid-stream
            chunk = resp.read1(65536) if hasattr(resp, 'read1') else resp.read(65536)
            if not chunk:
                break
            if got + len(chunk) > b.limits.max_response:
                raise _Cut(resp.status, sent)
            got += len(chunk)
            buf = held + chunk
            if _leaks(buf, key):
                self.revoke(b.execution_id)     # the key is in the stream: cut it, end the grant
                raise _Cut(resp.status, sent)
            cut = len(buf) - _prefix_tail(buf.lower(), forms)
            if cut:
                write(buf[:cut])
                sent += cut
            held = buf[cut:]
        if held:
            write(held)
            sent += len(held)
        if _short(resp):
            raise _Cut(resp.status, sent)
        return resp.status, sent


def _short(resp):
    """The upstream ended before the length it announced: http.client raises for a chunked
    body only, and just stops for a counted one."""
    return bool(getattr(resp, 'length', None))


def _reply(write, status, reason):
    try:
        write(wire.local_reply(status, reason))
    except OSError:
        pass                            # the client went away: nothing to tell it


def _forms(key):
    """The forms an upstream may echo the key in: as itself, in base64 at each of the three
    alignments a larger blob can give it (whole 3-byte groups only), as JSON \\u escapes."""
    k = key.encode('latin-1')
    bases = tuple(base64.b64encode(k[j:][:(len(k) - j) // 3 * 3]) for j in range(3))
    return (k, *bases, ''.join('\\u%04x' % ord(c) for c in key).encode('ascii'))


def _foreign_credential(text):
    """True when *text* holds an `sk-ant-` sequence that does not start a whole API key."""
    return any(not _API_TOKEN.match(text, m.start()) for m in _SK_ANT.finditer(text))


def _prefix_tail(low, forms):
    """The length of the longest suffix of *low* that is a proper prefix of a form: the only
    bytes a later chunk could complete into a form (*low* and *forms* are lower-case)."""
    best = 0
    for f in forms:
        for n in range(min(len(f) - 1, len(low)), best, -1):
            if low.endswith(f[:n]):
                best = n
                break
    return best


def _leaks(data, key):
    """True when *data* holds the key in one of `_forms`, case-folded."""
    raw = data.encode('latin-1', 'replace') if isinstance(data, str) else bytes(data)
    low = raw.lower()
    return any(f.lower() in low for f in _forms(key))


def _bearer(req):
    scheme, _, token = (req.header('authorization') or '').partition(' ')
    return token.strip() if scheme.lower() == 'bearer' else None


def _model_of(body, model):
    """Read-only check: one unambiguous string `model`, the pinned one. The bytes forwarded
    are the ones received."""
    try:
        doc = json.loads(body, object_pairs_hook=_no_dupes)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise Refused(400, 'the body is not JSON') from None
    if not isinstance(doc, dict) or doc.get('model') != model or not isinstance(model, str):
        raise Refused(403, 'the request names a model its route did not pin')


def _no_dupes(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError('a duplicate JSON key')
    return dict(pairs)
