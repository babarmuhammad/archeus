"""R52 T-2222 round B: Qwen review F6-F9 (why scan, retry cap, record_merge head, breaker LIKE)."""
import json
import sqlite3
from types import SimpleNamespace

import pytest

from archeus.core.application import conversation as C
from archeus.core.application import executions as X
from archeus.core.application import verification as V
from archeus.core.domain.values import Ref

_NOW = X._epoch('2026-10-21T12:00:00Z')


class _Tx:
    def __init__(self):
        self.where_calls = []

    def get(self, cls, entity_id):
        return None

    def where(self, cls, **eq):
        self.where_calls.append(eq)
        return []


def test_F6_why_reads_route_decisions_through_a_filter():
    tx = _Tx()
    C._why(tx, {'kind': 'task', 'id': 'task_t3'})
    assert tx.where_calls and all(tx.where_calls), tx.where_calls


def _verification(**over):
    v = dict(id='v1', subject=Ref('mission', 'm1'), execution_id=None, errors=V.ERROR_ATTEMPTS,
             holds_mission=False, verifier_version='p13.1', verifier='code', error='boom',
             revision='r1', workspace=None, criteria=(), criterion=0, plan_id=None)
    v.update(over)
    return SimpleNamespace(**v)


def test_F7_retry_refuses_a_row_that_used_its_attempts(monkeypatch):
    row = _verification()
    fired = []
    monkeypatch.setattr(V.lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=row))
    monkeypatch.setattr(V, '_mission', lambda tx, id_: SimpleNamespace(id=id_, state='EXECUTING'))
    monkeypatch.setattr(V, 'mission_open', lambda m: True)
    monkeypatch.setattr(V, 'unconfined', lambda conn, mid: True)
    monkeypatch.setattr(V, '_fire', lambda *a, **k: fired.append(a))
    with pytest.raises(V.Refused):
        V.retry(SimpleNamespace(conn=None), actor=None, verification_id='v1')
    assert fired == []


def test_F8_record_merge_refuses_a_task_that_is_not_merging(monkeypatch):
    task = SimpleNamespace(id='t1', mission_id='m1', integration_state='PENDING', state='VERIFYING')
    monkeypatch.setattr(V.lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=task))
    monkeypatch.setattr(V, '_mission', lambda tx, id_: SimpleNamespace(id=id_, state='EXECUTING'))
    with pytest.raises(V.Refused, match='not merging'):
        V.record_merge(SimpleNamespace(conn=None), actor=None, missions=None, task_id='t1',
                       outcome='merged', head='h2')


def test_F8_record_merge_refuses_a_task_with_no_mergeable_revision(monkeypatch):
    task = SimpleNamespace(id='t1', mission_id='m1', integration_state='MERGING', state='VERIFYING')
    monkeypatch.setattr(V.lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=task))
    monkeypatch.setattr(V, '_mission', lambda tx, id_: SimpleNamespace(id=id_, state='EXECUTING'))
    monkeypatch.setattr(V, 'mergeable_revision', lambda conn, t: None)
    with pytest.raises(V.Refused, match='no revision a merge may take'):
        V.record_merge(SimpleNamespace(conn=None), actor=None, missions=None, task_id='t1',
                       outcome='merged', head='h2')


def test_F8_record_merge_refuses_a_merged_outcome_with_no_head(monkeypatch):
    task = SimpleNamespace(id='t1', mission_id='m1', integration_state='MERGING', state='VERIFYING')
    monkeypatch.setattr(V.lifecycle, 'load', lambda tx, cls, id_: SimpleNamespace(entity=task))
    monkeypatch.setattr(V, '_mission', lambda tx, id_: SimpleNamespace(id=id_, state='EXECUTING'))
    monkeypatch.setattr(V, 'mergeable_revision', lambda conn, t: 'r1')
    fired = []
    monkeypatch.setattr(V, '_fire', lambda *a, **k: fired.append(a))
    with pytest.raises(V.Refused, match='no head'):
        V.record_merge(SimpleNamespace(conn=None), actor=None, missions=None, task_id='t1',
                       outcome='merged', head=None)
    assert fired == []


@pytest.fixture
def plain_rows(monkeypatch):
    monkeypatch.setattr(X.rows, 'decode', lambda cls, rec: SimpleNamespace(
        entity=SimpleNamespace(**dict(json.loads(rec['body']), state=rec['state']))))


def _streak_db(*rows_):
    c = sqlite3.connect(':memory:')
    c.row_factory = sqlite3.Row
    c.execute('CREATE TABLE executions (id TEXT PRIMARY KEY, state TEXT, created_at TEXT,'
              ' body TEXT, mission_id TEXT)')
    c.execute('CREATE TABLE missions (id TEXT PRIMARY KEY, state TEXT)')
    c.execute("INSERT INTO missions VALUES ('m', 'EXECUTING')")
    for i, (state, created, body) in enumerate(rows_):
        c.execute('INSERT INTO executions VALUES (?,?,?,?,?)', (
            'x%d' % i, state, created, json.dumps(dict(
                {'harness_id': 'fake', 'mission_id': 'm', 'stop_reason': None,
                 'started_at': None, 'ended_at': None, 'summary': ''}, **body)), 'm'))
    return c


def _fail(at, **extra):
    return dict(dict(stop_reason='spawn', ended_at=at, summary='no process'), **extra)


def test_F9_a_look_alike_harness_does_not_crowd_the_breaker_window(plain_rows):
    c = _streak_db(
        *[('ABANDONED', at, _fail(at, harness_id='claude_code'))
          for at in ('2026-10-21T10:00:00Z', '2026-10-21T10:01:00Z', '2026-10-21T10:02:00Z')],
        *[('ABANDONED', '2026-10-21T10:03:00Z', _fail('2026-10-21T10:03:00Z', harness_id='claudeXcode'))
          for _ in range(600)])
    fails, _trial = X.spawn_streak(X._newest(c, 'claude_code', _NOW))
    assert len(fails) == 3
