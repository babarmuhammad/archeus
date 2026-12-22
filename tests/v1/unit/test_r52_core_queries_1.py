"""R52 probes for archeus/core/application/queries.py and archeus/core/application/public.py:
the device projection's choice of token (newest live, revoked skipped), the credential
view of a token with no device row, event paging against the outbox page size, the
single-page limit, case-insensitive search by title, and the authored-against-system
split of a projected event payload. An in-memory sqlite holds the tokens table; the
row readers and the outbox are faked.
"""

import sqlite3
from types import SimpleNamespace

import pytest

from archeus.core.application import authorization, public, queries
from archeus.core.domain import entities
from archeus.core.homes import Homes
from archeus.infra.eventlog import outbox
from v1.unit.outbox_fakes import page_of

TOKENS = """CREATE TABLE tokens (
    token_hash TEXT PRIMARY KEY, kind TEXT NOT NULL, principal_id TEXT NOT NULL,
    scopes TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL,
    expires_at TEXT, revoked_at TEXT, device_id TEXT)"""


@pytest.fixture
def conn():
    c = sqlite3.connect(':memory:')
    c.row_factory = sqlite3.Row
    c.execute(TOKENS)
    yield c
    c.close()


def _token(c, h, scopes, created, revoked=None, principal='prn_1', expires=None):
    c.execute('INSERT INTO tokens VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
              (h, 'device', principal, scopes, created, 'prn_0', expires, revoked, None))


def _device(principal='prn_1', device='dvc_1'):
    return SimpleNamespace(
        entity=SimpleNamespace(id=device, principal_id=principal, name='phone', platform='web',
                               origin='paired', client_type='spa', host_label=None,
                               state='ACTIVE', pin_hash=None),
        created_at='2026-01-01T00:00:00.000Z')


@pytest.fixture
def devices(monkeypatch):
    rows = [_device()]
    monkeypatch.setattr(queries.rows, 'listed',
                        lambda conn, cls, **eq: rows if cls is entities.Device else [])
    monkeypatch.setattr(authorization, 'is_paired', lambda d: True)
    return rows


def test_a_device_reports_the_scopes_of_its_newest_live_token(conn, devices):
    _token(conn, 'h_old', '["observe"]', '2026-01-01T00:00:00.000Z')
    _token(conn, 'h_new', '["observe","control"]', '2026-02-01T00:00:00.000Z')
    (d,) = queries.devices(conn)
    assert d['scopes'] == ['observe', 'control']


def test_a_revoked_newest_token_is_skipped_for_the_newest_live_one(conn, devices):
    _token(conn, 'h_old', '["observe"]', '2026-01-01T00:00:00.000Z')
    _token(conn, 'h_new', '["observe","control"]', '2026-02-01T00:00:00.000Z',
           revoked='2026-03-01T00:00:00.000Z')
    (d,) = queries.devices(conn)
    assert d['scopes'] == ['observe']


def test_a_device_with_only_revoked_tokens_reports_no_scopes_and_no_expiry(conn, devices):
    _token(conn, 'h_only', '["observe"]', '2026-01-01T00:00:00.000Z',
           revoked='2026-02-01T00:00:00.000Z', expires='2027-01-01T00:00:00.000Z')
    (d,) = queries.devices(conn)
    assert (d['scopes'], d['expires_at']) == ([], None)


def test_a_token_with_no_device_row_is_a_credential_with_no_device(conn, monkeypatch):
    monkeypatch.setattr(queries.rows, 'where', lambda conn, cls, **eq: [])
    _token(conn, 'h_x', '["observe"]', '2026-01-01T00:00:00.000Z', principal='prn_9')
    cred = queries.credential(conn, 'h_x')
    assert (cred['device_id'], cred['device_state'], cred['scopes']) == (None, None, ('observe',))


def test_an_authored_string_is_kept_as_typed_and_a_system_one_is_scrubbed():
    homes = Homes(registered_homes=['C:/Users/me'], shorts=lambda p: None)
    env = {'type': 'mission.created', 'seq': 1,
           'payload': {'title': 'C:/Users/me/plan', 'objective': 'C:/Users/me/plan'}}
    out = public.public_event(env, homes)['payload']
    assert out['title'] == 'C:/Users/me/plan'
    assert 'C:/Users/me' not in out['objective']


def _event(seq):
    return SimpleNamespace(seq=seq, to_envelope=lambda: {'seq': seq, 'type': 'x', 'payload': {}})


def test_an_unlimited_read_pages_until_a_short_page_and_moves_the_cursor(monkeypatch):
    calls = []
    pages = [[_event(s) for s in range(1, outbox.MAX_LIMIT + 1)],
             [_event(outbox.MAX_LIMIT + 1), _event(outbox.MAX_LIMIT + 2)]]

    def events_after(conn, cursor, *, limit):
        calls.append((cursor, limit))
        return pages.pop(0)
    monkeypatch.setattr(queries.outbox, 'events_after', events_after)
    monkeypatch.setattr(queries.outbox, 'page_after', page_of(events_after))
    got = queries.events(None, 0, homes=Homes())
    assert [e['seq'] for e in got] == list(range(1, outbox.MAX_LIMIT + 3))
    assert calls == [(0, outbox.MAX_LIMIT), (outbox.MAX_LIMIT, outbox.MAX_LIMIT)]


def test_a_limited_read_asks_the_outbox_once_and_never_pages(monkeypatch):
    calls = []

    def events_after(conn, cursor, *, limit):
        calls.append((cursor, limit))
        return [_event(s) for s in range(1, 6)]
    monkeypatch.setattr(queries.outbox, 'events_after', events_after)
    monkeypatch.setattr(queries.outbox, 'page_after', page_of(events_after))
    got = queries.events(None, 0, limit=5, homes=Homes())
    assert len(got) == 5 and calls == [(0, 5)]


def test_search_matches_a_title_whatever_the_case_of_the_needle(monkeypatch):
    def hit(title, state='ACTIVE'):
        return SimpleNamespace(entity=SimpleNamespace(title=title, name=title),
                               view={'id': 'msn_' + title, 'title': title, 'name': title,
                                     'state': state, 'version': 1})
    missions = [hit('Fix the Login flow'), hit('Unrelated')]
    monkeypatch.setattr(queries.rows, 'listed',
                        lambda conn, cls: missions if cls is entities.Mission else [])
    monkeypatch.setattr(queries, 'view', lambda r: r.view)
    out = queries.search(None, 'LOGIN', homes=Homes())
    assert [m['title'] for m in out['missions']] == ['Fix the Login flow']
    assert out['projects'] == [] and out['knowledge'] == []
