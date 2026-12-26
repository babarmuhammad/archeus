"""archeus/node/broker_listener.py (the per-grant loopback listener: bind refusal, cancel,
the read deadline, the first-bytes gate, and the accept-time refusals), archeus/node/
origin_windows.py (the backend's non-native decisions) and the non-native parts of
archeus/node/origin_native.py (the owner lookup, the ancestor walk and the process read).
Sockets, the process table, the TCP table and the clock are fakes; no socket is opened and
no Windows call is made. A strict xfail marks a real defect."""

import io
from collections import deque
from types import SimpleNamespace

import pytest

from archeus.api import origin
from archeus.api.origin import ConnectionContext, OriginClass, OriginEvidence, PathClass
from archeus.node import broker as B
from archeus.node import broker_listener as bl
from archeus.node import broker_bridge as wire
from archeus.node import origin_native, origin_windows
from archeus.node.attest import PeerOwner, ProcessBinding


class FakeConn:
    def __init__(self, local=('127.0.0.1', 5000), peer=('127.0.0.1', 1234), data=b''):
        self.local, self.peer = local, peer
        self.timeouts, self.closed, self.shut = [], False, False
        self.data = io.BytesIO(data)

    def settimeout(self, t):
        self.timeouts.append(t)

    def getsockname(self):
        return self.local

    def getpeername(self):
        return self.peer

    def makefile(self, mode, buffering=None):
        return self.data

    def recv(self, size):
        return b''

    def sendall(self, data):
        pass

    def shutdown(self, how):
        self.shut = True

    def close(self):
        self.closed = True


class FakeListenSock:
    def __init__(self, address=('127.0.0.1', 5000), bind_error=None):
        self.address, self.bind_error, self.closed = address, bind_error, False

    def getsockname(self):
        return self.address

    def shutdown(self, how):
        pass

    def close(self):
        self.closed = True


def _binding(**over):
    base = dict(remote_port=1234, pid=7, creation_time=100, accepted_at=1.0,
                core_job_at_accept=False)
    base.update(over)
    return ProcessBinding(**base)


# ── broker_listener: the transport and its listeners ──


def test_a_listener_bound_to_a_non_loopback_address_is_refused_and_its_socket_closed():
    sock = FakeListenSock(address=('10.0.0.5', 5000))
    transport = bl.LoopbackTransport(backend_of=lambda port: None, principal_of=lambda e: None,
                                     bind=lambda: sock)
    with pytest.raises(B.BrokerUnavailable, match='not on a loopback'):
        transport.create('name', 'principal')
    assert sock.closed


def test_a_loopback_listener_is_returned_on_its_bound_port():
    sock = FakeListenSock(address=('127.0.0.1', 5123))
    transport = bl.LoopbackTransport(backend_of=lambda port: None, principal_of=lambda e: None,
                                     bind=lambda: sock)
    endpoint = transport.create('name', 'principal')
    assert endpoint.port == 5123 and not sock.closed


def test_a_cancelled_transport_refuses_a_new_listener_and_closes_the_one_it_bound():
    sock = FakeListenSock()
    transport = bl.LoopbackTransport(backend_of=lambda port: None, principal_of=lambda e: None,
                                     bind=lambda: sock)
    transport.cancel()
    with pytest.raises(B.BrokerClosed):
        transport.create('name', 'principal')
    assert sock.closed


def test_closing_a_listener_twice_is_harmless_and_releases_its_socket():
    sock = FakeListenSock()
    transport = bl.LoopbackTransport(backend_of=lambda port: None, principal_of=lambda e: None,
                                     bind=lambda: sock)
    endpoint = transport.create('name', 'principal')
    transport.close(endpoint)
    transport.close(endpoint)
    assert sock.closed


def test_a_raw_read_past_the_request_deadline_is_refused_with_408():
    conn = FakeConn()
    raw = bl._Raw(conn, io.BytesIO(b'abc'), clock=lambda: 10.0, end=5.0)
    with pytest.raises(B.Refused) as err:
        raw.readinto(bytearray(3))
    assert err.value.status == 408


def test_a_raw_read_gives_the_socket_back_its_idle_timeout_after_each_read():
    conn = FakeConn()
    raw = bl._Raw(conn, io.BytesIO(b'abc'), clock=lambda: 0.0, end=100.0)
    assert raw.readinto(bytearray(3)) == 3
    assert conn.timeouts[-1] == wire.IDLE_S


def test_the_first_bytes_of_a_request_run_the_liveness_check_once_and_an_empty_read_does_not():
    calls = []
    gate = bl._Gate(io.BytesIO(b'hello'), lambda: calls.append(1))
    assert gate.read(0) == b'' and calls == []
    assert gate.read(2) == b'he'
    assert gate.read(2) == b'll'
    assert calls == [1]


