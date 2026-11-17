"""r52 verification of the Qwen T-2212 core-application review, part 2.

Each strict xfail names the defect and its file:line. A strict xfail that starts
passing fails the run, so a fixed defect must drop its marker in the same commit.
"""

import hashlib
import sqlite3
from types import SimpleNamespace

import pytest

from archeus.core.application import attention as A
from archeus.core.application import commands as C
from archeus.core.application import queries as Q
from archeus.core.application import resources as RS
from archeus.infra.db import rows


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


def test_resumable_skips_a_mission_row_that_is_missing(monkeypatch):
    batch = SimpleNamespace(id='pb1', mission_ids=('ghost',))
    monkeypatch.setattr(rows, 'where', lambda *a, **k: [SimpleNamespace(entity=batch)])
    monkeypatch.setattr(rows, 'get', lambda *a, **k: None)
    assert C.resumable(object()) == ('pb1', [])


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


@pytest.mark.xfail(strict=True, reason=(
    "F9 unchunked fetch: attention.timeline (attention.py:153-154) binds every kept seq "
    "in one IN (...) statement, so a 1000-event trace exceeds the 999-variable cap"))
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
