"""T-1956 probes for `archeus/node/broker_listener.py`, `archeus/node/mxc_watchdog_host.py`
and `archeus/node/origin_windows.py`. Fakes only: no pipe, socket, process or container is
created; every Windows seam is a monkeypatched or injected fake and every path is tmp_path.

Pinned elsewhere and not repeated: valid() accepting the attested binding before any
re-attestation (test_gaps18_node_origin_windows_e.py, test_pins_node_origin_windows.py);
listener accept, slot and cancel behaviour (test_gaps2/15/21/5 broker listener tests).

Strict xfails:
  - broker_listener.py: a non-finite clock disables the read deadline
  - mxc_watchdog_host.py: a registration written just before Core dies is not drained
  - origin_windows.py: a string clock answer is coerced by float() instead of refused
"""

import pytest

from archeus.api import origin
from archeus.node import attest as _attest
from archeus.node import broker as B
from archeus.node import broker_listener as bl
from archeus.node import mxc_ledger, mxc_watchdog, mxc_watchdog_host as host_mod
from archeus.node import origin_windows as ow

LOOP = ('127.0.0.1', 0)


class FakeSock:
    def __init__(self, name=('127.0.0.1', 4000)):
        self.name, self.closed, self.timeouts = name, False, []

    def getsockname(self):
        return self.name

    def settimeout(self, value):
        self.timeouts.append(value)

    def shutdown(self, how):
        return None

    def close(self):
        self.closed = True


def _transport(sock):
    return bl.LoopbackTransport(backend_of=lambda port: None, principal_of=lambda ev: None,
                                bind=lambda: sock)


def test_bind_loopback_failure_closes_the_socket_and_re_raises(monkeypatch):
    made = []

    class Sock(FakeSock):
        def __init__(self):
            super().__init__()
            made.append(self)

        def bind(self, address):
            raise OSError('address in use')

        def listen(self, n):
            raise AssertionError('listen after a failed bind')

    monkeypatch.setattr(bl.socket, 'socket', Sock)
    with pytest.raises(OSError):
        bl.bind_loopback()
    assert len(made) == 1 and made[0].closed


def test_bind_loopback_binds_loopback_port_zero_with_the_poll_timeout(monkeypatch):
    seen = {}

    class Sock(FakeSock):
        def bind(self, address):
            seen['bind'] = address

        def listen(self, n):
            seen['listen'] = n

    monkeypatch.setattr(bl.socket, 'socket', Sock)
    sock = bl.bind_loopback()
    assert seen == {'bind': LOOP, 'listen': bl.MAX_CONNECTIONS}
    assert sock.timeouts == [bl.POLL_S]


def test_create_on_a_loopback_address_returns_a_listener_on_that_port():
    sock = FakeSock(('127.0.0.1', 4321))
    endpoint = _transport(sock).create('exec-a', 'principal')
    assert endpoint.port == 4321 and endpoint.sock is sock
    assert not sock.closed


@pytest.mark.parametrize('address', [('0.0.0.0', 4000), ('10.0.0.5', 4000), ('::', 4000)])
def test_create_refuses_a_listener_not_bound_to_loopback_and_closes_it(address):
    sock = FakeSock(address)
    with pytest.raises(B.BrokerUnavailable):
        _transport(sock).create('exec-a', 'principal')
    assert sock.closed


def test_create_after_cancel_closes_the_new_socket_and_refuses():
    sock = FakeSock()
    transport = _transport(sock)
    transport.cancel()
    with pytest.raises(B.BrokerClosed):
        transport.create('exec-a', 'principal')
    assert sock.closed


def test_cancel_closes_every_socket_the_transport_bound():
    socks = [FakeSock(('127.0.0.1', 4000 + i)) for i in range(2)]
    queue = list(socks)
    transport = bl.LoopbackTransport(backend_of=lambda port: None,
                                     principal_of=lambda ev: None,
                                     bind=lambda: queue.pop(0))
    transport.create('a', 'p')
    transport.create('b', 'p')
    transport.cancel()
    assert all(sock.closed for sock in socks)


def test_raw_refuses_once_the_deadline_has_passed_without_touching_the_peer():
    class Conn(FakeSock):
        pass

    class File:
        def readinto(self, b):
            raise AssertionError('read after the deadline')

    raw = bl._Raw(Conn(), File(), clock=lambda: 200.0, end=100.0)
    with pytest.raises(B.Refused) as err:
        raw.readinto(bytearray(1))
    assert err.value.status == 408


def test_raw_bounds_each_receive_by_what_is_left_and_restores_the_idle_timeout():
    conn = FakeSock()
    left_at_read = []

    class File:
        def readinto(self, b):
            left_at_read.append(conn.timeouts[-1])
            b[0] = 65
            return 1

    raw = bl._Raw(conn, File(), clock=lambda: 90.0, end=95.0)
    assert raw.readinto(bytearray(1)) == 1
    assert left_at_read == [5.0]
    assert conn.timeouts[-1] == bl.wire.IDLE_S


def test_raw_turns_a_socket_timeout_into_a_408():
    class File:
        def readinto(self, b):
            raise TimeoutError()

    raw = bl._Raw(FakeSock(), File(), clock=lambda: 0.0, end=100.0)
    with pytest.raises(B.Refused) as err:
        raw.readinto(bytearray(1))
    assert err.value.status == 408


class _Drip:
    def readinto(self, b):
        b[0] = 65
        return 1


