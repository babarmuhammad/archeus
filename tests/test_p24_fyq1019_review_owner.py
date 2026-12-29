"""fyq1019 (T-2538 F9): a model review dropped because the mission left REVIEWING was paid for, so
its call ends as ok, and it counts towards the three dropped reviews that stop them (Q445)."""
from types import SimpleNamespace

from archeus.core.application import lifecycle
from archeus.core.verification import worker


def test_a_review_dropped_on_a_state_change_is_counted_as_dropped(monkeypatch):
    ended, dropped = [], []
    monkeypatch.setattr(worker, 'active_plan', lambda conn, mid: SimpleNamespace(entity=SimpleNamespace(id='P1')))
    monkeypatch.setattr(lifecycle, 'load',
                        lambda tx, cls, eid: SimpleNamespace(entity=SimpleNamespace(state='PAUSED')))
    monkeypatch.setattr(worker, '_asked', lambda m: 'asked')
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: ended.append(kw))
    monkeypatch.setattr(worker.V, 'record_review', lambda tx, **kw: None)
    monkeypatch.setattr(worker.V, 'discarded_review', lambda tx, **kw: dropped.append(kw['plan_id']))
    tx = SimpleNamespace(conn=None, where=lambda cls, **kw: [object()])
    called = SimpleNamespace(route_decision_id='R1', attempts=1, account_ref=None, usage=None)
    worker._record_review(tx, actor=None, missions=None, mission_id='M1', called=called,
                          verdict='accept', summary='', independent=True, reviewer_resource={},
                          found={}, generation=('P1', 1, 'asked'))
    assert ended[0]['outcome']['state'] == 'ok' and dropped == ['P1']
