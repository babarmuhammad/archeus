"""fyq1320 (triage-qwen-r64-1311 T-2668 F2, F3, F4, F6): a feed reading gets the same age
check as a stored one; a reading with any expired window is unknown, not its newest
windows; `observe` re-stamps each window on its own; the accounts view applies the
routing's age check.

The clock is injected (`now=`), so nothing sleeps and nothing reads the wall clock.
"""

from archeus.core.application import resources
from archeus.core.domain import entities
from archeus.core.routing import router as R
from archeus.infra.db import rows
from v1.unit.test_gaps_core_application_resources import (  # noqa: F401  (fixtures)
    HARNESS, NOW, account, actors, db, do, read, snapshot_row)

HOUR = 3600


class _Feed:
    def __init__(self, reading):
        self.reading = reading

    def read(self, info):
        return self.reading


def _entry(db, acc, reading=None):
    out, _ = read(db, resources._registered, {HARNESS}, _Feed(reading), NOW)
    return next(e for e in out if e['id'] == acc)


def _feed(windows, at):
    return {'windows': windows, 'resets_at': {}, 'observed_at': at, 'source': 'feed'}


# F2: the feed reading is the one routing uses, so it is age-checked too

def test_a_feed_reading_older_than_its_window_is_unknown(db, actors):
    acc = account(db, actors)
    assert _entry(db, acc, _feed({'5h': 40.0}, NOW - 6 * HOUR))['usage'] is None


def test_a_fresh_feed_reading_still_counts(db, actors):
    acc = account(db, actors)
    assert _entry(db, acc, _feed({'5h': 40.0}, NOW - HOUR))['usage']['windows'] == {'5h': 40.0}


# F3: one expired window makes the whole reading incomplete

def test_a_reading_with_one_expired_window_is_unknown(db, actors):
    acc = account(db, actors)
    snapshot_row(db, actors, acc, window='5h', pct=95.0, observed_at=NOW - 6 * HOUR)
    snapshot_row(db, actors, acc, window='7d', pct=10.0, observed_at=NOW - HOUR)
    assert _entry(db, acc)['usage'] is None


def test_a_reading_with_one_expired_window_is_fallback_only(db, actors):
    acc = account(db, actors)
    snapshot_row(db, actors, acc, window='5h', pct=95.0, observed_at=NOW - 6 * HOUR)
    snapshot_row(db, actors, acc, window='7d', pct=10.0, observed_at=NOW - HOUR)
    c = {'_a': _entry(db, acc)}
    why = R._allocation(c, {'subject': 'task', 'size': 'S'}, {})
    assert why == 'no readable usage window and no budget: used only as a fallback'
    assert c['fallbackable'] is True


# F4: observe re-stamps a steady window while another window moves

def test_a_steady_window_is_re_stamped_while_another_moves(db, actors):
    acc = account(db, actors)
    for t in range(0, 601, 100):
        do(db, resources.observe, actor=actors.system,
           readings={acc: {'windows': {'5h': 10.0, '7d': 20.0 + t}, 'resets_at': {},
                           'observed_at': NOW + t, 'source': 'scripted'}})
    with db.read() as c:
        got = resources.latest_usage(c, acc)
    assert got['window_at']['5h'] >= NOW + 500


# F6: the accounts view and the router agree on an expired reading

def _view_usage(db, acc):
    with db.read() as c:
        row = rows.get(c, entities.Account, acc)
        return resources.account_view(c, row, work=[], now=NOW, counts={})['usage']


def test_the_accounts_view_shows_an_expired_reading_as_unknown(db, actors):
    acc = account(db, actors)
    snapshot_row(db, actors, acc, window='5h', pct=40.0, observed_at=NOW - 6 * HOUR)
    assert _view_usage(db, acc) is None


def test_the_accounts_view_shows_a_fresh_reading(db, actors):
    acc = account(db, actors)
    snapshot_row(db, actors, acc, window='5h', pct=40.0, observed_at=NOW - HOUR)
    assert _view_usage(db, acc)['windows'] == {'5h': 40.0}
