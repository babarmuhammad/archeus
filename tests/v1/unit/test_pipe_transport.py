"""The broker's transport over an execution's one pipe (ADR-0054 slice 5b), joined with the real
broker, channel and launch. The pair of handles and every Win32 effect are fakes."""
import contextlib
import json
import logging
import threading

import pytest

from archeus.node import broker as B
from archeus.node import mxc_ledger
from archeus.node import pipe_channel as wire
from archeus.node import pipe_transport as P
from archeus.node.appcontainer_launch import PIPE_VARIABLE
from v1.unit.test_appcontainer_launch import Fake, make as launch_of
from v1.unit.test_broker_gaps import MODEL, UPSTREAM_KEY, Resp, binding, request
from v1.unit.test_pipe_channel import WAIT, Relay

pytestmark = pytest.mark.filterwarnings('error::pytest.PytestUnhandledThreadExceptionWarning')
LIMITS = B.BrokerLimits(max_requests=9)


class Pair:
    """appcontainer_pipe.PipePair with a Relay as the pipe."""

    def __init__(self, name, refuses=False):
        self.name, self.server, self.refuses = name, Relay(), refuses
        self.lent = self.closed = 0

    @contextlib.contextmanager
    def client(self):
        self.lent += 1
        assert self.lent == 1
        yield 77

    def close(self):
        self.closed += 1
        if self.refuses:
            raise OSError('CloseHandle')
        self.server.close()


class Rig:
    def __init__(self, **kw):
        self.pairs, self.refuses = [], False
        kw = {'core_instance': 'core1', 'live': lambda b, d: True,
              'credentials': lambda b: {'x-api-key': UPSTREAM_KEY}, 'upstream_of': lambda a: None,
              'limits': LIMITS, 'resolve': lambda h, p: ['93.184.216.34'],
              'send': lambda *a: Resp(chunks=[b'{"ok":1}']), **kw}
        self.broker, self.transport = P.pipe_broker(open_pair=self.open, **kw)

    def open(self, name):
        self.pairs.append(Pair(name, self.refuses))
        return self.pairs[-1]

    def issue(self, execution_id='e1', **kw):
        token, _, endpoint, address = self.broker.issue(binding(
            execution_id=execution_id, principal='archeus.exec.' + execution_id, limits=LIMITS, **kw))
        return token, endpoint, address


@pytest.fixture
def rig():
    made = []

    def make(**kw):
        made.append(Rig(**kw))
        return made[-1]
    yield make
    for r in made:
        r.broker.close()


def status(answer):
    return answer.split(b'\r\n')[0].split()[1]


def test_a_grant_is_a_pipe_and_its_address_is_the_name(rig):
    r = rig()
    _, endpoint, address = r.issue()
    assert address == r.pairs[0].name and address.startswith('archeus.pv20.broker.core1.e1.')
    assert r.broker.reach('e1') == address and r.transport.pair(address) is r.pairs[0]
    assert not r.pairs[0].closed


def test_the_child_of_a_launch_is_answered_on_the_pipe_it_was_given(rig, tmp_path):
    r = rig()
    token, _, address = r.issue()
    f = Fake()
    launch = launch_of(tmp_path, f, broker=r.broker, pipe=r.transport.pair(address))
    r.transport.serve(address, launch.requester)
    relay = r.pairs[0].server
    launch.start(job='job')
    assert f.created[1][PIPE_VARIABLE] == '77'
    relay.ask(1, request(token=token).read())
    out, how = relay.answer(1)
    assert status(out) == b'200' and out.endswith(b'{"ok":1}') and how == wire.END
    launch.cancel()
    assert r.broker.reach('e1') is None and relay.closed


