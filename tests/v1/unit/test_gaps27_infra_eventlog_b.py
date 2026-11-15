"""T-2179: probes of archeus/infra/eventlog/{outbox,consumers,retention}.py for rows a real
database can hold. The existing pins (test_gaps_infra_eventlog_*, test_gaps3_infra_eventlog_*,
test_gaps25_outbox_a, test_gaps27_infra_eventlog_backup_a, tests/v1/integration/test_eventlog.py)
already cover the cursor offsets, the floor and ahead refusals, the Hold and effects ordering,
the clamp, the window edges and the never-ran consumer (xfail). Not repeated here.

  t1  consumers.py:118-120 + outbox.py:44-45  a poison row (unknown type) at the head of the
      page: deliver raises ValueError, no handler runs, cursor stays at 0 ........... pass
  t2  consumers.py:116-134  a poison row after a delivered prefix: the cursor parks in front
      of the row, the prefix is recorded once, the next pass raises ............... pass
  t3  outbox.py:45 json.loads('')  an empty stored payload (NOT NULL allows '') fails the
      deliver with ValueError, no effect is written, the cursor does not pass it ... pass
  t4  retention.py:170-182  prune removes a row only the decoder refuses (unknown type),
      because it never decodes what it deletes ..................................... pass
  t5  consumers.py:127-128  one consumer's Hold leaves another consumer's cursor and effects
      exactly where its own deliver put them ........................................ pass
  t6  consumers.py:126  a non-Hold handler crash in one consumer does not stop another
      consumer on the same log from delivering all of it ............................ pass
  x1  consumers.py:118-120 + outbox.py:67-68  xfail(strict): the readable events before a
      poison row in the same page never reach the handler; the page is read all-or-nothing

Rows are real `events` rows (raw SQL through the writer, as in test_gaps25_outbox_a.py) or
real commands (commands.create_mission). Every instant is a literal. Nothing sleeps, spawns or
touches a host path; the database is the test's own SQLite under ARCHEUS_HOME.
"""

import pytest

from archeus.core.application import commands
from archeus.core.domain import ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from archeus.infra.eventlog import consumers, outbox, retention

OLD = '2000-01-01T00:00:00.000Z'
FUTURE = '2099-01-01T00:00:00.000Z'
COLUMNS = ('id', 'type', 'at', 'actor_kind', 'actor_id', 'cause_chain', 'subject_kind',
           'subject_id', 'workspace_id', 'project_id', 'visibility', 'payload')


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
    def make(title='M'):
        return db.writer.execute(commands.create_mission,
                                 {'actor': actor, 'title': title, 'objective': 'o'})
    return make


# ── seeding a row the writer would never write, as a newer or damaged version could ──

def _insert(tx, *, row):
    sql = 'INSERT INTO events (%s) VALUES (%s)' % (','.join(COLUMNS), ','.join('?' * len(COLUMNS)))
    return tx.execute(sql, [row[c] for c in COLUMNS]).lastrowid


def _raw(db, *, etype='future.kind', payload='{"n": 1}'):
    """A complete events row. `etype` is unregistered by default: what a newer Archeus
    writes into the same home. Returns the seq the row was given."""
    row = {'id': ids.new_ulid(), 'type': etype, 'at': OLD, 'actor_kind': 'system',
           'actor_id': ids.new_id('principal'), 'cause_chain': '[]', 'subject_kind': 'mission',
           'subject_id': ids.new_id('mission'), 'workspace_id': ids.GLOBAL_WORKSPACE,
           'project_id': None, 'visibility': 'system', 'payload': payload}
    return db.writer.execute(_insert, {'row': row})


def _seqs(db):
    with db.read() as r:
        return [x[0] for x in r.execute('SELECT seq FROM events ORDER BY seq')]


def _cursor(db, name):
    with db.read() as r:
        return consumers.cursor(r, name)


def _effects(db, name):
    with db.read() as r:
        return [x[0] for x in r.execute('SELECT event_seq FROM consumer_effects WHERE consumer = ?'
                                        ' ORDER BY event_seq', (name,))]


def _ok(e):
    return 'ok'


# ── t1: a poison row at the head of the page ──────────────────────────────────────

def test_a_poison_row_at_the_head_hands_the_handler_nothing_and_the_cursor_stays(db):
    # consumers.py:118 reads the page; outbox.py:45 + events.py:206 refuse the unregistered
    # type. The raise leaves deliver before any handler call or effect, so the cursor is 0.
    poison = _raw(db)
    seen = []
    with pytest.raises(ValueError, match='unregistered event type'):
        consumers.deliver(db, 'c', lambda e: seen.append(e.seq) or 'ok')
    assert seen == []
    assert _cursor(db, 'c') == 0
    assert _effects(db, 'c') == []
    assert _seqs(db) == [poison]               # the row is still there, unread


