"""fyq801 (Qwen T-2450 #2): a model review superseded by a mission that left REVIEWING must not record a Review."""

from types import SimpleNamespace

from archeus.core.application import lifecycle
from archeus.core.verification import worker


class _Tx:
    def __init__(self):
        self.conn = None

    def where(self, cls, **kw):
        return [object()] * 1


def test_a_mission_that_left_reviewing_supersedes_the_model_review(monkeypatch):
    ended, recorded = [], []
    plan = SimpleNamespace(entity=SimpleNamespace(id='P1'))
    monkeypatch.setattr(worker, 'active_plan', lambda conn, mid: plan)
    monkeypatch.setattr(lifecycle, 'load',
                        lambda tx, cls, eid: SimpleNamespace(entity=SimpleNamespace(state='REPLANNING')))
    monkeypatch.setattr(worker, '_asked', lambda m: 'asked')
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: ended.append(kw))
    monkeypatch.setattr(worker.V, 'record_review', lambda tx, **kw: recorded.append(kw))
    monkeypatch.setattr(worker.V, 'discarded_review', lambda tx, **kw: None)
    called = SimpleNamespace(route_decision_id='R1', attempts=1, account_ref=None, usage=None)
    out = worker._record_review(_Tx(), actor=None, missions=None, mission_id='M1', called=called,
                                verdict='accept', summary='', independent=True, reviewer_resource={},
                                found={}, generation=('P1', 1, 'asked'))
    assert out is None and recorded == []
    assert ended and ended[0]['outcome']['reason'].startswith('superseded')


def test_a_review_whose_plan_is_gone_is_superseded_not_raised(monkeypatch):
    ended, recorded = [], []
    monkeypatch.setattr(worker, 'active_plan', lambda conn, mid: None)
    monkeypatch.setattr(lifecycle, 'load',
                        lambda tx, cls, eid: SimpleNamespace(entity=SimpleNamespace(state='REVIEWING')))
    monkeypatch.setattr(worker, '_asked', lambda m: 'asked')
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: ended.append(kw))
    monkeypatch.setattr(worker.V, 'record_review', lambda tx, **kw: recorded.append(kw))
    monkeypatch.setattr(worker.V, 'discarded_review', lambda tx, **kw: None)
    called = SimpleNamespace(route_decision_id='R1', attempts=1, account_ref=None, usage=None)
    assert worker._record_review(_Tx(), actor=None, missions=None, mission_id='M1', called=called,
                                 verdict='accept', summary='', independent=True,
                                 reviewer_resource={}, found={}, generation=('P1', 1, 'asked')) is None
    assert recorded == [] and ended