def test_nobody_is_answered_before_the_process_exists_or_as_another_execution(rig):
    r = rig(send=lambda *a: pytest.fail('the upstream was called'))
    token, _, address = r.issue()

    def nobody():
        raise RuntimeError('no live child holds the pipe')
    r.transport.serve(address, nobody)
    r.pairs[0].server.ask(1, request(token=token).read())
    assert status(r.pairs[0].server.answer(1)[0]) == b'403'
    token, _, address = r.issue('e2')
    r.transport.serve(address, lambda: 'archeus.exec.e1')
    r.pairs[1].server.ask(1, request(token=token).read())
    assert status(r.pairs[1].server.answer(1)[0]) == b'403'
    assert [row['status'] for row in r.broker.audit] == [403, 403]


def test_the_holder_is_asked_again_when_the_first_bytes_arrive(rig):
    r = rig(send=lambda *a: pytest.fail('the upstream was called'))
    token, _, address = r.issue()
    asked, first = [], threading.Event()

    def requester():
        asked.append(1)
        first.set()
        if len(asked) > 1:
            raise RuntimeError('the child has ended')
        return 'archeus.exec.e1'
    r.transport.serve(address, requester)
    relay = r.pairs[0].server
    relay.send(wire.OPEN, 1)
    assert first.wait(WAIT) and len(asked) == 1
    relay.send(wire.DATA, 1, request(token=token).read())
    relay.send(wire.END, 1)
    assert status(relay.answer(1)[0]) == b'403' and len(asked) == 2


def test_a_token_is_good_on_its_own_pipe_only(rig):
    r = rig(send=lambda *a: pytest.fail('the upstream was called'))
    one, _, _ = r.issue()
    _, _, address = r.issue('e2')
    r.transport.serve(address, lambda: 'archeus.exec.e1')       # even for the right principal
    r.pairs[1].server.ask(1, request(token=one).read())
    assert status(r.pairs[1].server.answer(1)[0]) == b'403'


def test_revoking_the_grant_cuts_the_answer_under_way_and_ends_the_pipe(rig):
    going, on = threading.Event(), threading.Event()

    class Slow(Resp):
        def read1(self, n=-1):
            going.set()
            on.wait(WAIT)
            return super().read1(n)
    r = rig(send=lambda *a: Slow(chunks=[b'x', b'y']))
    token, _, address = r.issue()
    r.transport.serve(address, lambda: 'archeus.exec.e1')
    relay = r.pairs[0].server
    relay.ask(1, request(token=token).read())
    assert going.wait(WAIT)
    assert r.broker.revoke('e1') == 1
    on.set()
    assert relay.closed and not any(k == wire.END for k, _, _ in relay.frames)
    for ask in (r.transport.pair, lambda a: r.transport.serve(a, lambda: 'x')):
        with pytest.raises(B.BrokerUnavailable):
            ask(address)


def test_a_pipe_is_served_once(rig):
    r = rig()
    _, _, address = r.issue()
    r.transport.serve(address, lambda: 'archeus.exec.e1')
    with pytest.raises(B.BrokerUnavailable, match='already'):
        r.transport.serve(address, lambda: 'archeus.exec.e1')
    assert not r.pairs[0].closed


def test_nothing_is_read_before_the_pipe_is_served(rig):
    r = rig()
    token, _, address = r.issue()
    relay = r.pairs[0].server
    relay.ask(1, request(token=token).read())
    held = len(relay.inbox)
    assert held and not relay.frames
    r.transport.serve(address, lambda: 'archeus.exec.e1')
    assert status(relay.answer(1)[0]) == b'200'


def test_no_thread_to_serve_ends_the_pipe(rig, monkeypatch):
    r = rig()
    _, _, address = r.issue()

    class NoThread:
        def __init__(self, **kw):
            pass

        def start(self):
            raise RuntimeError("can't start new thread")
    monkeypatch.setattr(P.threading, 'Thread', NoThread)
    with pytest.raises(B.BrokerUnavailable):
        r.transport.serve(address, lambda: 'archeus.exec.e1')
    assert r.pairs[0].closed


