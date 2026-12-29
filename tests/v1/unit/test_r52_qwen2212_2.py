"""r52 verification of the Qwen T-2212 core-application review, part 2.

Each strict xfail names the defect and its file:line. A strict xfail that starts
passing fails the run, so a fixed defect must drop its marker in the same commit.
"""

import hashlib
import sqlite3
from types import SimpleNamespace

import pytest

from archeus.core.application import attention as A
from archeus.core.application import authorization as Z
from archeus.core.application import commands as C
from archeus.core.application import outcomes as O
from archeus.core.application import queries as Q
from archeus.core.application import resources as RS
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.harnesses import base
from archeus.infra.db import rows
from v1.conftest import archeus_home                       # noqa: F401 (fixture)
from v1.integration.conftest import db                     # noqa: F401 (fixture)
from v1.integration.test_policy import Rig


def _record(pin, n, algo='pbkdf2_sha256'):
    salt = bytes(16)
    h = hashlib.pbkdf2_hmac('sha256', pin.encode('utf-8'), salt, n)
    return '%s$%d$%s$%s' % (algo, n, salt.hex(), h.hex())


def test_pin_matches_accepts_its_own_record():
    assert C.pin_matches(_record('1234', 1), '1234') is True
    assert C.pin_matches(_record('1234', 1), '4321') is False


def test_pin_matches_refuses_a_record_of_another_algorithm():
    assert C.pin_matches(_record('1234', 1, algo='sha256'), '1234') is False


def test_pin_matches_refuses_a_malformed_record():
    assert C.pin_matches('pbkdf2_sha256$x$zz$yy', '1234') is False


def test_resumable_skips_a_mission_row_that_is_missing(db):
    r = Rig(db)
    bid = ids.new_id('pause_batch')
    r.do(_put, entity=entities.PauseBatch(id=bid, mission_ids=(ids.new_id('mission'),)),
         event='pause_batch.created', subject=Ref('pause_batch', bid))
    with db.read() as conn:
        assert C.resumable(conn) == (bid, [])


def _put(tx, *, actor, entity, event, subject):
    tx.insert(entity, actor=actor)
    tx.append(new_event(event, subject, actor))


def test_verification_evidence_degrades_on_a_malformed_sha(monkeypatch):
    row = SimpleNamespace(entity=SimpleNamespace(checks=[{'name': 'lint', 'output_sha256': 'not-a-sha'}]))
    monkeypatch.setattr(rows, 'get', lambda *a, **k: row)
    monkeypatch.setattr(Q, 'view', lambda r: {})
    monkeypatch.setattr(Q, '_homes', lambda conn, homes: {})
    monkeypatch.setattr(Q, '_public_verification', lambda out, homes: out)
    out = Q.get_verification(object(), 'ver1')
    assert out['evidence'][0]['available'] is False


def test_harness_view_survives_a_failing_probe():
    class Broken:
        id = 'broken'

        def discover(self):
            raise RuntimeError('probe failed')

    out = RS.harness_view(Broken(), False)
    assert out['installed'] is False


def test_a_failing_capability_probe_keeps_what_discovery_answered():
    class Stub:
        id = 'pi'

        def discover(self):
            return base.HarnessInfo('pi', True, '1.2.3', '/usr/bin/pi')

        def capabilities(self, account):
            raise RuntimeError('the model list could not be read')

    out = RS.harness_view(Stub(), False)
    assert out['installed'] is True
    assert out['installed_version'] == '1.2.3'
    assert out['capabilities'] == []


def test_escalation_is_none_when_there_is_no_tier_to_climb(monkeypatch):
    task = SimpleNamespace(id='task1', plan_id='plan1')
    conn = SimpleNamespace(execute=lambda *a, **k: SimpleNamespace(fetchone=lambda: object()))
    failed = [SimpleNamespace(entity=SimpleNamespace(subject=SimpleNamespace(id='task1'),
                                                     state='FAILED'), created_at=1)]
    monkeypatch.setattr(rows, 'where', lambda *a, **k: failed)
    for cands in ([{'lowered_to': 'large'}], [{'lowered_to': 'xl'}], None):
        last = SimpleNamespace(entity=SimpleNamespace(candidates=cands), created_at=0)
        monkeypatch.setattr(rows, 'decode', lambda *a, last=last, **k: last)
        assert RS._escalation(conn, task) is None


