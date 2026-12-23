"""fyq1019 OWNER pin (T-2538 F9): a model review dropped because the mission left REVIEWING ends as ok.

Strict xfail: the state of a dropped review is the owner's call (the OUTCOMES state set has no
'superseded'; see test_fyq801_owner_pins). Recommendation: end a state-mismatch drop as
state 'error' so _review_due counts it against REVIEW_CALL_ATTEMPTS, and keep 'ok' only for a
plan change that really supersedes the answer.
"""
from types import SimpleNamespace

import pytest

from archeus.core.application import lifecycle
from archeus.core.verification import worker


@pytest.mark.xfail(strict=True, reason='OWNER: a review dropped because the mission left REVIEWING '
                   'ends as ok, so _review_due never counts it (worker.py _record_review)')
def test_a_review_dropped_on_a_state_change_is_not_a_success(monkeypatch):
    ended = []
    monkeypatch.setattr(worker, 'active_plan', lambda conn, mid: SimpleNamespace(entity=SimpleNamespace(id='P1')))
    monkeypatch.setattr(lifecycle, 'load',
                        lambda tx, cls, eid: SimpleNamespace(entity=SimpleNamespace(state='PAUSED')))
    monkeypatch.setattr(worker, '_asked', lambda m: 'asked')
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: ended.append(kw))
    monkeypatch.setattr(worker.V, 'record_review', lambda tx, **kw: None)
    monkeypatch.setattr(worker.V, 'discarded_review', lambda tx, **kw: None)
    tx = SimpleNamespace(conn=None, where=lambda cls, **kw: [object()])
    called = SimpleNamespace(route_decision_id='R1', attempts=1, account_ref=None, usage=None)
    worker._record_review(tx, actor=None, missions=None, mission_id='M1', called=called,
                          verdict='accept', summary='', independent=True, reviewer_resource={},
                          found={}, generation=('P1', 1, 'asked'))
    assert ended and ended[0]['outcome']['state'] != 'ok'