def test_a_pipe_that_cannot_be_opened_refuses_the_grant(rig):
    r = rig()

    def refused(name):
        raise ValueError('not a broker pipe name')
    r.transport._open_pair = refused
    with pytest.raises(B.BrokerUnavailable):
        r.issue()
    assert r.broker.reach('e1') is None


def test_a_pipe_without_a_broker_is_no_address():
    t = P.PipeTransport(open_pair=Pair)
    endpoint = t.create('archeus.a', 'archeus.x')
    with pytest.raises(B.BrokerUnavailable):
        t.launch_bridge(endpoint, binding())


def test_cancel_ends_every_pipe_and_a_later_one_at_once(rig):
    r = rig()
    a, c = r.transport.create('archeus.a', 'x'), r.transport.create('archeus.c', 'x')
    r.transport.close(a)
    assert [p.closed for p in r.pairs] == [1, 0]
    r.transport.cancel()
    assert [p.closed for p in r.pairs] == [1, 1]
    with pytest.raises(B.BrokerClosed):
        r.transport.create('archeus.late', 'x')
    assert r.pairs[2].closed == 1
    r.transport.close(c)


def test_an_answer_the_upstream_breaks_off_is_cut(rig):
    class Breaks(Resp):
        def read1(self, n):
            if not self._c:
                raise ConnectionResetError
            return super().read1(n)
    r = rig(send=lambda *a: Breaks(chunks=[b'half']))
    token, _, address = r.issue()
    r.transport.serve(address, lambda: 'archeus.exec.e1')
    r.pairs[0].server.ask(1, request(token=token).read())
    out, how = r.pairs[0].server.answer(1)
    assert out.endswith(b'half') and how == wire.RESET


def test_a_pipe_whose_grant_is_not_made_yet_is_not_given_out(rig):
    r = rig()
    r.transport.create('archeus.a', 'x')
    with pytest.raises(B.BrokerUnavailable):
        r.transport.pair('archeus.a')


def test_a_pair_that_will_not_close_still_stops_answering(rig):
    r = rig()
    r.refuses = True
    _, _, address = r.issue()
    r.transport.serve(address, lambda: 'archeus.exec.e1')
    r.broker.revoke('e1')
    assert r.pairs[0].server.closed


def test_the_launch_is_no_clean_end_when_the_broker_met_the_refusal_first(rig, tmp_path):
    r, f = rig(), Fake()
    r.refuses = True
    _, _, address = r.issue()
    launch = launch_of(tmp_path, f, broker=r.broker, pipe=r.transport.pair(address))
    r.transport.serve(address, launch.requester)
    launch.start(job='job')
    launch.cancel()
    assert launch.end_state['state'] == mxc_ledger.DEAD_UNVERIFIED and f.profiles


def test_a_request_as_long_as_the_grant_allows_and_two_at_once_get_through(rig):
    both = threading.Barrier(2, timeout=WAIT)

    def send(*a):
        both.wait()                 # neither is answered before the other arrived
        return Resp(chunks=[b'ok'])
    limits = B.BrokerLimits(max_requests=9, max_body=3000)
    r = rig(send=send)
    token, _, _, address = r.broker.issue(binding(
        execution_id='e1', principal='archeus.exec.e1', limits=limits))
    r.transport.serve(address, lambda: 'archeus.exec.e1')
    body = json.dumps({'model': MODEL, 'pad': ''}).encode()
    body = body[:-2] + b'x' * (3000 - len(body)) + body[-2:]
    relay = r.pairs[0].server
    for sid in (1, 2):
        relay.ask(sid, request(token=token, body=body).read())
    assert [status(relay.answer(sid)[0]) for sid in (1, 2)] == [b'200', b'200']


def test_a_pipe_that_will_not_close_does_not_keep_the_other_grants(rig, caplog):
    r = rig()
    r.refuses = True
    r.issue()
    r.refuses = False
    r.issue('e2')
    with caplog.at_level(logging.WARNING):
        assert r.broker.revoke_all() == 2
    assert all(p.closed for p in r.pairs) and 'could not be closed' in caplog.text
