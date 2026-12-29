"""fyq1594 (owner Q321, Q322, NQ-2, NQ-4 hold drop): the hand-back check reads the full text,
an over-cap run keeps its real end state and is report_missing, an unwaived incomplete
hand-back refuses the accept until a waiver with a reason is recorded, and a held text
dropped at the 100 limit is an event.

Uses the same stubbed record_end shape as tests/v1/unit/test_fyq1592_peer_text_gate.py.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.application import lifecycle, peer_hold
from archeus.core.domain import entities, guards

CAP = entities.Message._MAX_LEN['text']
LABELS = '\nGoal: a\nDecisions taken: b\nNext steps: c'


def _exe(**kw):
    base = dict(id='ex-1', mission_id='m-1', task_id='t-1', state='RUNNING', process_seq=1,
                stream_offset=0, usage=None, pressure=None, context=None, served_level=None,
                served_model=None, seed_revision=None, import_revision=None, account_id=None,
                isolated=None, plan_id='p-1', plan_digest='d', policy_decision_id=None,
                hook_seq=0, hook_token_hash=None, route_decision_id=None, summary='',
                adapter_state=None, stop_reason=None, handoff_from=None, attempt=1,
                harness_id='h', charged=None, started_at=None, model='m', exit_reason=None,
                inventory_sha256=None, workdir=None, branch=None, broker_token_hash=None,
                end_state_digest=None, session_id=None, failure=None, ended_at=None,
                create_time=None, pid=None, report_status=None)
    base.update(kw)
    return SimpleNamespace(**base)


class _Tx:
    conn = None
    now = '2027-01-15T08:00:00Z'

    def __init__(self):
        self.writes = []

    def update(self, *a, **k):
        self.writes.append(('update', a, k))

    def insert(self, *a, **k):
        self.writes.append(('insert', a, k))

    def append(self, *a, **k):
        self.writes.append(('append', a, k))


def _run_end(monkeypatch, summary, exit_code=0):
    events, fired = [], {}
    monkeypatch.setattr(lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=_exe()))

    def fire(tx, e_id, trigger, actor, reason, fields=None, *a, **k):
        fired.update(trigger=trigger, fields=fields or {})
        return _exe()
    monkeypatch.setattr(X, '_fire', fire)
    monkeypatch.setattr(X, '_event', lambda tx, typ, e, actor, payload=None, **k:
                        events.append((typ, payload)) or SimpleNamespace(seq=1))
    monkeypatch.setattr(X, '_ended', lambda tx, actor, e, *a, **k: {'state': 'ENDED_OK'})
    X.record_end(_Tx(), actor=None, execution_id='ex-1', exit_code=exit_code, summary=summary)
    return events, fired


def test_labels_past_the_two_thousand_cut_are_read_and_not_flagged(monkeypatch):
    """Q322: the check reads the full text record_end receives, not the 2000-character display."""
    events, fired = _run_end(monkeypatch, 'x' * 2500 + LABELS)
    assert [t for t, _ in events] == []
    assert fired['trigger'] == 'exited_success'
    assert len(fired['fields']['summary']) == 2000       # the stored display cut stays


def test_an_over_cap_run_keeps_its_end_state_and_is_report_missing(monkeypatch):
    """NQ-2: the over-cap text is dropped and the run keeps its real end (exit 0 is ENDED_OK,
    no forced failure); the hand-back rule then marks it report_missing."""
    events, fired = _run_end(monkeypatch, 'k' * (CAP + 1))
    types = [t for t, _ in events]
    assert 'execution.peer_text_refused' in types and 'execution.handback_incomplete' in types
    assert fired['trigger'] == 'exited_success'
    assert fired['fields']['failure'] is None
    assert fired['fields']['report_status'] == 'report_missing'
    assert fired['fields']['summary'] == ''


def test_a_text_dropped_at_the_hold_limit_emits_peer_text_dropped(monkeypatch):
    """NQ-4: when peer_hold drops the oldest held text at the 100 limit, one event is written."""
    peer_hold.reset()
    monkeypatch.setattr(lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=_exe()))
    events = []
    monkeypatch.setattr(X, '_event', lambda tx, typ, e, actor, payload=None, **k:
                        events.append((typ, payload)))
    tx = _Tx()
    for i in range(peer_hold.HOLD_MAX):
        assert X.hold_text(tx, actor=None, execution_id='ex-1', text='m%d' % i, now=0.0) is True
    assert events == []
    assert X.hold_text(tx, actor=None, execution_id='ex-1', text='extra', now=0.0) is True
    assert [t for t, _ in events] == ['execution.peer_text_dropped']
    assert X.hold_text(tx, actor=None, execution_id='ex-1', text='k' * (CAP + 1), now=0.0) is False


def test_an_accept_is_refused_while_an_incomplete_hand_back_has_no_waiver():
    """Q321 (MR-4): the accept guard refuses, and names the execution, until a waiver is recorded."""
    f = guards.MissionFacts(review='ACCEPTED', handback_open=(('ex-1', 'report_missing'),))
    res = guards.accepted(None, f)
    assert res.passed is False
    assert 'ex-1' in res.reason and 'waiver' in res.reason


def test_an_accept_passes_once_the_incomplete_hand_back_is_waived():
    f = guards.MissionFacts(review='ACCEPTED', handback_open=())
    assert guards.accepted(None, f).passed is True


def test_a_waiver_needs_a_reason_and_is_recorded_on_the_execution(monkeypatch):
    monkeypatch.setattr(lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(
        entity=_exe(report_status='report_invalid')))
    events = []
    monkeypatch.setattr(X, '_event', lambda tx, typ, e, actor, payload=None, **k:
                        events.append((typ, payload)))
    tx = _Tx()
    with pytest.raises(ValueError):
        X.waive_handback(tx, actor=None, execution_id='ex-1', reason='  ')
    X.waive_handback(tx, actor=None, execution_id='ex-1', reason='reviewed by hand')
    assert ('update', (entities.Execution, 'ex-1', {'handback_waiver': 'reviewed by hand'}),
            {'actor': None}) in tx.writes
    assert events == [('execution.handback_waived',
                       {'reason': 'reviewed by hand', 'report_status': 'report_invalid'})]
