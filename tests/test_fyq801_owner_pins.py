"""fyq801 OWNER pins (Qwen T-2450 #5, #7): strict xfails that state the wanted behaviour. They flip
when the owner rules; until then they document the open question in the test run."""

from types import SimpleNamespace

import pytest

from archeus.core.application import lifecycle
from archeus.core.verification import worker
from archeus.infra.eventlog import consumers


@pytest.mark.xfail(strict=True, reason='OWNER: a review superseded by a plan change ends as ok, so '
                   'the attempt cap (_review_due) never counts it; OUTCOMES has no superseded state')
def test_a_superseded_model_review_is_not_counted_as_a_success(monkeypatch):
    ended = []
    monkeypatch.setattr(worker, 'active_plan', lambda conn, mid: SimpleNamespace(entity=SimpleNamespace(id='P2')))
    monkeypatch.setattr(lifecycle, 'load',
                        lambda tx, cls, eid: SimpleNamespace(entity=SimpleNamespace(state='REVIEWING')))
    monkeypatch.setattr(worker, '_asked', lambda m: 'asked')
    monkeypatch.setattr(worker.C, 'end_call', lambda tx, **kw: ended.append(kw))
    monkeypatch.setattr(worker.V, 'record_review', lambda tx, **kw: None)
    monkeypatch.setattr(worker.V, 'discarded_review', lambda tx, **kw: None)
    tx = SimpleNamespace(conn=None, where=lambda cls, **kw: [])
    called = SimpleNamespace(route_decision_id='R1', attempts=1, account_ref=None, usage=None)
    worker._record_review(tx, actor=None, missions=None, mission_id='M1', called=called,
                          verdict='accept', summary='', independent=True, reviewer_resource={},
                          found={}, generation=('P1', 1, 'asked'))
    assert ended and ended[0]['outcome']['state'] != 'ok'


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
