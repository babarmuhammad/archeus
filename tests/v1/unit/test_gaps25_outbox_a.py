"""T-1747: branches of archeus/infra/eventlog/outbox.py and retention.py that no test pins.

Most of the list the card asks for is already pinned, so it is not repeated here:
page-boundary skip or repeat, a cursor below the floor, retention passing a consumer,
head and floor on an empty log and a malformed cursor are covered by
tests/v1/unit/test_gaps_infra_eventlog_outbox.py (g1-g15),
tests/v1/unit/test_gaps_infra_eventlog_retention.py,
tests/v1/unit/test_gaps3_infra_eventlog_outbox.py (t1-t10) and
tests/v1/integration/test_eventlog.py. The four probes left, with the source line each
one reaches:

  p1  outbox.py:46-47        a stored payload that is valid JSON but not an object (a
                             list, a number, a string) is refused with ValueError ... pass
  p2  outbox.py:49 with      a stored cause_chain that is a JSON object whose keys are
      events.py:201-202      ULIDs is read as a chain of its keys and accepted: tuple(dict)
                             yields the keys and every key is a ULID. Fail-closed says
                             refuse. strict xfail, defect at outbox.py:49 / events.py:201
  p3  outbox.py:49 scalar    a cause_chain that is a JSON scalar fails the read, it is not
                             turned into a chain ........................................ pass
  p4  retention.py:33-35     an effects-only consumer holds the prune only until its
                             cursor row exists; once it has taken the events, the next
                             prune reclaims exactly what it passed ..................... pass
  p5  retention.py:35 vs     a prune held back by an effects-only consumer (through=0)
      retention.py:38-39     still expires idempotency keys past their TTL ............ pass

The rows are real `events` rows written with raw SQL through the writer (as in
test_gaps3_infra_eventlog_outbox.py), so the decode path is the real one. The retention
probes use real commands and the module's own consumers seams. Every instant is a
wall-clock instant: prune runs two days after now with keep_days=0, so the whole log is
outside the window, and the effects the test writes (stamped with now) fall inside the
30-day retired window the orphan guard reads. A crash is injected through the same `consumers._advance` seam
the existing tests monkeypatch. Nothing sleeps, spawns or touches a host path; all files
are SQLite under the test's own ARCHEUS_HOME.
"""

import json
from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.application import commands
from archeus.core.domain import ids
from archeus.core.domain.events import REGISTRY
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from archeus.infra.eventlog import consumers, outbox, retention

LATER = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
OLD = '2001-01-01T00:00:00.000Z'
COLUMNS = ('id', 'type', 'at', 'actor_kind', 'actor_id', 'cause_chain', 'subject_kind',
           'subject_id', 'workspace_id', 'project_id', 'visibility', 'payload')


def _row(over=None):
    etype = 'mission.created'
    kind = REGISTRY[etype][1]
    r = {'id': ids.new_ulid(), 'type': etype, 'at': OLD, 'actor_kind': 'system',
         'actor_id': ids.new_id('principal'), 'cause_chain': '[]', 'subject_kind': kind,
         'subject_id': ids.new_id(kind), 'workspace_id': ids.GLOBAL_WORKSPACE,
         'project_id': None, 'visibility': REGISTRY[etype][2], 'payload': '{"n": 1}'}
    r.update(over or {})
    return r


def _insert(tx, *, rows):
    sql = 'INSERT INTO events (%s) VALUES (%s)' % (
        ','.join(COLUMNS), ','.join('?' * len(COLUMNS)))
    for r in rows:
        tx.execute(sql, [r[c] for c in COLUMNS])


def _key(tx, **_):
    tx.execute('INSERT INTO idempotency_keys (key, command, actor, request_hash, response,'
               ' created_at) VALUES (?, ?, ?, ?, ?, ?)',
               ('old-key', 'test.cmd', ids.new_id('principal'), 'hash', '"ok"', OLD))


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def actor():
    return Ref('user_device', ids.new_id('principal'))


@pytest.fixture
def new_mission(db, actor):
    def make():
        return db.writer.execute(commands.create_mission,
                                 {'actor': actor, 'title': 'M', 'objective': 'o'})
    return make


