"""PROPOSED-591 (T-3470) probes for archeus/core/application/authorization.py: a NULL
`expires_at` on an APPROVED action approval is a legal stored value (Q363: the sweep
`expire_due`, `next_expiry` and worker.py's `_due` treat it as already due and end it
EXPIRED, the same as the approve gate refuses it), so the two
unguarded string comparisons in `_usable` and `ineligible` must not raise `TypeError`
when an approval row has no deadline. The third comparison site (the ASK arm of
`evaluate_action`) gets the same guard in the same edit; it sits behind the whole
writer machinery and is pinned by grep in the report, not by a unit probe here.
Pure calls and fakes for the row readers; no database.

The NOW constant and the `_approval` builder below are a COPY of
tests/v1/unit/test_r52_core_authorization_1.py:22-30, not an import (house rule).
The `<=` boundary that file pins for string expiries (its :50-56) must not move:
an expiry exactly equal to `now` is expired, and the green controls here re-assert
that on the very calls the guard touches.
"""

from types import SimpleNamespace

from archeus.core.application import authorization as A
from archeus.core.application import commands
from archeus.core.domain import entities

NOW = '2026-06-01T00:00:00.000Z'


def _approval(**over):
    base = dict(id='apr_1', kind='action', state='APPROVED', expires_at='2026-12-01T00:00:00.000Z',
                step_up=False, items=({'task': 'tsk_1', 'action': {'action_class': 'exec'}},),
                action_hash='h_1', policy_version='pv')
    base.update(over)
    return SimpleNamespace(**base)


def test_an_action_approval_with_no_expiry_is_not_usable(monkeypatch):
    # Q354 (fail closed): a NULL deadline on an APPROVED action approval is never usable.
    # RED today: TypeError at _usable's `a.expires_at <= now` (authorization.py:537).
    a = _approval(expires_at=None)
    monkeypatch.setattr(A, 'live_approval', lambda conn, h: SimpleNamespace(entity=a))
    assert A._usable(None, 'h_1', NOW, 'pv', False) is None


def test_an_action_approval_exactly_at_its_expiry_is_still_not_usable(monkeypatch):
    # Green control both sides of the fix: the `<=` boundary pinned by
    # test_r52_core_authorization_1.py:50-56 for string expiries does not move.
    expired = _approval(expires_at=NOW)
    monkeypatch.setattr(A, 'live_approval', lambda conn, h: SimpleNamespace(entity=expired))
    assert A._usable(None, 'h_1', NOW, 'pv', False) is None


def _stub_ineligible_post_fix(monkeypatch):
    """Make the path AFTER the expiry gate answer, so the probe below is about the
    gate alone. The rows.get / active_plan / intact / _awaiting stubs are never
    reached while the TypeError fires, so they are not what the RED is about."""
    monkeypatch.setattr(A.rows, 'get', lambda conn, model, rid: (
        SimpleNamespace(entity=SimpleNamespace(id='msn_1', state='AWAITING'))
        if model is entities.Mission else None))
    monkeypatch.setattr(commands, 'active_plan', lambda conn, mid: SimpleNamespace(
        entity=SimpleNamespace(id='pln_1', state='PROPOSED', digest='d1')))
    monkeypatch.setattr(A, 'intact', lambda conn, plan: True)
    monkeypatch.setattr(A, '_awaiting', lambda conn, a, mission: True)


def test_deciding_an_approval_with_no_expiry_is_refused_as_expired(monkeypatch):
    # Fail closed, as _usable: no deadline means the decision is refused, not a TypeError.
    # RED today: the same TypeError at ineligible's `if approve and a.expires_at <= now:`
    # (authorization.py:691), before any stub below is reached.
    a = _approval(kind='action', expires_at=None, mission_id='msn_1', plan_id='pln_1',
                  plan_digest='d1', task_id=None)
    _stub_ineligible_post_fix(monkeypatch)
    assert A.ineligible(None, a, now=NOW, approve=True) == ('expired', 'no expiry recorded')


def test_deciding_an_action_approval_exactly_at_its_expiry_is_still_expired(monkeypatch):
    # Green control both sides of the fix: the approve-gate itself survives the guard;
    # the `<=` boundary for string expiries does not move.
    a = _approval(kind='action', expires_at=NOW, mission_id='msn_1', plan_id='pln_1',
                  plan_digest='d1', task_id=None)
    _stub_ineligible_post_fix(monkeypatch)
    assert A.ineligible(None, a, now=NOW, approve=True) == ('expired', 'expired at %s' % NOW)
