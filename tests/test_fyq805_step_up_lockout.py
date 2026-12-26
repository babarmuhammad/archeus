"""fyq805: a step-up PIN attempt is counted exactly when the guard demands a proof.

The guard (authorization.is_paired) treats a device as paired by its origin or by an
ios/android platform, so a phone registered before P15 with origin 'local' must give a
PIN. The route counted only origin 'paired', so that phone's wrong PINs were never
counted: no lockout, and one PBKDF2 check per guess without limit.

The principal is built through the real server.Api.authenticate and queries.credential;
only the device rows, the token row and the PIN check are doubles.
"""
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes, server
from archeus.core.application import authorization, errors
from archeus.core.domain import guards, ids
from archeus.infra.db import rows

TOKEN = 'dev_' + 'x' * 40
PRN = ids.new_id('principal')
DVC = ids.new_id('device')


class _Tokens:
    def execute(self, sql, params=()):
        row = {'token_hash': auth.token_hash(TOKEN), 'principal_id': PRN, 'device_id': DVC,
               'scopes': '["approve","control"]', 'expires_at': None, 'revoked_at': None}
        return SimpleNamespace(fetchone=lambda: row)


def _principal(monkeypatch, origin, platform):
    device = SimpleNamespace(id=DVC, state='ACTIVE', origin=origin, platform=platform)
    monkeypatch.setattr(rows, 'where', lambda conn, cls, **kw: [SimpleNamespace(entity=device)])
    monkeypatch.setattr(rows, 'get', lambda conn, cls, entity_id: SimpleNamespace(entity=device))

    @contextmanager
    def read():
        yield _Tokens()

    api = SimpleNamespace(db=SimpleNamespace(read=read))
    return server.Api.authenticate(api, 'Bearer ' + TOKEN)[0]


def _wrong_pin():
    return errors.GuardFailed('user_device', 'ARMED', 'ARMED', 'approve',
                              guards.GuardResult('step_up', False, 'the step-up proof is wrong'))


class _Req:
    def __init__(self, principal):
        self.principal = principal
        self.params = {'id': 'apr_1'}
        self.body = {'decision': 'approve', 'action_hash': 'a' * 64, 'step_up': '000000'}
        self.proven = False
        self.runs = []
        self.api = SimpleNamespace(
            step_up=auth.StepUpFailures(),
            db=None,
            authorization=SimpleNamespace(decide=lambda: None),
            sse=SimpleNamespace(close_device=lambda d: None))

    def run(self, fn, kwargs, keyed=True):
        self.runs.append(fn)
        if fn is routes.commands.revoke_device:
            return None
        raise _wrong_pin()


def _attempt(req):
    try:
        routes.decide_approval(req)
    except errors.GuardFailed:
        return 'wrong_pin'
    except routes.Refused as e:
        return e.status
    return 'ok'


@pytest.mark.parametrize('origin,platform,demands_proof', [
    pytest.param('paired', 'desktop', True, marks=pytest.mark.xfail(strict=True, reason='A-PIN-1206e (fyq989): a fifth wrong PIN locks the step-up proofs for a wait and no longer revokes the device; this pin asserts the permanent revocation')),
    pytest.param('local', 'ios', True, marks=pytest.mark.xfail(strict=True, reason='A-PIN-1206e (fyq989): a fifth wrong PIN locks the step-up proofs for a wait and no longer revokes the device; this pin asserts the permanent revocation')),
    pytest.param('local', 'android', True, marks=pytest.mark.xfail(strict=True, reason='A-PIN-1206e (fyq989): a fifth wrong PIN locks the step-up proofs for a wait and no longer revokes the device; this pin asserts the permanent revocation')),
    ('local', 'desktop', False),
])
def test_a_wrong_pin_is_counted_exactly_when_the_guard_demands_a_proof(monkeypatch, origin,
                                                                       platform, demands_proof):
    monkeypatch.setattr(authorization, 'pin_verdict', lambda db, actor, proof: False)
    assert authorization.is_paired(SimpleNamespace(origin=origin, platform=platform)) is demands_proof
    req = _Req(_principal(monkeypatch, origin, platform))

    outcomes = [_attempt(req) for _ in range(auth.StepUpFailures.LIMIT + 1)]

    if demands_proof:
        assert outcomes == ['wrong_pin'] * auth.StepUpFailures.LIMIT + [429], outcomes
        assert routes.commands.revoke_device in req.runs
    else:
        assert outcomes == ['wrong_pin'] * (auth.StepUpFailures.LIMIT + 1), outcomes
        assert routes.commands.revoke_device not in req.runs
