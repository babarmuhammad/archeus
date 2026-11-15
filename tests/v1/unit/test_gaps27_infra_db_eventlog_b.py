"""T-2115: gap probes on the infra db writer (archeus/infra/db/writer.py), the
persistence primitives the existing gap files leave open.

Probes, highest risk first:
- P1 writer.py:99-102 request_hash dumps with the default allow_nan=True, so a keyed
  argument that is NaN or Infinity is hashed and accepted, although writer.py:362-363
  says keyed arguments are checked as JSON on this thread. Reachable: api/server.py:413
  parses bodies with json.loads and no parse_constant (strict xfail).
- P2 writer.py:271-272 (transition) and writer.py:200-201 (update) compare
  expected_version with `!=`, so True and 1.0 equal version 1 and the write runs. The
  API schema and the application layer refuse a bool first, so this is latent at the
  persistence primitive (strict xfails).
- P3 transition and update: when the event append fails after the row write, the row
  keeps its old state, version and fields (pass pins). Create is already pinned by
  tests/v1/integration/test_writer.py:65.

Already pinned elsewhere, not repeated: insert_token and revoke_tokens skip the
UnrecordedMutation rule and the insert_token principal check (test_gaps24_db_writer_a.py);
the TTL, busy BEGIN and writer shutdown (test_gaps_infra_db_writer.py); the proof and
closed-writer paths (test_gaps24_db_writer_a.py).

Real SQLite files under tmp_path, the real writer thread, no network and no real home.
"""

import pytest

from archeus.core.application import commands
from archeus.core.domain import entities
from archeus.core.domain import events as ev
from archeus.core.domain import ids
from archeus.core.domain.values import Ref
from archeus.infra.db import connection, migrate, rows, writer

WAIT = 10


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    path = str(tmp_path / 'probe.db')
    conn = connection.connect(path)
    migrate.migrate(conn)
    conn.close()
    w = writer.Writer(lambda: connection.connect(path))
    yield w, path
    w.close(timeout=WAIT)


@pytest.fixture
def actor():
    return Ref('user_device', ids.new_id('principal'))


def _new_mission(w, path, actor):
    w.execute(commands.create_mission,
              {'actor': actor, 'title': 'M', 'objective': 'o'}, timeout=WAIT)
    c = connection.connect(path, readonly=True)
    try:
        return c.execute('SELECT id FROM missions').fetchone()[0]
    finally:
        c.close()


def _mission(path, mid):
    c = connection.connect(path, readonly=True)
    try:
        return rows.get(c, entities.Mission, mid)
    finally:
        c.close()


def _count_events(path, etype):
    c = connection.connect(path, readonly=True)
    try:
        return c.execute('SELECT COUNT(*) FROM events WHERE type = ?', (etype,)).fetchone()[0]
    finally:
        c.close()


def _move(tx, *, actor, mission_id, expected_version=None):
    tx.transition(entities.Mission, mission_id, 'UNDERSTANDING', actor=actor,
                  reason='probe', expected_version=expected_version)
    return 'moved'


def _edit(tx, *, actor, mission_id, expected_version=None):
    tx.update(entities.Mission, mission_id, {'context_package_id': ids.new_id('context_package')},
              actor=actor, expected_version=expected_version)
    tx.append(ev.new_event('mission.updated', Ref('mission', mission_id), actor))
    return 'edited'


def _append_fails(monkeypatch):
    def boom(self, event):
        raise OSError('injected: append after the row write')
    monkeypatch.setattr(writer.Tx, 'append', boom)


# ── P3: the row write and its event commit together or not at all ───────────


def test_a_failed_append_after_a_transition_keeps_the_old_state_and_version(db, actor,
                                                                           monkeypatch):
    w, path = db
    mid = _new_mission(w, path, actor)
    before = _mission(path, mid)
    _append_fails(monkeypatch)
    with pytest.raises(OSError, match='injected'):
        w.execute(_move, {'actor': actor, 'mission_id': mid}, timeout=WAIT)
    after = _mission(path, mid)
    assert (after.entity.state, after.version) == (before.entity.state, before.version)
    assert _count_events(path, 'mission.state_changed') == 0


def test_a_failed_append_after_an_update_keeps_the_old_fields_and_version(db, actor,
                                                                         monkeypatch):
    w, path = db
    mid = _new_mission(w, path, actor)
    before = _mission(path, mid)
    _append_fails(monkeypatch)
    with pytest.raises(OSError, match='injected'):
        w.execute(_edit, {'actor': actor, 'mission_id': mid}, timeout=WAIT)
    after = _mission(path, mid)
    assert after.version == before.version
    assert after.entity.context_package_id is None
    assert _count_events(path, 'mission.updated') == 0


# ── P1: a keyed argument must be JSON, NaN and Infinity are not ─────────────


@pytest.mark.xfail(strict=True, reason="writer.py:99-102 request_hash uses json.dumps with "
                   "the default allow_nan=True, so a NaN or Infinity keyed argument is hashed "
                   "and the command runs, although writer.py:362-363 says keyed arguments are "
                   "checked as JSON here; api/server.py:413 json.loads accepts them")
@pytest.mark.parametrize('value', [float('nan'), float('inf')], ids=['nan', 'inf'])
def test_a_keyed_argument_that_is_not_json_is_refused_before_the_command_runs(db, value):
    w, _path = db
    ran = []

    def probe(tx, *, x):
        ran.append(x)
        return {'ok': True}

    with pytest.raises(ValueError):
        w.execute(probe, {'x': value}, idempotency_key='probe-key', timeout=WAIT)
    assert ran == []


# ── P2: expected_version is an integer, and a bool or 1.0 is not version 1 ──


@pytest.mark.xfail(strict=True, reason="writer.py:271-272 transition compares "
                   "`expected_version != row.version`, so True and 1.0 equal version 1 and the "
                   "move runs; the API schema and application layer refuse a bool first, so "
                   "this is latent at the persistence primitive")
@pytest.mark.parametrize('expected', [True, 1.0], ids=['bool', 'float'])
def test_a_non_integer_expected_version_refuses_a_transition(db, actor, expected):
    w, path = db
    mid = _new_mission(w, path, actor)
    before = _mission(path, mid).entity.state
    with pytest.raises((writer.VersionConflict, TypeError, ValueError)):
        w.execute(_move, {'actor': actor, 'mission_id': mid, 'expected_version': expected},
                  timeout=WAIT)
    assert _mission(path, mid).entity.state == before


@pytest.mark.xfail(strict=True, reason="writer.py:200-201 update compares "
                   "`expected_version != row.version`, so True equals version 1 and the edit "
                   "runs; the API schema and application layer refuse a bool first, so this is "
                   "latent at the persistence primitive")
def test_a_bool_expected_version_refuses_an_update(db, actor):
    w, path = db
    mid = _new_mission(w, path, actor)
    with pytest.raises((writer.VersionConflict, TypeError, ValueError)):
        w.execute(_edit, {'actor': actor, 'mission_id': mid, 'expected_version': True},
                  timeout=WAIT)
    assert _mission(path, mid).entity.context_package_id is None
