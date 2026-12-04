"""The native origin backend: bind the peer's process at accept, re-check per request.

No socket-owner, PID, token or SID probe lives here: every outside fact arrives
through the injected `origin.AttestationReaders` bundle and is decided by the
pure attestor (`archeus/node/attest.py`). `attest` answers once per accepted
connection and keeps the returned `ProcessBinding` on the evidence the connection
holds; `valid` re-checks that binding before any privileged effect, and a missing,
expired, dead, recycled or unreadable binding is refused. Built with no readers
this shipped backend authorizes nothing. A peer in no Core Job, with no launcher
ancestor, in Core's session, on the direct loopback path, is attested USER by
exclusion; the Core path registry (`origin.CorePathRegistry`) still has to approve it.
"""
import threading

from ..api import origin
from ..api.origin import OriginClass, OriginEvidence, PathClass
from . import attest as _attest

ATTESTED = 'attested'
NO_EVIDENCE = 'no_evidence'
NOT_DIRECT = 'not_direct_loopback'
WAIT_S = 1.0          # a concurrent re-attest loser waits this long for the winner
_BUSY = object()      # a re-attestation in flight
_PENDING = object()   # an attestation in flight


class WindowsOriginBackend:
    def __init__(self, *, readers=None):
        self.readers = readers
        # accept generation -> (first binding, current binding, last attempt); None once
        # a re-attestation failed; _BUSY while one runs, _PENDING while attest runs.
        # Stored by attest, never invented.
        self._rebound = {}
        self._guard = threading.Lock()
        self._settled = threading.Condition(self._guard)

    def attest(self, context):
        if self.readers is None:
            return OriginEvidence(accept_generation=context.accept_generation)
        key = context.accept_generation
        with self._guard:
            self._rebound[key] = _PENDING     # a release that lands first leaves nothing behind
        result, failure = None, None
        try:
            result = _attest.attest_peer(**self.readers.attest_kwargs(_remote_port(context)))
        except Exception as exc:
            failure = '%s: %s' % (type(exc).__name__, exc)
        finally:
            with self._guard:
                if self._rebound.get(key) is _PENDING:
                    if result is not None and result.ok and result.binding is not None:
                        self._rebound[key] = (result.binding, result.binding, None)
                    else:
                        del self._rebound[key]
        if result is None or not result.ok or result.binding is None:
            return OriginEvidence(accept_generation=key, reason=failure or _reason(result))
        if result.binding.core_job_at_accept:
            # a peer proven to sit under the launcher inside Core's Job is an execution's
            # process, never the user's; the path stays unapproved until Core's registry says
            return self._evidence(context, OriginClass.EXECUTION, PathClass.UNAPPROVED,
                                  result.binding)
        if not origin.direct_loopback(context):
            return OriginEvidence(accept_generation=context.accept_generation,
                                  reason=NOT_DIRECT)
        return self._evidence(context, OriginClass.USER, PathClass.DIRECT_LOCAL, result.binding)

    @staticmethod
    def _evidence(context, kind, path, binding):
        return OriginEvidence(origin=kind, path=path,
                              identity='process:%d:%s' % (binding.pid, binding.creation_time),
                              process_binding=binding,
                              accept_generation=context.accept_generation, reason=ATTESTED)

    def valid(self, context, evidence):
        if self.readers is None:
            return False
        binding = getattr(evidence, 'process_binding', None)
        if getattr(binding, 'remote_port', None) != _remote_port(context):
            return False
        key = context.accept_generation
        with self._guard:
            # a concurrent re-attest is in flight: wait for it once, bounded, then read its result
            self._settled.wait_for(lambda: self._rebound.get(key) is not _BUSY, timeout=WAIT_S)
            absent = key not in self._rebound
            state = self._rebound.get(key, (binding, binding, None))
        if not isinstance(state, tuple) or state[0] != binding:
            return False
        result = _attest.binding_valid(state[1], **self.readers.recheck_kwargs())
        if result.ok:
            return True
        # an absent key (never attested, or released) is never re-attested: no stored first binding
        if absent or self.readers.reattest is not True or result.failures != (_attest.EXPIRED,):
            return False
        return self._reattest(key, state)

    def _reattest(self, key, state):
        first, _, last = state
        kwargs = self.readers.attest_kwargs(first.remote_port)
        try:
            now = kwargs['clock']()
        except Exception:
            return False
        if not _attest._finite(now) or (last is not None
                                      and now - last < origin.REATTEST_INTERVAL_S):
            return False
        with self._guard:
            if self._rebound.get(key) is not state:
                return False
            self._rebound[key] = _BUSY
        ok, bound = False, None
        try:
            result = _attest.attest_peer(**kwargs)
            bound = result.binding
            ok = result.ok and bound is not None and (
                bound.pid, bound.creation_time, bound.core_job_at_accept) == (
                first.pid, first.creation_time, first.core_job_at_accept)
        except Exception:
            ok = False
        with self._guard:
            if self._rebound.get(key) is _BUSY:
                self._rebound[key] = (first, bound, now) if ok else None
            self._settled.notify_all()
            # released while the check ran: no entry is put back, so it is not a pass
            return ok and isinstance(self._rebound.get(key), tuple)

    def release(self, context, evidence):
        with self._guard:
            self._rebound.pop(context.accept_generation, None)
            self._settled.notify_all()


def _remote_port(context):
    """The accepted peer's port: the only key the owner lookup may take."""
    return context.remote_endpoint[1]


def _reason(result):
    return result.failures[0] if result.failures else NO_EVIDENCE
