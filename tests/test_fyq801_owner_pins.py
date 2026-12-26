"""fyq801 pins (Qwen T-2450 #5, #7). #5 is decided: three dropped reviews in a row stop the
automatic ones (Q445). #7 is a strict xfail until the owner rules."""

from types import SimpleNamespace

import pytest

from archeus.core.application import lifecycle
from archeus.core.verification import worker
from archeus.infra.eventlog import consumers


def test_a_superseded_model_review_is_paid_for_and_counted_as_dropped(monkeypatch):
    ended, dropped = [], []
    monkeypatch.setattr(worker, 'active_plan', lambda conn, mid: SimpleNamespace(entity=SimpleNamespace(id='P2')))
    monkeypatch.setattr(lifecycle, 'load',
                        lambda tx, cls, eid: SimpleNamespace(entity=SimpleNamespace(state='REVIEWING')))
    monkeypatch.setattr(worker, '_asked', lambda m: 'asked')
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: ended.append(kw))
    monkeypatch.setattr(worker.V, 'record_review', lambda tx, **kw: None)
    monkeypatch.setattr(worker.V, 'discarded_review', lambda tx, **kw: dropped.append(kw['plan_id']))
    tx = SimpleNamespace(conn=None, where=lambda cls, **kw: [])
    called = SimpleNamespace(route_decision_id='R1', attempts=1, account_ref=None, usage=None)
    worker._record_review(tx, actor=None, missions=None, mission_id='M1', called=called,
                          verdict='accept', summary='', independent=True, reviewer_resource={},
                          found={}, generation=('P1', 1, 'asked'))
    assert ended[0]['outcome']['state'] == 'ok' and dropped == ['P1']


@pytest.mark.xfail(strict=True, reason='OWNER: a corrupt consumer cursor raises ValueError out of '
                   'deliver and stops Core; the module convention is to hold, not to stop')
def test_a_corrupt_cursor_holds_the_consumer_instead_of_raising(monkeypatch):
    class _DB:
        class _Ctx:
            def __enter__(self):
                return object()

            def __exit__(self, *a):
                return False

        def read(self):
            return self._Ctx()

    monkeypatch.setattr(consumers, 'cursor', lambda conn, name: 'abc')
    monkeypatch.setattr(consumers.outbox, 'floor', lambda conn: 0)
    assert consumers.deliver(_DB(), 'k', lambda ev: 'ok') == 0
