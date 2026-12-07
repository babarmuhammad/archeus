"""fyq989 (A-PIN-1206e): five wrong step-up PINs lock the proofs out for a wait; the
device and its token are not revoked, and the lockout commits with its audit row.

The principal is built through the real server.Api.authenticate and queries.credential;
the device row, the token row, the PIN check and the writer are doubles. A revoke run
through the fake writer changes what authenticate sees, so a revoked device is caught.
"""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes, server
from archeus.core.application import authorization, commands, errors
from archeus.core.domain import guards
from archeus.infra.db import rows

TOKEN = 'dev_' + 'y' * 40
LIMIT = auth.StepUpFailures.LIMIT


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


class _World:
    """What the fake database holds: the device row and its token."""

    def __init__(self):
        self.device = SimpleNamespace(id='dvc_u', state='ACTIVE', origin='paired', platform='android')
        self.token_revoked_at = None


def _authenticate(world, monkeypatch):
    class Tokens:
        def execute(self, sql, params=()):
            row = {'token_hash': auth.token_hash(TOKEN), 'principal_id': 'prn_u',
                   'scopes': '["approve","control"]', 'expires_at': None,
                   'revoked_at': world.token_revoked_at}
            return SimpleNamespace(fetchone=lambda: row)

    monkeypatch.setattr(rows, 'where', lambda conn, cls, **kw: [SimpleNamespace(entity=world.device)])

    @contextmanager
    def read():
        yield Tokens()

    api = SimpleNamespace(db=SimpleNamespace(read=read))
    return server.Api.authenticate(api, 'Bearer ' + TOKEN)[0]


class _Req:
    """A paired client's request; `run` is the writer. A revoke lands on the world."""

    def __init__(self, su, world, fail_records=0, device='dvc_u', writer=None):
        self.principal = {'principal_id': 'prn_u', 'device_id': device, 'origin': 'paired', 'paired': True}
        self.api = SimpleNamespace(step_up=su, db=None, sse=SimpleNamespace(close_device=lambda d: None))
        self.proven = False
        self.world = world
        self.writer = writer if writer is not None else {'fail': fail_records, 'attempts': 0, 'written': []}
        self.runs = []

    @property
    def written(self):
        return self.writer['written']

    @property
    def record_attempts(self):
        return self.writer['attempts']

    def run(self, fn, kwargs, keyed=True):
        self.runs.append((fn, kwargs))
        if fn is commands.record_step_up_lockout:
            self.writer['attempts'] += 1
            if self.writer['attempts'] <= self.writer['fail']:
                raise RuntimeError('writer busy')
            self.writer['written'].append(kwargs)
            return None
        if fn is commands.revoke_device:
            self.world.device.state = 'REVOKED'
            self.world.token_revoked_at = 'now'
        return None

    def calls(self, fn):
        return [kw for f, kw in self.runs if f is fn]


@pytest.fixture(autouse=True)
def _wrong_pin(monkeypatch):
    monkeypatch.setattr(authorization, 'pin_verdict', lambda db, actor, proof: False)
    monkeypatch.setattr(routes, '_device', lambda req: None)


def _refuse(verdict):
    raise errors.GuardFailed('user_device', 'ARMED', 'ARMED', 'approve',
                             guards.GuardResult('step_up', False, 'the step-up proof is wrong'))


def _guess(req):
    try:
        routes._with_step_up(req, '000000', _refuse)
    except errors.GuardFailed:
        return 'wrong'
    except routes.Refused as e:
        return (e.status, e.code)
    raise AssertionError('a guess was admitted')


def test_the_fifth_wrong_pin_locks_the_proofs_and_does_not_revoke_the_device(monkeypatch):
    clock, world = Clock(), _World()
    req = _Req(auth.StepUpFailures(clock=clock), world)
    assert [_guess(req) for _ in range(LIMIT)] == ['wrong'] * LIMIT
    assert req.calls(commands.revoke_device) == []
    assert _guess(req) == (429, 'step_up_locked')
    assert _authenticate(world, monkeypatch) is not None


def test_the_device_and_its_token_authenticate_again_once_the_wait_has_passed(monkeypatch):
    clock, world = Clock(), _World()
    su = auth.StepUpFailures(clock=clock)
    req = _Req(su, world)
    for _ in range(LIMIT):
        _guess(req)
    clock.advance(899)
    assert _guess(req) == (429, 'step_up_locked')
    assert _authenticate(world, monkeypatch) is not None
    clock.advance(1)
    assert _guess(req) == 'wrong'
    assert _authenticate(world, monkeypatch) is not None