def test_a_liveness_check_that_refuses_stops_the_read_before_any_byte_is_returned():
    def refuse():
        raise B.Refused(403, 'the peer is no longer the process attested at accept')
    gate = bl._Gate(io.BytesIO(b'hello'), refuse)
    with pytest.raises(B.Refused):
        gate.readline(5)


# ── broker_listener: refusals at accept, before any request byte is read ──


class _Backend:
    def __init__(self, evidence):
        self.evidence, self.attested, self.released = evidence, [], []

    def attest(self, ctx):
        self.attested.append(ctx)
        return self.evidence(ctx)

    def release(self, ctx, evidence):
        self.released.append(ctx)

    def valid(self, ctx, evidence):
        return False


def _listener(backend, *, principal=lambda e: 'principal-1', port=5000):
    transport = SimpleNamespace(broker=SimpleNamespace(audit=deque()))
    lst = bl._Listener(FakeListenSock(('127.0.0.1', port)), port, backend, principal, transport)
    lst.binding = SimpleNamespace(execution_id='exe_1', model='m1')
    return lst


def _evidence(origin_kind, **over):
    def make(ctx):
        base = dict(origin=origin_kind, path=PathClass.DIRECT_LOCAL,
                    identity='process:7:100', process_binding=_binding(),
                    accept_generation=ctx.accept_generation, reason='attested')
        base.update(over)
        return OriginEvidence(**base)
    return make


def test_a_closed_listener_closes_a_new_connection_without_asking_the_backend():
    backend = _Backend(_evidence(OriginClass.EXECUTION))
    lst = _listener(backend)
    lst.close()
    conn = FakeConn()
    lst.handle(conn)
    assert backend.attested == [] and conn.closed


@pytest.mark.parametrize('kind,why', [
    (OriginClass.USER, 'origin_user'),
    (OriginClass.VERIFIER, 'origin_verifier'),
], ids=['user', 'verifier'])
def test_a_peer_that_is_not_an_execution_is_refused_and_audited_as_its_origin(kind, why):
    backend = _Backend(_evidence(kind))
    lst = _listener(backend)
    lst.handle(FakeConn())
    assert lst.binding is not None and lst._transport.broker.audit[-1]['endpoint'] == \
        'accept:' + why
    assert backend.released


def test_an_execution_that_came_in_on_another_listener_port_is_refused():
    backend = _Backend(_evidence(OriginClass.EXECUTION))
    lst = _listener(backend, port=5000)
    lst.handle(FakeConn(local=('127.0.0.1', 6000)))
    assert lst._transport.broker.audit[-1]['endpoint'] == 'accept:not_this_listener'


def test_an_execution_whose_principal_cannot_be_named_is_refused():
    backend = _Backend(_evidence(OriginClass.EXECUTION))
    lst = _listener(backend, principal=lambda e: None)
    lst.handle(FakeConn())
    assert lst._transport.broker.audit[-1]['endpoint'] == 'accept:no_principal'


def test_evidence_with_a_reason_that_is_not_a_plain_code_is_refused_as_invalid():
    backend = _Backend(_evidence(OriginClass.EXECUTION, reason='Not A Code'))
    lst = _listener(backend)
    lst.handle(FakeConn())
    assert lst._transport.broker.audit[-1]['endpoint'] == 'accept:invalid_evidence'


# ── origin_windows: the backend's own decisions, with the readers faked ──


def _ctx(remote=('127.0.0.1', 2222)):
    return ConnectionContext(socket=None, local_endpoint=('127.0.0.1', 5000),
                             remote_endpoint=remote, accept_generation='g' * 32)


def test_a_backend_without_readers_attests_nothing_and_validates_nothing():
    backend = origin_windows.WindowsOriginBackend(readers=None)
    ev = backend.attest(_ctx())
    assert ev.process_binding is None
    assert backend.valid(_ctx(), ev) is False


def _readers(no_owner=True):
    return SimpleNamespace(
        attest_kwargs=lambda port: dict(remote_port=port,
                                        resolve_owner=lambda p: PeerOwner(pid=None),
                                        read_process=lambda pid: None, clock=lambda: 1.0),
        recheck_kwargs=lambda: dict(read_process=lambda pid: None, clock=lambda: 1.0),
        reattest=False)


def test_an_unowned_peer_is_refused_with_the_attestor_reason_and_no_binding():
    backend = origin_windows.WindowsOriginBackend(readers=_readers())
    ev = backend.attest(_ctx())
    assert ev.process_binding is None and ev.reason == 'no_owner'


