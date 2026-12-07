"""T-1621 · the uncovered probes of archeus/api/routes.py lines 940-1000.

Already asserted elsewhere: the 429 with a lock and a revoke that lands, the revoke fault
that is swallowed on the lock branch and propagated on the failure branch, the counted and
uncounted proof, the reset on a proven request and the GuardFailed that does or does not
name the step-up (tests/v1/integration/test_gaps3_api_routes_e.py:268-395), and the 423 for
a denied decision (tests/v1/unit/test_gaps_api_routes.py:390-405). This file writes the
three gaps those tests leave open: a refused begin that is not a lockout, an error that is
not a GuardFailed, and the order of the revoke's reset and stream close.
"""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from archeus.api import routes
from archeus.api.routes import Refused


@pytest.fixture(autouse=True)
def _pin_verdict(monkeypatch):
    monkeypatch.setattr('archeus.core.application.authorization.pin_verdict',
                        lambda conn, actor, proof: True)


class StepUp:
    def __init__(self, log, admit=True, locked=False):
        self.log, self.admit, self.is_locked = log, admit, locked

    def begin(self, device_id):
        self.log.append(('begin', device_id))
        return self.admit

    def end(self, device_id):
        self.log.append(('end', device_id))

    def failed(self, device_id):
        self.log.append(('failed', device_id))
        return False

    def reset(self, device_id):
        self.log.append(('reset', device_id))

    def locked(self, device_id):
        return self.is_locked


def _req(log, step_up, proven=False):
    def run(fn, kwargs, **kw):
        log.append(('run', fn, kwargs, kw.get('keyed', True)))
    sse = SimpleNamespace(close_device=lambda device_id: log.append(('close', device_id)))
    return SimpleNamespace(principal={'principal_id': 'prn_u', 'device_id': 'dvc_u', 'origin': 'paired', 'paired': True},
                           api=SimpleNamespace(step_up=step_up, sse=sse, db=SimpleNamespace(read=lambda: nullcontext(None))),
                           proven=proven, run=run)


def test_a_refused_begin_that_is_not_a_lockout_is_429_with_no_guess_no_revoke_and_no_end():
    log = []
    req = _req(log, StepUp(log, admit=False, locked=False))
    tried = []
    with pytest.raises(Refused) as got:
        routes._with_step_up(req, '000000', lambda proof: tried.append(proof))
    assert (got.value.status, got.value.code, got.value.headers) == \
        (429, 'step_up_locked', {'Retry-After': '1'})
    assert tried == []
    assert log == [('begin', 'dvc_u')], 'a reservation never granted was released or revoked'


def test_an_error_that_is_not_a_guard_refusal_releases_the_reservation_and_propagates_unchanged():
    log = []
    req = _req(log, StepUp(log))
    boom = ValueError('writer broke')

    def call(proof):
        raise boom

    with pytest.raises(ValueError) as got:
        routes._with_step_up(req, '000000', call)
    assert got.value is boom
    assert log == [('begin', 'dvc_u'), ('end', 'dvc_u')]


@pytest.mark.xfail(strict=True, reason='A-PIN-1206e (fyq989): a fifth wrong PIN locks the step-up proofs for a wait and no longer revokes the device; this pin asserts the permanent revocation')
def test_revoke_locked_out_runs_the_revoke_then_closes_the_streams_and_never_resets():
    """No reset after the revoke: a proof still reserved would then pass `begin` again."""
    log = []
    req = _req(log, StepUp(log))
    routes._revoke_locked_out(req)
    assert log == [
        ('run', routes.commands.revoke_device,
         {'device_id': 'dvc_u', 'reason': 'step_up_failures'}, False),
        ('close', 'dvc_u'),
    ]