def test_a_repeat_lockout_of_the_same_device_waits_twice_as_long(monkeypatch):
    clock, world = Clock(), _World()
    req = _Req(auth.StepUpFailures(clock=clock), world)
    for _ in range(LIMIT):
        _guess(req)
    clock.advance(900)
    for _ in range(LIMIT):
        _guess(req)
    waits = [kw['wait_s'] for kw in req.calls(commands.record_step_up_lockout)]
    assert waits == [900.0, 1800.0]
    assert req.calls(commands.revoke_device) == []
    clock.advance(1799)
    assert _guess(req) == (429, 'step_up_locked')
    assert _authenticate(world, monkeypatch) is not None


def test_a_failing_audit_write_keeps_the_device_locked(monkeypatch):
    clock, world = Clock(), _World()
    su = auth.StepUpFailures(clock=clock)
    req = _Req(su, world, fail_records=10 ** 9)
    assert [_guess(req) for _ in range(LIMIT)] == ['wrong'] * LIMIT
    assert su.locked('dvc_u'), 'a failing audit write unlocked the device: unlimited guesses'
    assert _guess(req) == (429, 'step_up_locked')
    assert req.written == []
    assert _authenticate(world, monkeypatch) is not None


def test_a_failing_audit_write_is_retried_and_the_row_lands_once_the_writer_works(monkeypatch):
    clock, world = Clock(), _World()
    su = auth.StepUpFailures(clock=clock)
    req = _Req(su, world, fail_records=2)
    assert [_guess(req) for _ in range(LIMIT)] == ['wrong'] * LIMIT
    assert _guess(req) == (429, 'step_up_locked')          # the writer still fails: refused
    assert _guess(req) == (429, 'step_up_locked')          # the writer is back: the row lands
    assert len(req.written) == 1 and req.written[0]['wait_s'] == 900.0
    assert _guess(req) == (429, 'step_up_locked')
    assert len(req.written) == 1, 'the audit row was written more than once'
    clock.advance(900)
    assert _guess(req) == 'wrong'
    assert _authenticate(world, monkeypatch) is not None


def test_rows_of_two_devices_locked_while_the_writer_is_down_are_all_written_in_order(monkeypatch):
    clock, world = Clock(), _World()
    su = auth.StepUpFailures(clock=clock)
    writer = {'fail': 10 ** 9, 'attempts': 0, 'written': []}
    a = _Req(su, world, writer=writer)
    b = _Req(su, world, device='dvc_v', writer=writer)
    for _ in range(LIMIT - 1):
        assert _guess(b) == 'wrong'

    def b_fifth(verdict):
        assert [_guess(a) for _ in range(LIMIT)] == ['wrong'] * LIMIT   # A locks while B's proof is in flight
        _refuse(verdict)

    with pytest.raises(errors.GuardFailed):
        routes._with_step_up(b, '000000', b_fifth)                     # B locks: its row and A's are owed
    assert su.locked('dvc_v') and su.locked('dvc_u')
    assert writer['written'] == []
    writer['fail'] = 0
    assert _guess(a) == (429, 'step_up_locked')                       # the writer is back: both rows land
    assert [kw['device_id'] for kw in writer['written']] == ['dvc_u', 'dvc_v']
    assert _guess(b) == (429, 'step_up_locked')
    assert len(writer['written']) == 2, 'a lockout row was written more than once'


def test_two_requests_writing_the_owed_rows_at_once_write_each_row_once(monkeypatch):
    import threading
    import time
    su = auth.StepUpFailures(clock=Clock())
    writer = {'fail': 0, 'attempts': 0, 'written': []}

    class _SlowWriter(_Req):
        def run(self, fn, kwargs, keyed=True):
            if fn is commands.record_step_up_lockout:
                time.sleep(0.05)
            return super().run(fn, kwargs, keyed)

    a = _SlowWriter(su, _World(), writer=writer)
    b = _SlowWriter(su, _World(), device='dvc_v', writer=writer)
    monkeypatch.setitem(routes._owed_audit, id(su), (su, [{'device_id': 'dvc_u'}, {'device_id': 'dvc_v'}]))
    threads = [threading.Thread(target=routes._lockout_audit_owed, args=(r,)) for r in (a, b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert [kw['device_id'] for kw in writer['written']] == ['dvc_u', 'dvc_v']
    assert id(su) not in routes._owed_audit
