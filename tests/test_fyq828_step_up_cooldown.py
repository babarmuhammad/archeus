"""fyq828 (A-PIN-1206e): a step-up lockout lifts after a wait that doubles on each
repeat lockout of the same device, and every lockout is written to the audit log.

The clock is injected, so nothing sleeps. The route tests call the real
`_step_up_failed` and `_with_step_up`; only the revoke and record writes are fakes.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes
from archeus.core.application import authorization, commands, errors
from archeus.core.domain import guards

PIN = '482913'
LIMIT = auth.StepUpFailures.LIMIT


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


def _trip(su, device='dvc_u'):
    return [su.failed(device) for _ in range(LIMIT)]


def test_the_fifth_wrong_proof_locks_and_the_lock_lifts_after_15_minutes():
    clock = Clock()
    su = auth.StepUpFailures(clock=clock)
    assert _trip(su) == [False] * (LIMIT - 1) + [True]
    assert su.begin('dvc_u') is False
    clock.advance(899)
    assert su.begin('dvc_u') is False
    clock.advance(1)
    assert su.begin('dvc_u') is True
    su.end('dvc_u')
    assert su.locked('dvc_u') is False


def test_a_repeat_lockout_of_the_same_device_waits_twice_as_long():
    clock = Clock()
    su = auth.StepUpFailures(clock=clock)
    _trip(su)
    clock.advance(900)
    assert su.begin('dvc_u') is True
    su.end('dvc_u')
    assert _trip(su) == [False] * (LIMIT - 1) + [True]
    assert su.lock_of('dvc_u') == (1800.0, 1800)
    clock.advance(1799)
    assert su.begin('dvc_u') is False
    clock.advance(1)
    assert su.begin('dvc_u') is True


def test_the_wait_doubles_again_on_a_third_lockout_and_repeats_are_counted_per_device():
    clock = Clock()
    su = auth.StepUpFailures(clock=clock)
    for expected in (900.0, 1800.0, 3600.0):
        _trip(su)
        assert su.lock_of('dvc_u')[0] == expected
        clock.advance(expected)
    _trip(su, 'dvc_other')
    assert su.lock_of('dvc_other') == (900.0, 900)


def test_a_correct_proof_before_the_wait_still_resets_the_count():
    clock = Clock()
    su = auth.StepUpFailures(clock=clock)
    assert [su.failed('dvc_u') for _ in range(LIMIT - 1)] == [False] * (LIMIT - 1)
    su.reset('dvc_u')
    assert su.begin('dvc_u') is True
    su.end('dvc_u')
    assert _trip(su) == [False] * (LIMIT - 1) + [True]


def test_a_correct_proof_during_a_lockout_clears_it():
    clock = Clock()
    su = auth.StepUpFailures(clock=clock)
    _trip(su)
    su.reset('dvc_u')
    assert su.begin('dvc_u') is True


class _Req:
    def __init__(self, su):
        self.principal = {'principal_id': 'prn_u', 'device_id': 'dvc_u',
                          'origin': 'paired', 'paired': True}
        self.api = SimpleNamespace(step_up=su, db=None,
                                   sse=SimpleNamespace(close_device=lambda d: None))
        self.proven = False
        self.runs = []

    def run(self, fn, kwargs, keyed=True):
        self.runs.append((fn, kwargs, keyed))
        return {'seq': 1} if fn is commands.record_step_up_lockout else None


def _guard_failed():
    return errors.GuardFailed('user_device', 'ARMED', 'ARMED', 'approve',
                              guards.GuardResult('step_up', False, 'the step-up proof is wrong'))


def _runs(req, fn):
    return [kw for f, kw, _ in req.runs if f is fn]


@pytest.mark.xfail(strict=True, reason='A-PIN-1206e (fyq989): a fifth wrong PIN locks the step-up proofs for a wait and no longer revokes the device; this pin asserts the permanent revocation')
def test_the_fifth_wrong_proof_still_revokes_the_client():
    req = _Req(auth.StepUpFailures(clock=Clock()))
    for _ in range(LIMIT - 1):
        routes._step_up_failed(req)
    assert _runs(req, commands.revoke_device) == []
    routes._step_up_failed(req)
    assert _runs(req, commands.revoke_device) == [
        {'device_id': 'dvc_u', 'reason': 'step_up_failures'}]


def test_each_lockout_writes_one_audit_record_naming_device_attempts_wait_and_end():
    clock = Clock()
    req = _Req(auth.StepUpFailures(clock=clock))
    before = datetime.now(timezone.utc)
    for _ in range(LIMIT):
        routes._step_up_failed(req)
    (record,) = _runs(req, commands.record_step_up_lockout)
    assert set(record) == {'device_id', 'attempts', 'wait_s', 'ends_at'}
    assert (record['device_id'], record['attempts'], record['wait_s']) == ('dvc_u', LIMIT, 900.0)
    ends = datetime.fromisoformat(record['ends_at'].replace('Z', '+00:00'))
    assert abs((ends - (before + timedelta(seconds=900))).total_seconds()) < 5

    clock.advance(900)
    for _ in range(LIMIT):
        routes._step_up_failed(req)
    second = _runs(req, commands.record_step_up_lockout)[1]
    assert (second['attempts'], second['wait_s']) == (LIMIT, 1800.0)


def test_the_audit_record_never_carries_the_pin(monkeypatch):
    monkeypatch.setattr(authorization, 'pin_verdict', lambda db, actor, proof: False)
    monkeypatch.setattr(routes, '_device', lambda req: None)
    req = _Req(auth.StepUpFailures(clock=Clock()))

    def call(verdict):
        raise _guard_failed()

    for _ in range(LIMIT):
        with pytest.raises(errors.GuardFailed):
            routes._with_step_up(req, PIN, call)
    assert PIN not in repr(req.runs)
    assert [f for f, _, _ in req.runs].count(commands.record_step_up_lockout) == 1


def test_a_guess_during_the_lockout_is_refused_with_the_seconds_left_of_the_wait():
    clock = Clock()
    req = _Req(auth.StepUpFailures(clock=clock))
    for _ in range(LIMIT):
        routes._step_up_failed(req)
    clock.advance(600)
    with pytest.raises(routes.Refused) as got:
        routes._with_step_up(req, PIN, lambda verdict: pytest.fail('a guess was admitted'))
    assert (got.value.status, got.value.code) == (429, 'step_up_locked')
    assert got.value.headers == {'Retry-After': '300'}


@pytest.mark.xfail(strict=True, reason='A-PIN-1206e (fyq989): a fifth wrong PIN locks the step-up proofs for a wait and no longer revokes the device; this pin asserts the permanent revocation')
def test_a_correct_proof_that_resets_while_the_revoke_runs_skips_the_lockout_record():
    su = auth.StepUpFailures(clock=Clock())
    req = _Req(su)
    for _ in range(LIMIT - 1):
        routes._step_up_failed(req)
    run = req.run

    def run_and_reset(fn, kwargs, keyed=True):
        out = run(fn, kwargs, keyed)
        if fn is commands.revoke_device:
            su.reset('dvc_u')          # the in-flight correct proof lands before lock_of
        return out
    req.run = run_and_reset
    routes._step_up_failed(req)
    assert _runs(req, commands.revoke_device) == [{'device_id': 'dvc_u', 'reason': 'step_up_failures'}]
    assert _runs(req, commands.record_step_up_lockout) == []