def _put_raw(db, *over):
    db.writer.execute(_insert, {'rows': [_row(o) for o in over]})


def _refused(db, exc, match=None, seq=1):
    """Row *seq* is refused by decode and left out of the page, never invented (Q422)."""
    with db.read() as conn:
        row = conn.execute('SELECT * FROM events WHERE seq = ?', (seq,)).fetchone()
        with pytest.raises(exc, match=match):
            outbox.decode(row)
        events, last, _ = outbox.page_after(conn, seq - 1, limit=1)
    assert (events, last) == ([], seq)


def _after(db, cursor, **kw):
    with db.read() as conn:
        return outbox.events_after(conn, cursor, **kw)


def _prune(db, **kw):
    return db.writer.execute(retention.prune, kw)


def _seqs(db):
    with db.read() as r:
        return [x[0] for x in r.execute('SELECT seq FROM events ORDER BY seq')]


def _keys(db):
    with db.read() as r:
        return sorted(x[0] for x in r.execute('SELECT key FROM idempotency_keys'))


# ── p1: a payload that is JSON but not an object is refused ───────────────────────


@pytest.mark.parametrize('payload', ['[1]', '5', '"text"'],
                         ids=['list', 'number', 'string'])
def test_p1_a_non_object_payload_is_refused_on_read(db, payload):
    # outbox.py:46-47. gaps t10 covers `null` only; the other JSON non-objects reach the
    # same guard and must not be handed to Event as a payload.
    _put_raw(db, {'payload': payload})
    _refused(db, ValueError, 'must be an object')


# ── p2 and p3: a stored cause_chain must be a chain ───────────────────────────────


def test_p2_a_cause_chain_stored_as_an_object_is_refused(db):
    _put_raw(db, {'cause_chain': json.dumps({ids.new_ulid(): 1})})
    _refused(db, ValueError)


def test_p3_a_cause_chain_that_is_a_json_scalar_fails_the_read(db):
    # tuple(5) raises TypeError: the read fails, it does not invent a chain.
    _put_raw(db, {'cause_chain': '5'})
    _refused(db, (TypeError, ValueError))


# ── p4 and p5: retention while an effects-only consumer is pending ────────────────


def test_p4_an_effects_only_consumer_stops_holding_retention_once_it_has_its_cursor(
        db, new_mission, monkeypatch):
    # retention.py:33-35 holds the prune (through=0) while consumer_effects names a
    # consumer with no cursor row. Once a delivery gives that consumer its cursor row,
    # the clamp takes over again and the prune reclaims the events it has passed.
    made = [new_mission()['seq'] for _ in range(3)]
    real = consumers._advance

    def crash(tx, **kw):
        raise OSError('injected: died after the effect, before the cursor')
    monkeypatch.setattr(consumers, '_advance', crash)
    with pytest.raises(OSError):
        consumers.deliver(db, 'owed', lambda e: 'ok')
    monkeypatch.setattr(consumers, '_advance', real)
    assert _prune(db, now=LATER, keep_days=0)['events'] == 0      # held
    assert consumers.deliver(db, 'owed', lambda e: 'ok') == 3
    got = _prune(db, now=LATER, keep_days=0)
    assert got == {'events': 3, 'through': made[-1], 'idempotency_keys': 0}
    assert _seqs(db) == []


def test_p5_a_held_prune_still_expires_old_idempotency_keys(db, new_mission, monkeypatch):
    # retention.py:35 sets through=0, and the key expiry at :38-39 is a separate
    # statement: the hold on events must not keep an expired key alive.
    new_mission()
    real = consumers._advance

    def crash(tx, **kw):
        raise OSError('injected: died after the effect, before the cursor')
    monkeypatch.setattr(consumers, '_advance', crash)
    with pytest.raises(OSError):
        consumers.deliver(db, 'owed', lambda e: 'ok')
    monkeypatch.setattr(consumers, '_advance', real)
    db.writer.execute(_key, {})
    assert _keys(db) == ['old-key']
    got = _prune(db, now=LATER, keep_days=0)
    assert got == {'events': 0, 'through': 0, 'idempotency_keys': 1}
    assert _keys(db) == []
