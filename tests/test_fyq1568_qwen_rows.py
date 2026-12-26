"""fyq1568 (Qwen T-2763 rows 1, 5, 6, 9, 12): one unreadable body, a clock fallback,
a corrupt exit record, a db close failure and a malformed session record each take
the wrong path. Each test pins the fixed behaviour."""
import logging
import sqlite3
from types import SimpleNamespace

import pytest

from archeus.core.application import executions, resources
from archeus.harnesses import fake
from archeus.infra.db import Database, connection, migrate
from claude_sessions import sessions


# row 1: one unreadable body is skipped, the reader answers for the others

class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def execute(self, sql, params=()):
        return list(self._rows)


def test_fyq1568_row1_own_calls_skips_an_unreadable_body(monkeypatch, caplog):
    good = {'body': '{"subject": {"kind": "archeus_call"}}', 'created_at': '2030-01-01T00:00:00Z'}
    bad = {'body': '{not json', 'created_at': '2030-01-01T00:00:00Z'}
    monkeypatch.setattr(resources.rows, 'decode', lambda cls, rec: ('decoded', rec['body']))
    conn = _Rows([bad, good])
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        out = list(resources.own_calls(conn, 1893456000))
    assert out == [('decoded', good['body'])]
    assert any('unreadable' in r.getMessage() for r in caplog.records)


def test_fyq1568_row1_live_counts_skips_an_unreadable_execution_body(monkeypatch):
    monkeypatch.setattr(resources, 'own_calls', lambda conn, now: [])
    conn = _Rows([{'body': '[]'}, {'body': '{"account_id": "a1"}'}])
    out = resources.live_counts(conn, 1893456000, 1893456000)
    assert out == {'a1': {'running': 1, 'lapsed': False},
                   resources._UNREADABLE: {'running': 1, 'lapsed': False}}


def test_fyq1568_row1_latest_usage_skips_an_unreadable_snapshot(monkeypatch):
    class Conn:
        def execute(self, sql, params=()):
            if 'DISTINCT window' in sql:
                return [('5h',)]
            return [{'body': '[]'}, {'body': '{"observed_at": "2020-01-01T00:00:00Z"}'}]
    stub = SimpleNamespace(entity=SimpleNamespace(
        utilisation_pct=10, resets_at=None, observed_at='2020-01-01T00:00:00Z', source='feed'))
    monkeypatch.setattr(resources.rows, 'decode', lambda cls, rec: stub)
    out = resources.latest_usage(Conn(), 'a1')
    assert out is not None and out['windows'] == {'5h': 10}


# row 5: the spawn-failure streak is cut at tx.now, not the wall clock

def test_fyq1568_row5_spawn_failed_uses_the_transaction_clock(monkeypatch):
    seen = []
    monkeypatch.setattr(executions, '_newest', lambda conn, hid, now, unreadable=None:
                        seen.append(now) or iter(()))
    monkeypatch.setattr(executions, 'spawn_streak', lambda xs: ([], None))
    tx = SimpleNamespace(conn=None, now='2030-06-01T12:00:00.000Z', append=lambda ev: None)
    e = SimpleNamespace(ended_at='', harness_id='h1', id='x1')
    executions._spawn_failed(tx, None, e, 'boom')
    assert seen == [executions.instants.instant(tx.now).timestamp()]


# row 6: the fake harness reads its exit record like the claude_code adapter

def _fake_handle(tmp_path, text):
    (tmp_path / 'ended').write_text(text, encoding='utf-8')
    return SimpleNamespace(execution_id='e1', pid=1, create_time=None, exec_dir=str(tmp_path))


def _fake_harness():
    h = fake.FakeHarness.__new__(fake.FakeHarness)
    h._children = {}
    return h


def test_fyq1568_row6_truncated_exit_record_does_not_raise(tmp_path):
    h = _fake_harness()
    st = h.status(_fake_handle(tmp_path, '{"exit_code": '))
    assert st.state == "exited" and st.exit_code is None


def test_fyq1568_row6_non_dict_exit_record_does_not_raise(tmp_path):
    h = _fake_harness()
    st = h.status(_fake_handle(tmp_path, '[1, 2]'))
    assert st.state == "exited" and st.exit_code is None


def test_fyq1568_row6_refused_start_with_empty_error_reads_no_old_exit(tmp_path, monkeypatch):
    monkeypatch.setattr(fake, '_this_process', lambda events, pid: [{'type': 'exit', 'code': 7}])
    h = _fake_harness()
    h._whole = lambda handle: []
    st = h.status(_fake_handle(tmp_path, '{"error": ""}'))
    assert st.exit_code is None


# row 9: a close failure is logged; it never replaces the migration error or the body error

class _CloseFails:
    homes_cache = None

    def execute(self, sql, params=()):
        if sql == 'ROLLBACK':
            raise sqlite3.OperationalError('rollback failed')
        return []

    def close(self):
        raise sqlite3.OperationalError('close failed')


def test_fyq1568_row9_open_keeps_the_migration_error(tmp_path, monkeypatch):
    monkeypatch.setattr(connection, 'connect', lambda path, readonly=False: _CloseFails())

    def broken(conn, **kw):
        raise ValueError('migration broke')
    monkeypatch.setattr(migrate, 'migrate', broken)
    with pytest.raises(ValueError, match='migration broke'):
        Database.open(str(tmp_path / 'db' / 'archeus.db'), migrations_dir=str(tmp_path))


def test_fyq1568_row9_read_close_failure_is_logged_and_body_error_wins(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(connection, 'connect', lambda path, readonly=False: _CloseFails())
    db = Database(str(tmp_path / 'archeus.db'), None)
    with caplog.at_level(logging.WARNING):
        with pytest.raises(KeyError):
            with db.read():
                raise KeyError('body')
    assert [r for r in caplog.records if r.levelno == logging.WARNING and 'closing' in r.getMessage()]


# row 12: a bool timestamp and a non-str preview are malformed records

def test_fyq1568_row12_bool_timestamp_is_refused():
    assert sessions._well_formed({'timestamp': True}) is False


def test_fyq1568_row12_non_str_preview_is_refused():
    assert sessions._well_formed({'timestamp': 1.0, 'preview': 123}) is False


def test_fyq1568_row12_good_record_is_kept():
    assert sessions._well_formed({'timestamp': 1.0, 'preview': 'hi'}) is True
