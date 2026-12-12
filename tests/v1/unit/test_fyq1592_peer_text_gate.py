"""fyq1592 (Q245, NQ-2): text a run sends to Core is gated on its full length.

Over the Core text cap (entities.Message._MAX_LEN['text']) the end record is refused:
the event `execution.peer_text_refused` is written, the end is not a success, and
the over-cap text is not stored. The 2000-character cut stays, for display only.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import executions as X
from archeus.core.application import lifecycle
from archeus.core.domain import entities
from archeus.harnesses.claude_code import adapter

CAP = entities.Message._MAX_LEN['text']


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
                create_time=None, pid=None)
    base.update(kw)
    return SimpleNamespace(**base)


class _Tx:
    conn = None
    now = '2027-01-15T08:00:00Z'

    def __init__(self):
        self.writes = []

    def insert(self, *a, **k):
        self.writes.append(('insert', a, k))

    def update(self, *a, **k):
        self.writes.append(('update', a, k))

    def append(self, *a, **k):
        self.writes.append(('append', a, k))


def _run_end(monkeypatch, summary):
    events = []
    monkeypatch.setattr(lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=_exe()))
    monkeypatch.setattr(X, '_fire', lambda tx, e_id, trigger, *a, **k: _exe())
    monkeypatch.setattr(X, '_event', lambda tx, typ, *a, **k: events.append(typ)
                        or SimpleNamespace(seq=1))
    monkeypatch.setattr(X, '_ended', lambda tx, actor, e, *a, **k: {'state': 'ENDED_OK'},
                        raising=False)
    tx = _Tx()
    res = X.record_end(tx, actor=None, execution_id='ex-1', exit_code=0, summary=summary)
    return res, events, tx


def test_a_run_text_over_the_cap_is_refused_with_an_event_and_not_stored(monkeypatch):
    res, events, tx = _run_end(monkeypatch, 'k' * (CAP + 1))
    assert 'execution.peer_text_refused' in events
    assert 'k' * 2001 not in repr(tx.writes)
    # NQ-2 (fyq1594): the run keeps its real end state; the dropped text makes it report_missing
    assert res.get('state') == 'ENDED_OK'


def test_the_adapter_keeps_the_text_up_to_one_over_the_cap_not_the_display_cut():
    summary = adapter.normalise({'type': 'result', 'result': 'k' * (CAP + 500)})[-1]['summary']
    assert len(summary) == CAP + 1


def test_the_adapter_read_bound_is_the_entity_cap_plus_one():
    assert adapter.PEER_TEXT_READ == CAP + 1


# --- NQ-4 (Q246): owner text to a running execution is held until its next tool boundary ---

from archeus.core.application import peer_hold


def test_held_text_is_delivered_once_at_the_next_boundary(monkeypatch):
    peer_hold.reset()
    assert peer_hold.hold('ex-1', 'stop after this file', now=100.0) == 0
    assert peer_hold.take('ex-1', now=101.0) == 'stop after this file'
    assert peer_hold.take('ex-1', now=102.0) is None


def test_held_text_expires_after_five_minutes_and_is_refused_after(monkeypatch):
    peer_hold.reset()
    peer_hold.hold('ex-1', 'late', now=100.0)
    assert peer_hold.take('ex-1', now=100.0 + peer_hold.EXPIRY_S + 1) is None


def test_at_most_one_hundred_are_held_and_the_oldest_is_refused():
    peer_hold.reset()
    # NQ-4 (fyq1594): hold returns the count dropped to make room; the 101st drops one
    assert [peer_hold.hold('ex-1', 'm%d' % i, now=0.0) for i in range(101)] == [0] * 100 + [1]
    parts = peer_hold.take('ex-1', now=1.0).split('\n\n')
    assert len(parts) == 100 and parts[0] == 'm1' and parts[-1] == 'm100'


def test_text_over_the_core_cap_is_refused_at_the_hold():
    peer_hold.reset()
    assert peer_hold.hold('ex-1', 'k' * (CAP + 1), now=0.0) is None
    assert peer_hold.take('ex-1', now=1.0) is None


def test_serve_hook_denies_once_with_the_held_text_and_a_second_request_gets_none(monkeypatch):
    from archeus.core.application import executions as X2
    peer_hold.reset()
    peer_hold.hold('ex-9', 'change of plan')
    e = SimpleNamespace(id='ex-9', state='RUNNING', hook_seq=0, workdir='w', branch='b',
                        hook_token_hash=X2.token_hash('tok'), stop_reason=None,
                        process_seq=1, identity=None)
    monkeypatch.setattr(X2.lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=e))
    monkeypatch.setattr(X2, 'binding', lambda conn, e: None)
    monkeypatch.setattr(X2, '_current', lambda a: None)
    monkeypatch.setattr(X2, '_hook_answer', lambda tx, actor, e, seq, decision, reason, act=None:
                        {'decision': decision, 'reason': reason})
    req = {'tool': 'Read', 'input': {}, 'token': 'tok'}
    first = X2.serve_hook(_Tx(), actor=None, policy=None, execution_id='ex-9', seq=1,
                          request=req, canon=([], False), cwd_ok=True, branch_ok=True,
                          disarmed=False)
    assert first['decision'] == 'deny' and 'change of plan' in first['reason']
    e.hook_seq = 1
    second = X2.serve_hook(_Tx(), actor=None, policy=None, execution_id='ex-9', seq=2,
                           request=req, canon=([], False), cwd_ok=True, branch_ok=True,
                           disarmed=False)
    assert 'change of plan' not in second.get('reason', '')