class _Capped:
    """A connection that refuses any statement with more than 999 bound values,
    the limit of the SQLite build this codebase is held to."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, args=()):
        if len(args) > 999:
            raise sqlite3.OperationalError('too many SQL variables')
        return self._conn.execute(sql, args)


def test_timeline_fetches_a_full_trace_under_the_variable_cap(monkeypatch):
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.execute('CREATE TABLE events (seq INTEGER PRIMARY KEY, subject_kind TEXT, subject_id TEXT)')
    db.executemany('INSERT INTO events VALUES (?, ?, ?)',
                   [(i, 'mission', 'm1') for i in range(1, 1001)])
    monkeypatch.setattr(rows, 'get', lambda *a, **k: object())
    monkeypatch.setattr(rows, 'where', lambda *a, **k: [])
    monkeypatch.setattr(A, '_homes', lambda conn, homes: {})
    monkeypatch.setattr(A.outbox, 'decode', lambda r: SimpleNamespace(to_envelope=lambda: {'seq': r['seq']}))
    monkeypatch.setattr(A, 'public_event', lambda env, shown: env)
    got = A.timeline(_Capped(db), 'm1', limit=1000)
    assert len(got['events']) == 1000
    assert [e['seq'] for e in got['events']][:2] == [1000, 999]


def test_by_model_survives_a_usage_row_whose_route_decision_is_missing(monkeypatch):
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE events (seq INTEGER PRIMARY KEY, type TEXT, subject_id TEXT, '
               'payload TEXT)')
    task = SimpleNamespace(entity=SimpleNamespace(id='t1', kind='code'))
    execution = SimpleNamespace(entity=SimpleNamespace(
        id='e1', task_id='t1', mission_id='m1', model='m', effort=None, state='ENDED_OK',
        charged=True, plan_id=None))
    usage = SimpleNamespace(entity=SimpleNamespace(
        execution_id='e1', route_decision_id='rd_gone', tokens_in=1, tokens_out=2,
        cost_usd=None, cache_read=None, cache_write=None, basis='reported_total'))

    def where(conn, cls, **kw):
        return {'Task': [task], 'Execution': [execution],
                'UsageLedger': [usage]}.get(cls.__name__, [])

    monkeypatch.setattr(rows, 'where', where)
    monkeypatch.setattr(rows, 'get', lambda *a, **k: None)
    groups = O.by_model(db)
    assert [g['executions'] for g in groups] == [1]
    assert groups[0]['tokens'] == 3


def test_get_plan_reports_a_plan_whose_mission_is_missing(monkeypatch):
    plan = SimpleNamespace(entity=SimpleNamespace(
        id='p1', mission_id='gone', context_package_id='cp1', state='PROPOSED',
        plan_version=1, supersedes_plan_id=None, route_decision_id=None))
    monkeypatch.setattr(rows, 'get', lambda conn, cls, i: plan if cls is entities.Plan else None)
    monkeypatch.setattr(rows, 'where', lambda *a, **k: [])
    monkeypatch.setattr(Q, 'view', lambda r: {'id': r.entity.id})
    monkeypatch.setattr(Q, 'active_plan', lambda conn, mid: SimpleNamespace(
        entity=SimpleNamespace(id='other')))
    monkeypatch.setattr(Z, 'intact', lambda conn, p: True)
    got = Q.get_plan(object(), 'p1')
    assert got['current'] is False and 'mission' in got['current_why']


def test_ineligible_names_an_approval_whose_mission_is_missing(monkeypatch):
    approval = SimpleNamespace(id='ap1', expires_at='2099-01-01T00:00:00.000Z', kind='plan',
                               mission_id='gone', plan_id='p1')
    monkeypatch.setattr(rows, 'get', lambda *a, **k: None)
    why = Z.ineligible(object(), approval, now='2026-01-01T00:00:00.000Z')
    assert why is not None and why[0] == 'not_awaiting'
