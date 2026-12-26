"""T-1511: uncovered branches of archeus/node/broker_listener.py lines 100-201 (_Listener
accept, admit, still, refused, handle after close). Fakes only: no socket is bound, no
connection is served, no network; the real origin.bounded runs its daemon thread as in
production. The thread-start failure is reached by replacing threading.Thread for one
synchronous _accept call.

Ranked as the card asks: fail-closed re-attestation first, then slot exhaustion and
admission refusals, then accept-loop exits. Each test names the branch it catches.
"""

import threading
from types import SimpleNamespace

import pytest

from archeus.api.origin import ConnectionContext, OriginClass, OriginEvidence, PathClass
from archeus.node import broker as B
from archeus.node import broker_listener as L

PORT = 47999
GEN = 'gen-1'


class FakeConn:
    def __init__(self):
        self.log = []

    def getsockname(self):
        self.log.append('getsockname')
        return ('127.0.0.1', PORT)

    def getpeername(self):
        return ('127.0.0.1', 5000)

    def shutdown(self, how):
        self.log.append('shutdown')

    def close(self):
        self.log.append('close')


class FakeListenSock:
    def __init__(self, accepts):
        self._accepts = list(accepts)
        self.calls = 0

    def accept(self):
        self.calls += 1
        item = self._accepts.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item, ('127.0.0.1', 5000)


class Backend:
    def __init__(self, valid=True):
        self._valid = valid
        self.attested = []

    def attest(self, context):
        self.attested.append(context)

    def valid(self, context, evidence):
        if isinstance(self._valid, BaseException):
            raise self._valid
        return self._valid

    def release(self, context, evidence):
        pass


def listener(sock=None, backend=None, principal=lambda ev: 'archeus.x'):
    broker = SimpleNamespace(audit=[])
    lst = L._Listener(sock or FakeListenSock([]), PORT, backend or Backend(), principal,
                      SimpleNamespace(broker=broker))
    lst.binding = SimpleNamespace(execution_id='e1', model='claude-x')
    return lst


def ctx(local_port=PORT):
    return ConnectionContext(socket=None, local_endpoint=('127.0.0.1', local_port),
                             remote_endpoint=('127.0.0.1', 5000), accept_generation=GEN)


def ev(origin=OriginClass.EXECUTION, identity='p1'):
    return OriginEvidence(origin=origin, path=PathClass.DIRECT_LOCAL, identity=identity,
                          process_binding=object(), accept_generation=GEN, reason='attested')


def test_still_refuses_a_truthy_verdict_that_is_not_true():
    # broker_listener.py:182-188: the gate is `is True`, so 'yes' refuses with 403
    with pytest.raises(B.Refused) as e:
        listener(backend=Backend(valid='yes'))._still(ctx(), ev())
    assert e.value.status == 403


def test_still_fails_closed_when_the_backend_raises():
    # broker_listener.py:184-186: the exception does not escape; the request is refused 403
    with pytest.raises(B.Refused) as e:
        listener(backend=Backend(valid=RuntimeError('boom')))._still(ctx(), ev())
    assert e.value.status == 403


def test_still_passes_when_the_backend_says_true():
    # broker_listener.py:184-188: the peer is still the attested process, nothing raised
    assert listener(backend=Backend(valid=True))._still(ctx(), ev()) is None


def test_accept_closes_a_connection_when_all_slots_are_held_and_keeps_looping():
    # broker_listener.py:121-123: the ninth connection is closed unread, and the loop goes on
    conn = FakeConn()
    sock = FakeListenSock([conn, OSError()])
    lst = listener(sock=sock)
    held = [lst._slots.acquire(blocking=False) for _ in range(L.MAX_CONNECTIONS)]
    assert held == [True] * L.MAX_CONNECTIONS
    lst._accept()
    assert 'close' in conn.log and 'getsockname' not in conn.log
    assert sock.calls == 2


def test_a_failed_thread_start_releases_the_slot_and_closes_the_connection(monkeypatch):
    # broker_listener.py:124-128: a RuntimeError from Thread.start frees its slot, so all
    # eight slots remain available afterwards
    class NoThread:
        def __init__(self, **_kw):
            pass

        def start(self):
            raise RuntimeError("can't start new thread")

    monkeypatch.setattr(L.threading, 'Thread', NoThread)
    conn = FakeConn()
    lst = listener(sock=FakeListenSock([conn, OSError()]))
    lst._accept()
    assert 'close' in conn.log
    after = [lst._slots.acquire(blocking=False) for _ in range(L.MAX_CONNECTIONS + 1)]
    assert after == [True] * L.MAX_CONNECTIONS + [False]


def test_accept_timeout_continues_and_a_closed_listener_ends_the_loop():
    # broker_listener.py:117-120: TimeoutError goes round again; OSError returns
    sock = FakeListenSock([TimeoutError(), OSError()])
    listener(sock=sock)._accept()
    assert sock.calls == 2


@pytest.mark.parametrize('origin, identity, why', [
    (OriginClass.USER, None, 'origin_user'),
    (OriginClass.VERIFIER, 'verifier.v1', 'origin_verifier'),
    (OriginClass.UNDETERMINED, None, 'origin_undetermined'),
])
def test_admit_refuses_each_non_execution_origin_by_name(origin, identity, why):
    # broker_listener.py:173-174
    assert listener()._admit(ctx(), ev(origin, identity)) == (None, why)


def test_admit_refuses_a_direct_loopback_peer_on_another_listener_port():
    # broker_listener.py:175-176: the connection reached a different listener's port
    assert listener()._admit(ctx(local_port=PORT + 1), ev()) == (None, 'not_this_listener')


@pytest.mark.parametrize('principal', [lambda ev: None, lambda ev: '', lambda ev: 7])
def test_admit_refuses_a_missing_or_empty_principal(principal):
    # broker_listener.py:178-179: principal_of must give a non-empty str
    assert listener(principal=principal)._admit(ctx(), ev()) == (None, 'no_principal')


def test_admit_serves_an_attested_execution_with_its_principal():
    assert listener(principal=lambda ev: 'archeus.x')._admit(ctx(), ev()) == \
        ('archeus.x', None)


def test_refused_audits_accept_reason_and_a_closed_listener_attests_nothing():
    # broker_listener.py:190-194 and 137-140
    lst = listener()
    lst._refused('origin_user')
    assert lst._transport.broker.audit == [{
        'execution_id': 'e1', 'model': 'claude-x', 'endpoint': 'accept:origin_user',
        'status': 403, 'bytes_in': 0, 'bytes_out': 0, 'duration_ms': 0}]

    backend, conn = Backend(), FakeConn()
    closed = listener(backend=backend)
    closed._closed = True
    closed.handle(conn)
    assert 'close' in conn.log and backend.attested == []
    assert closed._transport.broker.audit == []
