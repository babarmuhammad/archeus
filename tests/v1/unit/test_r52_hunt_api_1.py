"""R52 hunt probe for archeus/api/sse.py `_loop` (Codex hunt-api finding 1): the replay
inner loop keeps reading while pages are full, and the credential and origin checks sit
after it, so a backlog of full pages postpones a revocation until the backlog drains.
Fake log, writer and request only: no sockets, no threads, no sleeps."""

import contextlib
import types

import pytest

from archeus.api import sse
from archeus.core.domain import ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.eventlog import outbox

MAX = outbox.MAX_LIMIT
PAGES_BEFORE_GIVING_UP = 4


class _Conn:
    def shutdown(self, how):
        pass


class _Writer:
    commit_count = 0

    def wake(self):
        pass

    def wait_commit(self, seen, timeout, until=None):
        raise AssertionError('the stream waited while a full page was still unread')


class _Req:
    def __init__(self):
        self.principal = {'device_id': ids.new_id('device'),
                          'principal_id': ids.new_id('principal'), 'scopes': ['observe']}
        self.connection = _Conn()
        self.token_hash = 'th_probe'
        self.writes, self.runs, self.valid = [], [], True

    def start_stream(self):
        pass

    def write(self, data):
        self.writes.append(data)

    def run(self, fn, kwargs, *, keyed=True):
        self.runs.append(dict(kwargs))

    def origin_holds(self):
        return True


def _ev(seq):
    return new_event('mission.updated', Ref('mission', ids.new_id('mission')),
                     Ref('system', ids.new_id('principal')), payload={}, seq=seq)


@pytest.mark.xfail(strict=True, reason='sse.py:204-219: the replay loop breaks only on a short '
                   'page, so credential and origin checks (:229-234) wait for the backlog to '
                   'drain; a revoked stream keeps sending full pages')
def test_a_revoked_credential_closes_the_stream_before_a_full_page_backlog_is_read(monkeypatch):
    """sse.py:204-219 then :229-230: with the token revoked while page one is served, the
    stream must close with 'revoked' before it reads page two. The loop only checks after
    a short page, so an endless backlog of MAX_LIMIT pages reads on until the fake gives
    up (the AssertionError), which is the defect."""
    reads = []
    req = _Req()

    def events_after(conn, cursor, *, limit):
        reads.append((cursor, limit))
        if limit == 1:
            return []
        if len(reads) > PAGES_BEFORE_GIVING_UP:
            raise AssertionError('%d full pages read after the revocation was in place'
                                 % (len(reads) - 1))
        if len(reads) == 2:
            req.valid = False
        start = cursor + 1
        return [_ev(seq) for seq in range(start, start + limit)]

    monkeypatch.setattr(sse.outbox, 'head', lambda conn: 10 ** 9)
    monkeypatch.setattr(sse.outbox, 'events_after', events_after)
    db = types.SimpleNamespace(writer=_Writer(), read=lambda: contextlib.nullcontext(('conn',)))
    st = sse.Streams(db, heartbeat_s=15.0, stopping=lambda: False)
    monkeypatch.setattr(sse.Streams, '_still_valid', lambda self, h: req.valid)

    assert st.serve(req, 0) is None
    pages = [r for r in reads if r[1] == MAX]
    assert len(pages) == 1
    assert req.runs[-1]['reason'] == 'revoked'
