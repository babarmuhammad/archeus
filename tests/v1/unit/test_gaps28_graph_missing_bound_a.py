"""T-3233: the `_MISSING` dedup set of graph.py is bounded.

`_MISSING` dedupes the "stored inspection payload is missing" warning of
`repository_graph`. It was a plain set nothing emptied, so every distinct pruned
payload address added one string for the life of the process.

Rows are namespaces answered from dicts, and `read` raises OSError the way the
artifact store answers for a pruned blob. `_MISSING` is saved, cleared and put back
around each test, as in tests/v1/unit/test_pins_core_application_graph.py.
"""

import dataclasses
import hashlib
import uuid
from types import SimpleNamespace

import pytest

from archeus.core.application import graph as G
from archeus.core.domain import entities as E, ids

WS = ids.GLOBAL_WORKSPACE
OLD = '2026-01-01T00:00:00Z'


def ent(cls, **kw):
    data = {f.name: None for f in dataclasses.fields(cls)}
    data.update(kw)
    return SimpleNamespace(**data)


def row_of(e):
    return SimpleNamespace(entity=e, version=1, created_at=OLD, updated_at=OLD,
                           created_by='prd_1', updated_by='prd_1')


class Rows:
    def __init__(self):
        self.repos = {}
        self.inspections = {}

    def get(self, conn, cls, entity_id):
        return (self.repos if cls is E.Repository else self.inspections).get(entity_id)


@pytest.fixture
def db(monkeypatch):
    d = Rows()
    monkeypatch.setattr(G, 'rows', d)
    monkeypatch.setattr(G, 'outbox', SimpleNamespace(head=lambda conn: 42))
    before = set(G._MISSING)
    G._MISSING.clear()
    yield d
    G._MISSING.clear()
    G._MISSING.update(before)


def unreadable(sha):
    raise OSError('no blob at %s' % sha)


def a_repo(db, sha):
    rid, iid = ids.new_id('repository'), ids.new_id('repository_inspection')
    db.repos[rid] = row_of(ent(E.Repository, id=rid, workspace_id=WS,
                               project_id=ids.new_id('project'),
                               architecture_state='CONSISTENT', last_inspection_id=iid))
    db.inspections[iid] = row_of(ent(E.RepositoryInspection, id=iid, repository_id=rid,
                                     state='COMPLETED', extractor_version=1, revision='r1',
                                     payload_sha256=sha))
    return rid


def rg(rep):
    return G.repository_graph(None, rep, unreadable, 'app', 1, 10)


def unique_sha(tag):
    return hashlib.sha256(('t3233/%s/%s' % (tag, uuid.uuid4().hex)).encode('utf-8')).hexdigest()


def test_the_dedup_memory_stays_under_the_cap_over_more_addresses_than_it_holds(db):
    n = G.MISSING_MAX + 500
    for i in range(n):
        g = rg(a_repo(db, unique_sha('bound-%d' % i)))
        assert g['available'] is False and g['reason'] == 'payload_missing'
        assert 'nodes' not in g and 'edges' not in g
    assert len(G._MISSING) <= G.MISSING_MAX, \
        'the dedup set grew to %d entries for %d addresses' % (len(G._MISSING), n)


def test_an_address_still_held_is_answered_without_re_adding_and_said_once(db, caplog):
    shas = [unique_sha('held') for _ in range(3)]
    reps = [a_repo(db, s) for s in shas]
    with caplog.at_level('WARNING', logger='archeus.core'):
        for rep, sha in zip(reps, shas):
            for _ in range(4):
                g = rg(rep)
                assert g['available'] is False and g['reason'] == 'payload_missing'
                assert sha in G._MISSING, sha
    said = [r.getMessage() for r in caplog.records if 'missing' in r.getMessage()]
    assert len(said) == 3, said
    assert len(G._MISSING) == 3