@pytest.mark.parametrize('clock, end', [
    (lambda: 0.0, float('nan')),
    (lambda: float('nan'), 100.0),
    (lambda: 0.0, float('inf')),
])
@pytest.mark.xfail(strict=True, reason=(
    "broker_listener.py:69-70 a non-finite clock makes `left` NaN or inf, so `left <= 0` never "
    "refuses and the 408 deadline never fires for a peer that keeps dripping bytes; "
    "broker.py:260 has the same comparison; attest._finite and the watchdog refuse "
    "non-finite clocks"))
def test_raw_refuses_a_non_finite_clock_instead_of_reading_forever(clock, end):
    raw = bl._Raw(FakeSock(), _Drip(), clock=clock, end=end)
    with pytest.raises(B.Refused) as err:
        for _ in range(200):
            raw.readinto(bytearray(1))
    assert err.value.status == 408


# ── mxc_watchdog_host: registration vs Core death ──

CORE_PID, CORE_CT = 900, 5000
WPID, WCT = 4242, 7000
EXEC = 'exec-a'
REG = {'kind': 'register', 'execution_id': EXEC, 'pid': WPID, 'create_time': WCT}


class HostChannel:
    def __init__(self, pending=()):
        self.pending = list(pending)
        self.status = []

    def read(self):
        out, self.pending = self.pending, []
        return out

    def write_status(self, report):
        self.status.append(report)


@pytest.fixture
def owned(monkeypatch):
    def read_records(journal, name):
        return ([{'op': 'intent'}, {'op': 'ownership', 'pid': WPID, 'create_time': WCT}], False)

    monkeypatch.setattr(mxc_ledger, 'read_records', read_records)


def make_host(channel, identity, calls):
    return host_mod.WatchdogHost(
        channel=channel, clock=lambda: 100.0, deadline_s=30.0, core=(CORE_PID, CORE_CT),
        identity_reader=identity,
        terminate=lambda pid, ct: calls.append(('terminate', pid, ct)) or True,
        engage_sentinel=lambda: calls.append('sentinel') or True,
        journals=lambda: {EXEC: 'journal'})


def test_a_registration_read_before_core_death_is_watched(owned):
    channel = HostChannel([REG])
    host = make_host(channel, lambda pid: None, [])
    host.tick()
    assert host.report()['recorded'] == [EXEC]
    assert host.dog.state is mxc_watchdog.FIRED


@pytest.mark.xfail(strict=True, reason=(
    "mxc_watchdog_host.py:87 and :95-99 the channel is read before Core is checked, and "
    "mxc_watchdog_host.py:67-68 done() ends run() once Core is gone with nothing watched, "
    "so a registration Core wrote just before dying is never drained and its workload is "
    "left unwatched"))
def test_a_registration_written_as_core_dies_is_drained_before_the_host_gives_up(owned):
    channel = HostChannel()

    def identity(pid):
        if pid == CORE_PID:
            channel.pending.append(REG)
        return None

    host = make_host(channel, identity, [])
    host.run(poll_s=0.0, sleep=lambda s: None)
    assert host.report()['recorded'] == [EXEC]


# ── origin_windows ──

PORT = 54321
CORE = ('127.0.0.1', 8731)
BOUND_AT = 1000.0


class Attestor:
    def __init__(self):
        self.result, self.calls = None, 0

    def __call__(self, **kwargs):
        self.calls += 1
        return self.result


class Recheck:
    def __init__(self):
        self.result = None

    def __call__(self, binding, **kwargs):
        return self.result


class Readers:
    def __init__(self, now=BOUND_AT):
        self.now = now

    def clock(self):
        return self.now

    def attest_kwargs(self, port):
        return {'remote_port': port, 'clock': self.clock}

    def recheck_kwargs(self):
        return {'clock': self.clock}

    reattest = True


@pytest.fixture
def scripted(monkeypatch):
    attestor, recheck = Attestor(), Recheck()
    monkeypatch.setattr(_attest, 'attest_peer', attestor)
    monkeypatch.setattr(_attest, 'binding_valid', recheck)
    return attestor, recheck


def _binding(pid=10, creation=5.0):
    return _attest.ProcessBinding(PORT, pid, creation, BOUND_AT, False)


def _connected(scripted, readers):
    attestor, recheck = scripted
    backend = ow.WindowsOriginBackend(readers=readers)
    ctx = origin.ConnectionContext(object(), CORE, ('127.0.0.1', PORT), 'g1')
    attestor.result = _attest.AttestResult(True, _binding(), ())
    return backend, ctx, backend.attest(ctx)


def test_remote_port_is_read_from_an_ipv6_four_tuple_peer():
    ctx = origin.ConnectionContext(object(), CORE, ('::1', 5555, 0, 0), 'g1')
    assert ow._remote_port(ctx) == 5555


def test_a_reattestation_clock_beyond_float_range_is_refused_not_raised(scripted):
    attestor, recheck = scripted
    readers = Readers(now=10 ** 400)
    backend, ctx, ev = _connected(scripted, readers)
    recheck.result = _attest.AttestResult(False, None, (_attest.EXPIRED,))
    assert backend.valid(ctx, ev) is False
    assert attestor.calls == 1


@pytest.mark.xfail(strict=True, reason=(
    "origin_windows.py:75 float() coerces a string clock answer to a number and so lets a "
    "re-attestation proceed; attest._finite refuses every non-int, non-float clock"))
def test_a_string_clock_answer_is_refused_not_coerced(scripted):
    attestor, recheck = scripted
    backend, ctx, ev = _connected(scripted, Readers(now='12'))
    recheck.result = _attest.AttestResult(False, None, (_attest.EXPIRED,))
    assert backend.valid(ctx, ev) is False
    assert attestor.calls == 1
