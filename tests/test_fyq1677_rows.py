import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BROKEN = '{"secret": "SECRET-PAYLOAD-XYZ"'


@pytest.fixture
def db(monkeypatch, tmp_path):
    from archeus.infra.db import Database
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def new_mission(db):
    from archeus.core.application import commands
    from archeus.core.domain import ids
    from archeus.core.domain.values import Ref
    actor = Ref('user_device', ids.new_id('principal'))

    def make():
        return db.writer.execute(commands.create_mission,
                                 {'actor': actor, 'title': 'M', 'objective': 'o'})
    return make


def _break_payload(tx, *, seq):
    tx.execute("UPDATE events SET payload = ? WHERE seq = ?", (BROKEN, seq))


def _seqs(db, cursor=0, limit=None):
    from archeus.infra.eventlog import outbox
    with db.read() as r:
        kw = {} if limit is None else {'limit': limit}
        return [e.seq for e in outbox.events_after(r, cursor, **kw)]


def _three_missions_with_poison_in_the_middle(db, new_mission):
    for _ in range(3):
        new_mission()
    db.writer.execute(_break_payload, {'seq': 2})


# Q422: a row that cannot be decoded is skipped, not allowed to fail the page.

def test_events_after_skips_a_poison_row_and_keeps_the_good_rows_around_it(
        db, new_mission, caplog):
    _three_missions_with_poison_in_the_middle(db, new_mission)
    with caplog.at_level(logging.WARNING, logger='archeus.infra.eventlog.outbox'):
        assert _seqs(db) == [1, 3]
    skipped = [r for r in caplog.records if 'skipped event seq 2' in r.getMessage()]
    assert len(skipped) == 1
    assert 'SECRET-PAYLOAD-XYZ' not in caplog.text


def test_the_sse_stream_delivers_the_rows_around_a_poison_row_and_moves_on(
        db, new_mission, monkeypatch):
    from archeus.api import sse
    _three_missions_with_poison_in_the_middle(db, new_mission)
    monkeypatch.setattr(sse.Streams, '_still_valid', lambda self, token_hash: True)

    class _Req:
        token_hash = None
        principal = {'device_id': 'dev-1'}
        connection = None

        def __init__(self):
            self.out = []

        def write(self, data):
            self.out.append(data)

        def origin_holds(self):
            return True

    req = _Req()
    streams = sse.Streams(
        db, heartbeat_s=0.01,
        stopping=lambda: any(b'id: 3\n' in w for w in req.out))
    stream = sse._Stream('dev-1')
    reason = streams._loop(req, stream, 0, sse.narrowing())
    body = b''.join(req.out)
    assert reason == 'core_stopping'
    assert b'id: 1\n' in body and b'id: 3\n' in body
    assert b'id: 2\n' not in body
    assert b'cursor_expired' not in body


def test_the_sse_stream_moves_past_a_page_that_is_all_poison(db, new_mission, monkeypatch):
    from archeus.api import sse
    from archeus.infra.eventlog import outbox
    for _ in range(3):
        new_mission()
    db.writer.execute(_break_payload, {'seq': 1})
    db.writer.execute(_break_payload, {'seq': 2})
    monkeypatch.setattr(outbox, 'MAX_LIMIT', 2)
    monkeypatch.setattr(sse.Streams, '_still_valid', lambda self, token_hash: True)

    class _Req:
        token_hash = None
        principal = {'device_id': 'dev-1'}
        connection = None

        def __init__(self):
            self.out = []

        def write(self, data):
            self.out.append(data)

        def origin_holds(self):
            return True

    req = _Req()
    streams = sse.Streams(
        db, heartbeat_s=0.01,
        stopping=lambda: any(b'id: 3\n' in w for w in req.out))
    reason = streams._loop(req, sse._Stream('dev-1'), 0, sse.narrowing())
    body = b''.join(req.out)
    assert reason == 'core_stopping'
    assert b'id: 3\n' in body
    assert b'id: 1\n' not in body and b'id: 2\n' not in body


# Q423: a consumer registers before any read, and its row holds retention at its start.

def test_a_consumer_registered_before_any_event_holds_retention_at_its_start(db, new_mission):
    from archeus.infra.eventlog import consumers, outbox, retention
    seen = []
    assert consumers.deliver(db, 'late', lambda e: seen.append(e.seq) or 'ok') == 0
    with db.read() as r:
        assert consumers.cursor(r, 'late') == 0
        assert r.execute('SELECT COUNT(*) FROM consumer_cursors WHERE name = ?',
                         ('late',)).fetchone()[0] == 1
    for _ in range(3):
        new_mission()
    with db.read() as r:
        head = outbox.head(r)
    now = (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat(
        timespec='milliseconds').replace('+00:00', 'Z')
    result = db.writer.execute(retention.prune, {'keep_days': 0, 'now': now})
    assert result['events'] == 0
    assert consumers.deliver(db, 'late', lambda e: seen.append(e.seq) or 'ok', limit=100) == head
    assert seen == list(range(1, head + 1))


def test_the_unlimited_event_list_reads_past_a_full_page_with_a_bad_row(db, new_mission, monkeypatch):
    from archeus.core.application import queries
    from archeus.infra.eventlog import outbox
    _three_missions_with_poison_in_the_middle(db, new_mission)
    monkeypatch.setattr(outbox, 'MAX_LIMIT', 2)      # the bad row leaves the first page short
    with db.read() as r:
        assert [e['seq'] for e in queries.events(r)] == [1, 3]
