"""fyq989 (A-PIN-1206e): five wrong step-up PINs lock the proofs out for a wait; the
device and its token are not revoked, and the lockout commits with its audit row.

The principal is built through the real server.Api.authenticate and queries.credential;
the device row, the token row, the PIN check and the writer are doubles. A revoke run
through the fake writer changes what authenticate sees, so a revoked device is caught.
"""
import threading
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
                   'device_id': world.device.id,
                   'scopes': '["approve","control"]', 'expires_at': auth.iso_in(3600),
                   'revoked_at': world.token_revoked_at}
            return SimpleNamespace(fetchone=lambda: row)

    monkeypatch.setattr(rows, 'where', lambda conn, cls, **kw: [SimpleNamespace(entity=world.device)])
    monkeypatch.setattr(rows, 'get', lambda conn, cls, entity_id: SimpleNamespace(entity=world.device))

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


class _Shared:
    """One audit writer for several devices: refuses the rows of `refuse`, and holds
    the write of `hold` until `release` is set (`entered` says it has started)."""

    def __init__(self, refuse=(), hold=None):
        self.refuse, self.hold = set(refuse), hold
        self.entered, self.release = threading.Event(), threading.Event()
        self.written = []


class _Dev(_Req):
    def __init__(self, su, device, shared):
        super().__init__(su, _World(), device=device,
                         writer={'fail': 0, 'attempts': 0, 'written': shared.written})
        self.shared = shared

    def run(self, fn, kwargs, keyed=True):
        if fn is commands.record_step_up_lockout:
            if kwargs['device_id'] == self.shared.hold:
                self.shared.entered.set()
                self.shared.release.wait(5)
            if kwargs['device_id'] in self.shared.refuse:
                self.writer['attempts'] += 1
                raise RuntimeError('writer refused')
        return super().run(fn, kwargs, keyed)


def test_a_row_the_writer_refuses_does_not_lock_out_another_device(monkeypatch):
    shared = _Shared(refuse={'dvc_u'})
    su = auth.StepUpFailures(clock=Clock())
    a = _Dev(su, 'dvc_u', shared)
    assert [_guess(a) for _ in range(LIMIT)] == ['wrong'] * LIMIT
    assert _guess(_Dev(su, 'dvc_v', shared)) == 'wrong'


def test_a_slow_audit_write_does_not_hold_up_another_device(monkeypatch):
    shared = _Shared(hold='dvc_u')
    su = auth.StepUpFailures(clock=Clock())
    a, b = _Dev(su, 'dvc_u', shared), _Dev(su, 'dvc_v', shared)
    t = threading.Thread(target=lambda: [_guess(a) for _ in range(LIMIT)], daemon=True)
    t.start()
    try:
        assert shared.entered.wait(5)
        other = threading.Thread(target=routes._lockout_audit_owed, args=(b,), daemon=True)
        other.start()
        other.join(2)
        assert not other.is_alive(), 'another device waited for the audit write'
    finally:
        shared.release.set()
        t.join(5)


def test_a_device_whose_audit_row_is_being_written_stays_refused(monkeypatch):
    shared = _Shared(hold='dvc_u')
    su = auth.StepUpFailures(clock=Clock())
    a = _Dev(su, 'dvc_u', shared)
    t = threading.Thread(target=lambda: [_guess(a) for _ in range(LIMIT)], daemon=True)
    t.start()
    try:
        assert shared.entered.wait(5)
        got = []
        other = threading.Thread(target=lambda: got.append(routes._lockout_audit_owed(a)), daemon=True)
        other.start()
        other.join(2)
        assert got == [False], 'a second request got past the lock while its row was being written'
    finally:
        shared.release.set()
        t.join(5)


def test_a_refused_row_does_not_keep_the_rows_behind_it_unwritten(monkeypatch):
    shared = _Shared(refuse={'dvc_u'})
    su = auth.StepUpFailures(clock=Clock())
    a, b = _Dev(su, 'dvc_u', shared), _Dev(su, 'dvc_v', shared)
    for _ in range(LIMIT):
        routes._step_up_failed(a)
    for _ in range(LIMIT):
        routes._step_up_failed(b)
    assert [kw['device_id'] for kw in shared.written] == ['dvc_v']


class _PauseOnSecondEntry:
    """Stands in for _owed_lock: the `target` thread stops on its second acquire, so the
    test can run another request between its claim and its finally."""

    def __init__(self, real):
        self.real, self.target, self.count = real, None, 0
        self.paused, self.resume = threading.Event(), threading.Event()

    def __enter__(self):
        if threading.current_thread() is self.target:
            self.count += 1
            if self.count == 2:
                self.paused.set()
                self.resume.wait(5)
        self.real.acquire()

    def __exit__(self, *exc):
        self.real.release()


def test_a_claim_less_request_that_outlives_a_claim_does_not_drop_the_live_writing_entry(monkeypatch):
    su = auth.StepUpFailures(clock=Clock())
    first, second = _Shared(hold='dvc_y'), _Shared(hold='dvc_z', refuse={'dvc_z'})
    pause = _PauseOnSecondEntry(threading.Lock())
    monkeypatch.setattr(routes, '_owed_lock', pause)
    monkeypatch.setitem(routes._owed_audit, id(su), (su, [{'device_id': 'dvc_y'}]))
    claimer = threading.Thread(target=routes._lockout_audit_owed, args=(_Dev(su, 'dvc_y', first),), daemon=True)
    claimer.start()
    try:
        assert first.entered.wait(5)
        stale = threading.Thread(target=routes._lockout_audit_owed, args=(_Dev(su, 'dvc_q', first),),
                                 daemon=True)
        pause.target = stale
        stale.start()
        assert pause.paused.wait(5)
        first.release.set()
        claimer.join(5)
        monkeypatch.setitem(routes._owed_audit, id(su), (su, [{'device_id': 'dvc_z'}]))
        writer = threading.Thread(target=routes._lockout_audit_owed, args=(_Dev(su, 'dvc_z', second),),
                                  daemon=True)
        writer.start()
        assert second.entered.wait(5)
        pause.resume.set()
        stale.join(5)
        assert routes._lockout_audit_owed(_Dev(su, 'dvc_z', second)) is False, \
            'device with a row being written got past the lock after a stale request finished'
        second.release.set()
        writer.join(5)
        assert [row['device_id'] for row in routes._owed_audit[id(su)][1]] == ['dvc_z']
    finally:
        first.release.set()
        second.release.set()
        pause.resume.set()


def test_a_lockout_cleared_before_it_is_read_still_owes_its_audit_row(monkeypatch):
    """fyq1112 (item 3): a correct proof can reset the count between failed() and lock_of();
    the lockout still happened, so its row is owed all the same."""
    clock, world = Clock(), _World()
    su = auth.StepUpFailures(clock=clock)
    req = _Req(su, world)
    for _ in range(LIMIT - 1):
        _guess(req)
    monkeypatch.setattr(su, 'lock_of', lambda device: None)
    assert _guess(req) == 'wrong'
    assert [kw['device_id'] for kw in req.calls(commands.record_step_up_lockout)] == ['dvc_u']
    assert req.written[0]['attempts'] == LIMIT