def test_a_binding_held_for_another_port_never_validates_on_this_connection():
    backend = origin_windows.WindowsOriginBackend(readers=_readers())
    ev = OriginEvidence(origin=OriginClass.EXECUTION, path=PathClass.UNAPPROVED,
                        identity='process:7:100', process_binding=_binding(remote_port=1111),
                        accept_generation='g' * 32, reason='attested')
    assert backend.valid(_ctx(remote=('127.0.0.1', 2222)), ev) is False


def test_releasing_a_connection_forgets_its_rebinding_state():
    backend = origin_windows.WindowsOriginBackend(readers=_readers())
    backend._rebound['g' * 32] = (_binding(), _binding(), 1.0)
    backend.release(_ctx(), None)
    assert 'g' * 32 not in backend._rebound


# ── origin_native: the owner lookup, the ancestor walk and the process read ──


class FakeApi:
    def __init__(self, procs, rows=(), core=10):
        self.procs, self.rows, self.core = procs, list(rows), core

    def snapshot(self):
        return {}

    def process(self, pid, jobs, *, rows=None):
        return self.procs.get(pid)

    def tcp_rows(self):
        return self.rows

    def core_pid(self):
        return self.core

    def core_session(self):
        return 1


def _proc(pid, created, parent, name='shell.exe', alive=True, jobs=False, session=1):
    return origin_native.RawProcess(alive=alive, creation_time=created, parent_pid=parent,
                                    name=name, session_id=session, in_jobs=jobs)


def _row(pid, local_port, remote_port=10000, state=origin_native.ESTABLISHED):
    return origin_native.TcpRow(local_addr=origin_native.LOOPBACK, local_port=local_port,
                                remote_addr=origin_native.LOOPBACK, remote_port=remote_port,
                                state=state, pid=pid)


def _readers_native(api, jobs=()):
    return origin_native.native_readers(api, core_port=10000, jobs=lambda: jobs,
                                        clock=lambda: 1.0)


def test_a_port_held_by_two_owners_names_no_owner():
    api = FakeApi({}, rows=[_row(20, 4000), _row(21, 4000)])
    assert _readers_native(api).resolve_owner(4000) == PeerOwner(pid=None)


def test_a_port_held_by_one_owner_names_that_owner_and_an_unknown_one_names_none():
    api = FakeApi({}, rows=[_row(20, 4000), _row(21, 4001, state=99)])
    readers = _readers_native(api)
    assert readers.resolve_owner(4000) == PeerOwner(pid=20)
    assert readers.resolve_owner(9999) == PeerOwner(pid=None)


def test_a_process_that_is_not_in_the_table_reads_as_dead_with_no_identity():
    readers = _readers_native(FakeApi({}))
    info = readers.read_process(77)
    assert info.alive is False and info.creation_time is None


def test_a_chain_of_older_parents_that_reaches_core_is_read_as_a_core_descendant():
    procs = {30: _proc(30, 300, 20), 20: _proc(20, 200, 10, name='wxc-exec.exe'),
             10: _proc(10, 100, 0, name='archeus.exe')}
    api = FakeApi(procs, core=10)
    names, under_core, complete = origin_native._ancestry(api, procs[30], 10, {})
    assert names == ('wxc-exec',) and under_core is True and complete is True


def test_a_parent_that_is_not_older_than_its_child_is_a_recycled_pid_and_proves_nothing():
    procs = {30: _proc(30, 300, 20), 20: _proc(20, 400, 10), 10: _proc(10, 100, 0)}
    names, under_core, complete = origin_native._ancestry(FakeApi(procs, core=10), procs[30], 10, {})
    assert under_core is False and complete is False


def test_a_dead_parent_cuts_the_walk_and_is_never_read_as_outside_core():
    procs = {30: _proc(30, 300, 20), 20: _proc(20, 200, 10, alive=False)}
    names, under_core, complete = origin_native._ancestry(FakeApi(procs, core=10), procs[30], 10, {})
    assert under_core is False and complete is False


def test_a_walk_cut_by_the_depth_cap_is_not_complete(monkeypatch):
    monkeypatch.setattr(origin_native, 'MAX_ANCESTORS', 2)
    procs = {30: _proc(30, 300, 25), 25: _proc(25, 250, 24), 24: _proc(24, 240, 23),
             23: _proc(23, 230, 0)}
    names, under_core, complete = origin_native._ancestry(FakeApi(procs, core=10), procs[30], 10, {})
    assert under_core is False and complete is False


def test_a_process_in_a_core_job_and_in_another_session_is_read_with_both_facts():
    procs = {30: _proc(30, 300, 0, jobs=True, session=2)}
    info = _readers_native(FakeApi(procs), jobs=()).read_process(30)
    assert info.in_core_job is True and info.same_session is False