# ── t2: a poison row after a delivered prefix ─────────────────────────────────────

def test_the_cursor_parks_in_front_of_a_row_the_reader_cannot_decode(db, new_mission):
    # The first pass takes exactly the readable prefix (limit = its size). The second pass's
    # page starts at the prefix's last seq and holds the poison row: it raises, records
    # nothing, and the cursor stays on the last good event, never past the row.
    new_mission()
    good = _seqs(db)
    _raw(db)
    seen = []
    assert consumers.deliver(db, 'c', lambda e: seen.append(e.seq) or 'ok',
                             limit=len(good)) == len(good)
    assert seen == good and _cursor(db, 'c') == good[-1]
    with pytest.raises(ValueError):
        consumers.deliver(db, 'c', lambda e: seen.append(e.seq) or 'ok')
    assert seen == good                        # no re-run, nothing new reached the handler
    assert _cursor(db, 'c') == good[-1]
    assert _effects(db, 'c') == good


# ── t3: an empty stored payload ───────────────────────────────────────────────────

def test_an_empty_stored_payload_fails_the_deliver_and_records_no_effect(db):
    # payload is NOT NULL, so '' is storable (0001_init.sql:90); json.loads('') raises a
    # ValueError (JSONDecodeError), the controlled refusal, not an invented empty object.
    poison = _raw(db, etype='mission.created', payload='')
    seen = []
    with pytest.raises(ValueError):
        consumers.deliver(db, 'c', lambda e: seen.append(e.seq) or 'ok')
    assert seen == [] and _cursor(db, 'c') == 0 and _effects(db, 'c') == []
    assert _seqs(db) == [poison]


# ── t4: retention removes what the decoder refuses ────────────────────────────────

def test_retention_removes_a_row_the_reader_refuses_because_it_never_decodes(db):
    # retention.py:170-178 works on SQL and seq bounds only; it never builds an Event, so an
    # unregistered-type row past the window is removed like any other.
    poison = _raw(db)
    got = db.writer.execute(retention.prune, {'now': FUTURE, 'keep_days': 0})
    assert (got['events'], got['through']) == (1, poison)
    assert _seqs(db) == []


# ── t5: one consumer's Hold does not touch another consumer ───────────────────────

def test_one_consumers_hold_leaves_another_consumers_cursor_and_effects_alone(db, new_mission):
    new_mission()
    new_mission()
    seqs = _seqs(db)
    held_at = seqs[1]

    def stop_at_second(e):
        if e.seq == held_at:
            raise consumers.Hold
        return 'ok'

    assert consumers.deliver(db, 'stuck', stop_at_second) == 1
    assert consumers.deliver(db, 'free', _ok) == len(seqs)
    assert _cursor(db, 'stuck') == seqs[0] and _effects(db, 'stuck') == [seqs[0]]
    assert _cursor(db, 'free') == seqs[-1] and _effects(db, 'free') == seqs


# ── t6: a handler crash in one consumer does not stop another ─────────────────────

def test_a_handler_crash_in_one_consumer_leaves_another_consumer_delivering(db, new_mission):
    new_mission()
    new_mission()
    seqs = _seqs(db)

    def crash(e):
        raise RuntimeError('handler bug')

    with pytest.raises(RuntimeError, match='handler bug'):
        consumers.deliver(db, 'broken', crash)
    seen = []
    assert consumers.deliver(db, 'other', lambda e: seen.append(e.seq) or 'ok') == len(seqs)
    assert seen == seqs
    assert _cursor(db, 'broken') == 0 and _effects(db, 'broken') == []


# ── x1: readable events before a poison row are starved ───────────────────────────

@pytest.mark.xfail(strict=True, reason="consumers.py:118-120 + outbox.py:67-68 the page is "
                   "read all-or-nothing: one unregistered row at seq N makes deliver raise "
                   "before the handler sees the readable events before N, though they are "
                   "in order and deliverable")
def test_readable_events_before_a_poison_row_reach_the_handler_first(db, new_mission):
    # A newer version wrote the poison row while this Core was down; on restart the
    # readable prefix of the same page is never handed out. Expected: the prefix is
    # delivered and recorded, then the raise happens at the row, with the cursor in front.
    new_mission()
    before = _seqs(db)
    _raw(db)
    seen = []
    with pytest.raises(ValueError):
        consumers.deliver(db, 'c', lambda e: seen.append(e.seq) or 'ok')
    assert seen == before
    assert _cursor(db, 'c') == before[-1]
