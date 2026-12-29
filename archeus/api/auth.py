"""Authentication, not authorization (p3.5b design gate §3 D2, D5, D7, §4).

This layer answers two questions only: is this a live device credential, and
does the credential carry the route's coarse scope. Whether a principal may
fire a given trigger on a given subject is P9's, decided inside the
application layer; nothing here reads a mission, a policy or an actor kind.

Secrets: a device token is `dev_` + 256 random bits, sent only as
`Authorization: Bearer`. Core stores `sha256(token)`; the one plaintext copy at
rest is `run/local-token`. A launch code lives in this process's memory for
60 s, is used once, and is never logged or persisted.
"""

import hashlib
import hmac
import ipaddress
import math
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from ..core.domain import ids
from ..core.domain.instants import instant

SCOPES = ('observe', 'control', 'approve', 'admin')
#: The local token (the CLI, `archeus core --open`) holds every scope.
LOCAL_SCOPES = SCOPES
#: A browser device made from a launch code is read-only (USER D-scope) unless
#: its minter asks for more of its own scopes (p16-design-gate D2).
LAUNCH_SCOPES = ('observe',)
LAUNCH_TTL_S = 60.0
LAUNCH_PLATFORMS = ('web', 'desktop')
#: P15 pairing (p15-design-gate §6): a code's life, a paired client's default
#: scopes, its credential's life (D8) and the platforms it may declare.
PAIR_TTL_S = 120.0
PAIR_SCOPES = ('observe', 'control', 'approve')
PAIRED_TOKEN_DAYS = 180
PAIR_PLATFORMS = ('web', 'desktop', 'ios', 'android')
PIN = re.compile(r'[0-9]{6,12}')

