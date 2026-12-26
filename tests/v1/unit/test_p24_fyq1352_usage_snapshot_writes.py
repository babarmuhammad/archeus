"""P24 fyq1352 (triage-qwen-r65-1340 T-2675 F4, T-2677 F5, T-2683 F2 and F5; triage-fyq1352):
the snapshot error and note lanes read the bound homes at most once per snapshot and scrub
the shape too; a replayed older reading is not written again on every poll.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import resources as R
from archeus.core.homes import Homes, scrub_shape
from archeus.core.redact import redact
from v1.unit.test_gaps_core_application_resources import (  # noqa: F401  (fixtures)
    HARNESS, NOW, account, actors, db, do, read, snapshot_row)


class _Adapter:
    def __init__(self, id_, answer):
        self.id = id_
        self.answer = answer

    def capabilities(self, ref):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def _entry(id_, harness='h'):
    return {'id': id_, 'ref': None, 'harness': harness, 'home_ref': None}


def _homes(monkeypatch, calls):
    def bound(conn, live):
        calls.append(live)
        return Homes(registered_homes=['C:/Users/alice'], shorts=lambda p: None)
    monkeypatch.setattr(R, 'bound_homes', bound)


# (1) one homes read per snapshot, shared by the error and note lanes

def test_the_homes_are_read_once_for_all_failing_and_noted_accounts(monkeypatch):
    calls = []
    _homes(monkeypatch, calls)
    ok = SimpleNamespace(models=['m'], models_note='a note', usage_measures=[])
    accounts = [_entry('a', 'h'), _entry('b', 'h'), _entry('c', 'g')]
    adapters = [_Adapter('h', RuntimeError('boom')), _Adapter('g', ok)]
    hs = [{'id': 'h', 'installed': True}, {'id': 'g', 'installed': True}]
    R._account_offers(accounts, adapters, hs, conn=object())
    assert len(calls) == 1


# (2) the homes branch of _probe_reason and the note scrub also apply the shape scrub

def test_probe_reason_scrubs_an_unregistered_home_shape(monkeypatch):
    _homes(monkeypatch, [])
    tx = SimpleNamespace(conn=object(), live=(None, []))
    detail = 'login refused for C:/Users/bob/acct'
    assert R._probe_reason(tx, {'detail': detail}) == scrub_shape(redact(detail))


def test_a_success_note_scrubs_an_unregistered_home_shape(monkeypatch):
    _homes(monkeypatch, [])
    note = 'config read from C:/Users/bob/.claude'
    assert R._note_text(note, object(), (None, [])) == scrub_shape(redact(note))


# (3) a feed reading older than its window is unknown: already true on base (fyq1320)

def test_a_fed_reading_older_than_its_window_is_unknown_on_base(db, actors):
    acc = account(db, actors)

    class _Feed:
        def read(self, info):
            return {'windows': {'5h': 40.0}, 'resets_at': {}, 'observed_at': NOW - 6 * 3600,
                    'source': 'feed'}
    out, _ = read(db, R._registered, {HARNESS}, _Feed(), NOW)
    assert next(e for e in out if e['id'] == acc)['usage'] is None


# (4) a reading whose stamp is older than the stored one is not written again on every poll

def _rows(db, acc):
    with db.read() as c:
        return c.execute('SELECT COUNT(*) FROM usage_snapshots WHERE account_id = ?',
                         (acc,)).fetchone()[0]


def test_a_steady_reading_adds_no_rows(db, actors):
    acc = account(db, actors)
    rd = {'windows': {'5h': 10.0}, 'resets_at': {}, 'observed_at': NOW + 100, 'source': 'scripted'}
    do(db, R.observe, actor=actors.system, readings={acc: rd})
    before = _rows(db, acc)
    do(db, R.observe, actor=actors.system, readings={acc: rd})
    assert _rows(db, acc) == before


@pytest.mark.xfail(strict=True, reason='OWNER: a steady window is re-stamped on every poll '
                   'once its stamp is past STALE_S (one row per poll per window); recommend '
                   'restamping at most once per window length and pruning old rows')
def test_a_steady_window_polled_every_ten_minutes_does_not_add_a_row_per_poll(db, actors):
    acc = account(db, actors)
    for t in range(0, 6001, 600):
        do(db, R.observe, actor=actors.system,
           readings={acc: {'windows': {'5h': 10.0}, 'resets_at': {}, 'observed_at': NOW + t,
                           'source': 'scripted'}})
    assert _rows(db, acc) <= 2


@pytest.mark.xfail(strict=True, reason='OWNER: a replayed older reading with a different value '
                   'is re-inserted on every poll (test_the_same_reading_inside_the_staleness_window'
                   '_is_not_news pins "a different value is always news"); recommend skipping a '
                   'value already stored for that window and stamp, found by a history lookup')
def test_a_replayed_older_reading_is_not_written_again_on_each_poll(db, actors):
    acc = account(db, actors)
    newer = {'windows': {'5h': 40.0}, 'resets_at': {}, 'observed_at': NOW + 100, 'source': 'scripted'}
    older = {'windows': {'5h': 50.0}, 'resets_at': {}, 'observed_at': NOW + 50, 'source': 'scripted'}
    do(db, R.observe, actor=actors.system, readings={acc: newer})
    before = _rows(db, acc)
    do(db, R.observe, actor=actors.system, readings={acc: older})
    do(db, R.observe, actor=actors.system, readings={acc: older})
    assert _rows(db, acc) == before
