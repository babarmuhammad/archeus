"""fyq1599 (Qwen T-9480 / T-9488 and Codex delta54): the database writer, rows, migration
and resource fixes. Each test pins one confirmed defect and fails on the base commit."""
import logging
import sqlite3
import threading
import time
from types import SimpleNamespace

import pytest

from archeus.core.application import resources
from archeus.core.domain import entities
from archeus.core.routing import router
from archeus.infra.db import migrate, rows, writer


class _Cur:
    def __init__(self, data=()):
        self._data = list(data)

    def __iter__(self):
        return iter(self._data)

    def fetchall(self):
        return self._data

    def fetchone(self):
        return self._data[0] if self._data else None


class _Conn:
    """Answers PRAGMA table_info with *cols*; every other statement returns *data*."""

    def __init__(self, cols=(), data=()):
        self.cols, self.data, self.sql = cols, data, []

    def execute(self, sql, params=()):
        self.sql.append(sql)
        if sql.startswith('PRAGMA table_info'):
            return _Cur([(i, c) for i, c in enumerate(self.cols)])
        return _Cur(self.data)


# item 1 (9488 F4): where() with None matched no row and looked like an empty answer

def test_fyq1599_item1_where_refuses_a_none_value():
    conn = _Conn(cols=('id', 'health'))
    with pytest.raises(ValueError):
        rows.where(conn, entities.Account, health=None)
    assert not any('health = ?' in s for s in conn.sql)


# item 2 (9488 F3): close() returned on queue.Full without waiting for the worker

def test_fyq1599_item2_close_stays_inside_its_budget_when_the_stop_marker_cannot_be_queued(caplog):
    entered, gate = threading.Event(), threading.Event()

    def blocker(tx):
        entered.set()
        gate.wait(5)
        return {}

    def noop(tx):
        return {}

    w = writer.Writer(lambda: sqlite3.connect(':memory:', isolation_level=None),
                      max_pending=1)
    w.submit(blocker)
    assert entered.wait(5)
    w.submit(noop)
    start = time.monotonic()
    w.close(drain=True, timeout=0.3)
    assert time.monotonic() - start < 0.5       # the timeout is one budget, not two (fyq1668)
    assert 'did not stop within the close budget' in caplog.text
    gate.set()
    w._thread.join(5)
    assert not w._thread.is_alive()


# item 3 (9488 F6): BEGIN IMMEDIATE outside the try let a raw sqlite error escape

class _BeginFails:
    def __init__(self, conn):
        self._c = conn

    def execute(self, sql, params=()):
        if sql.strip() == 'BEGIN IMMEDIATE':
            raise sqlite3.OperationalError('database is locked')
        return self._c.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self._c, name)


def test_fyq1599_item3_a_failed_begin_is_a_migration_error_and_leaves_no_transaction():
    raw = sqlite3.connect(':memory:', isolation_level=None)
    conn = _BeginFails(raw)
    with pytest.raises(migrate.MigrationError):
        migrate.migrate(conn)
    assert not raw.in_transaction


# item 4 (Codex delta54 P1): an unreadable RUNNING execution must still hold its slot

def test_fyq1599_item4_an_unreadable_running_body_occupies_the_concurrency_slot(monkeypatch):
    monkeypatch.setattr(resources, 'own_calls', lambda conn, now: [])

    class Conn(_Conn):
        def execute(self, sql, params=()):
            self.sql.append(sql)
            if 'FROM executions' in sql:
                return _Cur([{'body': '[not json'}])
            return _Cur(())

    led = resources.ledger_totals(Conn(), 'a1', '2030-01-01', 1893456000)
    assert led['running'] == 1
    assert router._budgets({'concurrency': 1}, {'ledger': led, 'usage_measures': ()}) \
        is not None


# item 5 (9480-2): a failing discover() was swallowed without a log line

def test_fyq1599_item5_a_failing_discover_is_logged(caplog):
    class Adapter:
        id = 'h1'

        def discover(self):
            raise RuntimeError('boom')

    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        view = resources.harness_view(Adapter(), exempt=False)
    assert view['installed'] is False and view['installed_version'] is None
    assert any('discover' in r.getMessage() for r in caplog.records)


# item 6 (9480-3): probe() stopped at the first adapter that raised

def test_fyq1599_item6_probe_tries_the_next_adapter_after_one_raises():
    class Bad:
        id = 'h1'

        def authenticate(self, ref):
            raise RuntimeError('adapter bug')

    class Good:
        id = 'h1'

        def authenticate(self, ref):
            return SimpleNamespace(ok=True, detail='logged in')

    reg = SimpleNamespace(ids=lambda: [], get=lambda i: None)
    out = resources.Resources(registry=reg, callers=[Bad(), Good()]).probe('h1')
    assert out == {'ok': True, 'detail': 'logged in'}


def test_fyq1599_item6_probe_reports_the_failure_when_every_adapter_raises():
    class Bad:
        id = 'h1'

        def authenticate(self, ref):
            raise RuntimeError('adapter bug')

    reg = SimpleNamespace(ids=lambda: [], get=lambda i: None)
    out = resources.Resources(registry=reg, callers=[Bad()]).probe('h1')
    assert out['ok'] is False and 'RuntimeError' in out['detail']
