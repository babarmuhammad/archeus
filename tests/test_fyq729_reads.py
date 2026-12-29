"""T-9418 (fyq729): reads that decoded more rows than they needed.

Counts decodes through `rows.decode`, never times them.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.application import commands, live, resources, verification
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

NOW = resources._epoch('2026-09-16T10:00:00.000Z')
NOW_ISO = '2026-09-16T10:00:00.000Z'


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def decodes(monkeypatch):
    seen = []
    real = rows.decode

    def counting(cls, record):
        seen.append(cls)
        return real(cls, record)
    monkeypatch.setattr(rows, 'decode', counting)
    return seen


@pytest.fixture
def actors(db):
    def principal(kind, scopes):
        return Ref(kind, db.writer.execute(commands.register_principal, {
            'kind': kind, 'scopes': list(scopes)})['id'])
    return SimpleNamespace(
        user=principal('user_device', ('observe', 'control', 'approve', 'admin')),
        system=principal('system', ('system',)))


def _account(db, actors):
    return db.writer.execute(resources.register_account, {
        'actor': actors.user, 'harness_id': 'fake', 'label': 'A', 'auth_kind': 'api_key',
        'auth': {'ok': True, 'detail': 'the probe said so'}})['id']


def _snapshot(db, actors, account_id, *, window, pct, observed_at):
    at = resources._iso(observed_at)

    def run(tx, actor):
        tx.insert(entities.UsageSnapshot(id=ids.new_id('usage_snapshot'),
                                         account_id=account_id, window=window,
                                         utilisation_pct=pct, source='scripted',
                                         observed_at=at), actor=actor)
        tx.append(new_event('usage.observed', Ref('account', account_id), actor,
                            payload={'window': window, 'pct': pct, 'source': 'scripted'},
                            visibility='system'))
    db.writer.execute(run, {'actor': actors.system})


def test_a_chain_ends_at_a_handoff_row_that_is_gone(db):
    """live.py:48-51: `rows.get` returns None for a missing predecessor; the walk
    must stop there instead of raising AttributeError on `.entity`."""
    with db.read() as c:
        assert live.chain(c, SimpleNamespace(handoff_from='execution_gone')) == []


def test_latest_usage_decodes_one_snapshot_per_window_not_the_history(db, actors, decodes):
    """resources.py:191-197: the newest snapshot of each window, read through the
    (account_id, window) index with rowid DESC, not decoded from the whole history."""
    acc = _account(db, actors)
    for i in range(40):
        _snapshot(db, actors, acc, window='5h', pct=float(i), observed_at=NOW - 3600 + i)
    _snapshot(db, actors, acc, window='7d', pct=5.0, observed_at=NOW - 60)
    decodes.clear()
    with db.read() as c:
        got = resources.latest_usage(c, acc)
    assert got['windows'] == {'5h': 39.0, '7d': 5.0}
    assert decodes.count(entities.UsageSnapshot) <= 2


def test_the_verification_sweep_reads_only_the_running_rows(monkeypatch):
    """verification.py:474-479: the sweep asks the store for RUNNING rows only. A store
    that honours the predicate hands over one row; without it the sweep decodes all."""
    asked = []
    stored = [SimpleNamespace(entity=SimpleNamespace(id='v%d' % i, state=s, errors=0))
              for i, s in enumerate(['PASSED', 'PASSED', 'RUNNING', 'FAILED'])]

    class Tx:
        def where(self, cls, **eq):
            asked.append((cls, eq))
            return [r for r in stored if all(getattr(r.entity, k) == v for k, v in eq.items())]

    fired = []
    monkeypatch.setattr(verification, '_fire', lambda tx, cls, id_, *a, **k: fired.append(id_))
    assert verification.sweep(Tx(), actor=None) == ['v2']
    assert fired == ['v2']
    assert asked == [(entities.Verification, {'state': 'RUNNING'})]


@pytest.mark.xfail(strict=True, reason=(
    'OWNER (T-9418 F7): queries.events(limit=None) returns the whole log by its documented '
    'contract; tests/v1/contract/test_core_client.py:122-132 relies on it. Owner to rule.'))
def test_events_without_a_limit_hold_one_page_at_a_time(db, actors, monkeypatch):
    from archeus.infra.eventlog import outbox
    from archeus.core.application import queries

    def emit(tx, actor):
        tx.append(new_event('usage.observed', Ref('account', 'acc'), actor,
                            payload={}, visibility='system'))
    for _ in range(5):
        db.writer.execute(emit, {'actor': actors.system})
    monkeypatch.setattr(outbox, 'MAX_LIMIT', 2)
    with db.read() as c:
        assert len(queries.events(c)) <= outbox.MAX_LIMIT


def _raw_snapshot(db, actors, account_id, *, window, body):
    def run(tx, actor):
        tx.conn.execute('INSERT INTO usage_snapshots (id, account_id, window, version, created_at, '
                        'updated_at, created_by, updated_by, body) VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?)',
                        (ids.new_id('usage_snapshot'), account_id, window, NOW_ISO, NOW_ISO,
                         actor.id, actor.id, body))
    db.writer.execute(run, {'actor': actors.system})


def test_latest_usage_skips_a_snapshot_with_no_readable_or_far_future_observed_at(db, actors):
    acc = _account(db, actors)
    _snapshot(db, actors, acc, window='5h', pct=7.0, observed_at=NOW - 60)
    _raw_snapshot(db, actors, acc, window='5h', body='{}')
    _raw_snapshot(db, actors, acc, window='5h', body=json.dumps(
        {'utilisation_pct': 99.0, 'source': 'scripted', 'observed_at': '2099-01-01T00:00:00Z'}))
    _raw_snapshot(db, actors, acc, window='7d', body='{}')
    with db.read() as c:
        got = resources.latest_usage(c, acc)
    assert got['windows'] == {'5h': 7.0}
    assert got['observed_at'] == NOW - 60