CSP = ("default-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def security_headers(cache='no-store'):
    """The headers every response carries (§4), whatever produced it."""
    return {'Content-Security-Policy': CSP, 'X-Content-Type-Options': 'nosniff',
            'Referrer-Policy': 'no-referrer', 'Cache-Control': cache}


def new_token():
    return '%s_%s' % (ids.TOKEN_PREFIXES['device'], secrets.token_urlsafe(32))


def token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def bearer(header):
    """The token of an `Authorization: Bearer <token>` header, or None."""
    scheme, _, token = (header or '').partition(' ')
    token = token.strip()
    if scheme.lower() != 'bearer' or not token or ids.token_kind(token) != 'device':
        return None
    return token


def iso(dt):
    return dt.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def now_iso():
    return iso(datetime.now(timezone.utc))


def iso_in(seconds):
    return iso(datetime.now(timezone.utc) + timedelta(seconds=seconds))


def live(cred, presented_hash, now=None):
    """True when a `queries.credential` row is a usable device credential:
    the hash matches (compared as bytes), it is neither revoked nor expired,
    and its device is ACTIVE."""
    if cred is None or not hmac.compare_digest(cred['token_hash'].encode('ascii'),
                                               presented_hash.encode('ascii')):
        return False
    if cred['revoked_at'] is not None or cred['device_state'] != 'ACTIVE':
        return False
    if cred['expires_at'] is None:
        # pairing always writes an expiry (p15 D8); only local and launch credentials have none
        return cred.get('device_origin') != 'paired'
    at, until = instant(cred['expires_at']), instant(now or now_iso())
    return at is not None and until is not None and at > until


#: Who is on the other end of a connection (ADR-0053 R1-A, T-053 §4): only the
#: user's own processes may hold user-device authority.
USER, EXECUTION, VERIFIER, UNDETERMINED = 'user', 'execution', 'verifier', 'undetermined'
ORIGINS = (USER, EXECUTION, VERIFIER, UNDETERMINED)


def attest_user(peer):
    """The attestor until R1-A is activated: every peer is taken as the user, so
    nothing changes (T-057). A real one observes the process behind *peer*."""
    return USER


class Origin:
    """The accepted origins: `http://127.0.0.1:<port>` (D10, §18.3) and, when
    the user enables remote access, `https://<host>` for each configured tunnel
    host (p15-design-gate §8.2, D16). `localhost` is deliberately NOT a second
    name for the local one: a second origin is a second IndexedDB token and a
    second stream leader (A41)."""

    def __init__(self, port, remote_hosts=()):
        self.port = port
        self.host = '127.0.0.1:%d' % port
        self.origin = 'http://' + self.host
        self.remote = tuple(remote_host(h) for h in remote_hosts)

    def host_ok(self, host):
        return host == self.host or host in self.remote

    def local_host(self, host):
        """The request named the loopback origin, not a tunnel's host: half of
        what makes a request local — the other half is the peer (p15 §8.3)."""
        return host == self.host

    def origin_for(self, host):
        """The origin a request naming *host* must come from; no Host (never a
        real request: the Host check runs first) is the local one."""
        return self.origin if host in (None, self.host) else 'https://%s' % host

    def fetch_ok(self, headers):
        """Fetch metadata: a browser request is same-origin (or typed into the
        address bar), and its Origin is the one its own Host names — a tunnel
        host only over https; a request with neither header is not a browser's."""
        site = _values(headers, 'Sec-Fetch-Site')
        if len(site) > 1 or site and site[0] not in ('same-origin', 'none'):
            return False
        origin = _values(headers, 'Origin')
        if len(origin) > 1:
            return False
        return not origin or origin[0] == self.origin_for(headers.get('Host'))


def _values(headers, name):
    """Every value of a header: a message keeps repeats, a plain dict holds one."""
    if hasattr(headers, 'get_all'):
        return headers.get_all(name) or []
    value = headers.get(name)
    return [] if value is None else [value]


_HOSTNAME = re.compile(r'(?=[a-z0-9.:-]*[a-z])[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
                       r'(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+(?::[0-9]{1,5})?')


def remote_host(host):
    """A tunnel host as its Host header will carry it: a DNS name with at least
    one dot, optionally `:port`. No wildcard, no IP literal, no scheme."""
    h = (host or '').strip()
    # lower() folds some non-ASCII letters (KELVIN SIGN) into ASCII, so check first
    h = h.lower() if h.isascii() else ''
    h = h.removesuffix(':443')      # a browser never sends the https default port
    name, _, port = h.partition(':')
    if (not _HOSTNAME.fullmatch(h) or name.split('.')[-1].isdigit()
            or port and not 0 < int(port) <= 65535):
        raise ValueError('a remote host is a DNS name such as pc.tailnet.ts.net: %r' % host)
    return h


def loopback_peer(address):
    host = address[0] if isinstance(address, tuple) else address
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    # some Python patch releases call ::ffff:127.0.0.1 loopback: refused on all of them
    return ip.is_loopback and getattr(ip, 'ipv4_mapped', None) is None


class LaunchCodes:
    """In-memory, single-use, short-lived codes: `{sha256(code): (expires,
    payload)}`. `redeem` pops under the lock, so of two concurrent redemptions
    exactly one finds the code — the pop IS the use. A launch code's payload is
    its minter, (principal, device)."""

    def __init__(self, clock=time.monotonic, ttl=LAUNCH_TTL_S):
        self.clock, self.ttl = clock, ttl
        self._codes = {}
        self._lock = threading.Lock()

    def _sweep(self, now):
        self._codes = {h: v for h, v in self._codes.items() if v[0] > now}

    def _mint(self, payload, nbytes=32):
        code = secrets.token_urlsafe(nbytes)
        now = self.clock()
        with self._lock:
            self._sweep(now)
            self._codes[token_hash(code)] = (now + self.ttl, payload)
        return code

    def take(self, code):
        """(expires, payload) of a live code, popped: the code is spent until `put_back`."""
        if not isinstance(code, str) or not code:
            return None
        with self._lock:
            self._sweep(self.clock())
            hit = self._codes.pop(token_hash(code), None)
        if hit is None or self.clock() > hit[0]:
            return None
        return hit

    def put_back(self, code, hit):
        """Re-arm a taken code whose redemption failed before it committed."""
        with self._lock:
            self._codes[token_hash(code)] = hit

    def _pop(self, code):
        hit = self.take(code)
        return None if hit is None else hit[1]

    def mint(self, principal_id, device_id, scopes=LAUNCH_SCOPES, supersede=None):
        """*scopes* are the grant the minter asked for, already bounded by its
        own (p16-design-gate D2); the redeemer cannot change them. *supersede*
        (p20-design-gate D1) names the slot whose earlier holders the redeem
        revokes, fixed here like the scopes."""
        return self._mint((principal_id, device_id, tuple(scopes), supersede))

    def redeem(self, code):
        """(principal_id, device_id, scopes, supersede) of the minter's grant, or
        None — for a reused, expired, unknown and malformed code alike."""
        return self._pop(code)

    def __len__(self):
        return len(self._codes)


class PairingLocked(RuntimeError):
    """Too many failed redemptions from one peer: that peer is refused (p15 D10)."""


class PairingCodes(LaunchCodes):
    """Pairing bootstrap codes (p15-design-gate §6, D7, D10): 128 bits, 120 s,
    single use. The payload is the grant fixed at the start (starter, scopes,
    name, host label), so a redeemer cannot widen it. More than `FAIL_LIMIT`
    failed redemptions from one peer inside `FAIL_WINDOW_S` refuse that peer's
    redemptions until the window has passed. Live codes are never cleared by a
    failure: a stranger cannot burn another device's pending code (Q370)."""

    FAIL_LIMIT = 10
    FAIL_WINDOW_S = 60.0

    def __init__(self, clock=time.monotonic, ttl=PAIR_TTL_S):
        super().__init__(clock=clock, ttl=ttl)
        self._fails = {}
        self._locked = {}

    def mint(self, grant):
        return self._mint(dict(grant), nbytes=16)

    def redeem(self, code, peer=None, check=None):
        """The grant, or None (unknown, expired, reused, malformed alike). *check* is
        given a live code's (expires, grant) before it is spent; what it raises leaves the
        code usable, and `put_back` with that pair undoes the spending;
        raises PairingLocked while the breaker is open for *peer* (an address or
        an (address, port) pair: the port is ignored)."""
        peer = peer[0] if isinstance(peer, tuple) else peer
        now = self.clock()
        with self._lock:
            locked = now < self._locked.get(peer, float('-inf'))
        if locked:
            raise PairingLocked()
        hit = self.take(code)
        if hit is not None:
            if check is not None:
                try:
                    check(hit)
                except BaseException:
                    self.put_back(code, hit)
                    raise
            return hit[1]
        with self._lock:
            # ponytail: one dict entry per peer address, swept on each failure; a
            # per-address counter is enough for a LAN, add an LRU cap if peers explode
            live = now - self.FAIL_WINDOW_S
            self._fails = {p: ts for p, ts in self._fails.items() if ts[-1] > live}
            self._locked = {p: until for p, until in self._locked.items() if until > now}
            fails = [t for t in self._fails.get(peer, ()) if t > now - self.FAIL_WINDOW_S] + [now]
            if len(fails) > self.FAIL_LIMIT:
                self._fails.pop(peer, None)
                self._locked[peer] = now + self.FAIL_WINDOW_S
                raise PairingLocked()
            self._fails[peer] = fails
        return None

    def withdraw(self, code, device_id):
        """Drop a live code that *device_id* started; True if it was dropped. Not a
        redemption: the breaker never counts it, and another device's code stays live."""
        if not isinstance(code, str) or not code:
            return False
        h = token_hash(code)
        with self._lock:
            self._sweep(self.clock())
            hit = self._codes.get(h)
            if hit is None or hit[1]['device_id'] != device_id:
                return False
            del self._codes[h]
        return True


class StepUpFailures:
    """Wrong step-up PIN proofs per client, in memory (p15 D19, A-PIN-1206e): the
    `LIMIT`th in a row locks its proofs out for `WAIT_S`, the device itself stays live,
    doubled on each repeat lockout of the same device (no cap). When the wait has
    passed the count is cleared and proofs are admitted again. A correct proof
    resets the count and the lockout; it also clears the repeats when the device's last
    lockout was armed `QUIET_S` or more before it (owner Q434), measured from the arming,
    not from the end of the wait. A proof in flight is reserved by `begin`,
    under the same lock as the count it is checked against, so failures plus
    proofs under way never pass `LIMIT`."""

    LIMIT = 5
    WAIT_S = 900.0
    #: past this many devices with repeats, the oldest without an armed lockout go
    MAX_REPEATS = 1024
    QUIET_S = 86400.0

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._n = {}
        self._live = {}
        self._until = {}
        self._repeats = {}
        self._armed = {}                    # device -> when its last lockout was armed
        self._lock = threading.Lock()

    def _lift(self, device_id):
        """Clear the lockout once its wait has passed. Call under the lock."""
        if device_id in self._until and self.clock() >= self._until[device_id][0]:
            del self._until[device_id]
            self._n.pop(device_id, None)

    def begin(self, device_id):
        """True when a proof may run now; it must be paired with `end`."""
        with self._lock:
            self._lift(device_id)
            if self._n.get(device_id, 0) + self._live.get(device_id, 0) >= self.LIMIT:
                return False
            self._live[device_id] = self._live.get(device_id, 0) + 1
            return True

    def end(self, device_id):
        with self._lock:
            self._live[device_id] -= 1
            if not self._live[device_id]:
                del self._live[device_id]

    def failed(self, device_id):
        """True when this failure is the one that locks the device."""
        with self._lock:
            self._lift(device_id)
            self._n[device_id] = self._n.get(device_id, 0) + 1
            if self._n[device_id] == self.LIMIT:
                repeats = self._repeats.get(device_id, 0) + 1
                self._repeats[device_id] = repeats
                wait = self.WAIT_S * 2 ** (repeats - 1)
                self._until[device_id] = (self.clock() + wait, wait)
                self._armed[device_id] = self.clock()
                over = len(self._repeats) - self.MAX_REPEATS
                if over > 0:
                    idle = [d for d in self._repeats
                            if d not in self._until or self.clock() >= self._until[d][0]]
                    for d in idle[:over]:
                        del self._repeats[d]
                        self._armed.pop(d, None)
            return self._n[device_id] >= self.LIMIT

    def reset(self, device_id):
        with self._lock:
            self._n.pop(device_id, None)
            self._until.pop(device_id, None)
            armed = self._armed.get(device_id)
            if armed is not None and self.clock() - armed >= self.QUIET_S:
                del self._armed[device_id]
                self._repeats.pop(device_id, None)

    def locked(self, device_id):
        """True while the count stands at LIMIT, i.e. a lockout is armed and its wait runs."""
        with self._lock:
            self._lift(device_id)
            return self._n.get(device_id, 0) >= self.LIMIT

    def lock_of(self, device_id):
        """(wait_s, whole seconds left) of the device's lockout, or None."""
        with self._lock:
            self._lift(device_id)
            if device_id not in self._until:
                return None
            until, wait = self._until[device_id]
            return wait, math.ceil(until - self.clock())
