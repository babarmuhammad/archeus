"""T-3185: the orphan-effect clamp in retention.prune needs an age bound.

One `consumer_effects` row whose consumer has no cursor row (the crash window
between `_record_effect` and `_advance`, or a renamed/removed consumer) clamps
`through` to 0 forever: the only DELETE for that table sits behind that very
clamp, so the row never leaves and every later prune degrades to
`DELETE FROM events WHERE seq <= 0` while still reporting
`{'events': 0, 'through': 0}` as if the log were young. The cursor rule two
lines above already has the right bound — a consumer that has not moved for
RETIRED_DAYS stops holding the log — and an effect recorded before that same
instant is exactly as retired. The fix is `AND at >= ?` with `retired`
(retention.py:46-48).

The rig (fixture, seeders, readers and constants) is copied verbatim from
tests/v1/unit/test_gaps_infra_eventlog_retention.py — never import that file —
plus one raw-SQL backdater in the style of that file's `_key`.
"""

from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.domain import ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from archeus.infra.eventlog import consumers, outbox, retention

# the cursors are stamped with the wall clock, and the retired-consumer rule reads those
# stamps against `now`: a fixed far-off `now` would retire every consumer in the test
NOW = datetime.now(timezone.utc).replace(microsecond=0)
ACTOR = Ref('user_device', ids.new_id('principal'))
DAY = timedelta(days=1)


@pytest.fixture
def db():
    d = Database.open()               # ARCHEUS_HOME is the test's own (tests/v1/conftest.py)
    yield d
    d.close()


# ── seeding and reading, through the module's own seams ──

def _z(dt):
    """The envelope's `at` format (events.now_iso): UTC, milliseconds, `Z`."""
    return dt.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def _event(db, at):
    """Append one event whose `at` the test chooses; the writer assigns its seq."""
    def stamp(tx, **_):
        return tx.append(new_event('mission.created', Ref('mission', ids.new_id('mission')),
                                   ACTOR, at=at)).seq
    return db.writer.execute(stamp, {})


def _events(db, *ats):
    return [_event(db, at) for at in ats]


def _advance(db, name, seq):
    db.writer.execute(consumers._advance, {'name': name, 'seq': seq})


def _effect(db, name, seq):
    db.writer.execute(consumers._record_effect, {'name': name, 'seq': seq, 'result': 'ok'})


def _backdate(db, name, at):
    """Move a consumer's effect rows to a chosen instant, as the crash window and a
    long-dead consumer would leave them: `at` is what `_record_effect` wrote
    (`tx.now`, consumers.py:36-38), and this is the one raw-SQL update the file needs."""
    def cmd(tx, **_):
        tx.execute('UPDATE consumer_effects SET at = ? WHERE consumer = ?', (at, name))
    db.writer.execute(cmd, {})


def _seqs(db):
    with db.read() as r:
        return [x[0] for x in r.execute('SELECT seq FROM events ORDER BY seq')]


def _head(db):
    with db.read() as r:
        return outbox.head(r)


def _cursor(db, name):
    with db.read() as r:
        return consumers.cursor(r, name)


def _replay(db, cursor):
    with db.read() as r:
        return [e.seq for e in outbox.events_after(r, cursor)]


def _prune(db, **kw):
    return db.writer.execute(retention.prune, kw)


# ── the orphan-effect clamp and its age bound (retention.py:46-48) ──

def test_one_backdated_orphan_effect_does_not_stop_the_prune(db):
    """An orphan effect older than RETIRED_DAYS is exactly as retired as a cursor that
    stopped moving: it holds nothing (a consumer with effects and no cursor row reads
    cursor 0 and is already past what the window would delete), yet today it clamps
    every prune to 0 forever — the effects DELETE that could free it sits behind that
    clamp. Seed: three events older than the 180-day window and a fourth inside it
    (the cut is the window, `through == 3`, so the green answer is exact), `'ghost'`
    with effects for seqs 1-3 backdated 60 days (> RETIRED_DAYS), and no cursor row.
    Red today: `{'events': 0, 'through': 0}` and all four rows still there."""
    old = _z(NOW - timedelta(days=200))
    _events(db, old, old, old, _z(NOW - DAY))
    for n in (1, 2, 3):
        _effect(db, 'ghost', n)
    _backdate(db, 'ghost', _z(NOW - timedelta(days=60)))
    assert _cursor(db, 'ghost') == 0                  # an orphan: effects, no cursor row
    got = _prune(db, now=_z(NOW), keep_days=180)
    assert got == {'events': 3, 'through': 3, 'idempotency_keys': 0}
    assert _seqs(db) == [4]


def test_a_fresh_orphan_effect_still_holds_the_whole_log(db):
    """The clamp must survive its own fix: an effect at the writer's own `tx.now` is
    the crash between `_record_effect` and `_advance`, and the event it still owes may
    never be deleted (consumers.py promises re-delivery without re-running the
    handler). Same seed, nothing backdated → through 0, every event present, all four
    replayable. This is the case test_gaps_infra_eventlog_retention.py
    (:prune_never_deletes_an_event_an_effects_only_consumer_still_owes) protects;
    it passes today and must keep passing."""
    old = _z(NOW - timedelta(days=200))
    _events(db, old, old, old, _z(NOW - DAY))
    for n in (1, 2, 3):
        _effect(db, 'ghost', n)
    assert _prune(db, now=_z(NOW), keep_days=180) == {'events': 0, 'through': 0,
                                                      'idempotency_keys': 0}
    assert _seqs(db) == [1, 2, 3, 4]
    assert _replay(db, 0) == [1, 2, 3, 4]


def test_one_fresh_orphan_outweighs_every_backdated_one(db):
    """The bound is on the row, not on the aggregate: one fresh orphan effect among
    backdated ones still means a live consumer that might re-deliver, so the clamp
    must fire. `'ghost'` holds two effects, one backdated 60 days and one fresh →
    `through == 0` and nothing is deleted. Passes today and after the fix."""
    old = _z(NOW - timedelta(days=200))
    _events(db, old, old, old, _z(NOW - DAY))
    _effect(db, 'ghost', 1)
    _backdate(db, 'ghost', _z(NOW - timedelta(days=60)))
    _effect(db, 'ghost', 2)                           # fresh: this row alone holds the log
    assert _prune(db, now=_z(NOW), keep_days=180) == {'events': 0, 'through': 0,
                                                      'idempotency_keys': 0}
    assert _seqs(db) == [1, 2, 3, 4]


def test_a_consumer_with_a_cursor_row_is_unaffected_by_the_bound(db):
    """The new predicate reads orphans only: a consumer with a cursor row is held by
    the cursor rule (:43-45), not by the orphan clamp, and backdating its effects may
    not change that. `'slow'` advanced to 2 with one effect backdated 60 days → the
    prune stops at the cursor (through 2), exactly as it does today."""
    old = _z(NOW - timedelta(days=200))
    _events(db, old, old, old, _z(NOW - DAY))
    _advance(db, 'slow', 2)
    _effect(db, 'slow', 1)
    _backdate(db, 'slow', _z(NOW - timedelta(days=60)))
    got = _prune(db, now=_z(NOW), keep_days=180)
    assert (got['events'], got['through']) == (2, 2)
    assert _seqs(db) == [3, 4]
    assert _cursor(db, 'slow') == 2
