"""T-1944 (P20 probe, card fyb4): edge probes of the V1 application read side,
`archeus/core/application/queries.py`, `trace.py` and `public.py`, for the cases
the existing unit tests of those modules leave out.

Passing probes pin edge behaviour that is correct today: a search with an empty
needle, a huge or zero limit, a non-integer limit that is refused, the event read's
refusal of a bad limit or cursor before it touches the store, unknown and missing
ids, and a non-ASCII decimal task key that sorts by its value. Each strict xfail
names a real source defect: a negative search limit slices from the end, and two
knowledge-chain walks never stop on a cycle in stored supersession links, and the
public projection recurses once per nesting level, so a decodable deep payload
fails the whole events read.

The fakes follow tests/v1/unit/test_gaps_core_application_queries.py: every entity
read goes through the `queries.rows` seam, and nothing opens a database, starts a
process or touches the network or the OS.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.application import public, queries
from archeus.core.domain import entities, ids
from archeus.core.homes import Homes
from archeus.infra.db.writer import NotFound
from archeus.infra.eventlog import outbox

HOME = 'C:/T1944/Work-Claude'
KEY = 'h:' + HOME.lower()
AT = '2026-11-01T09:00:00.000Z'
K1, K2 = ids.new_id('knowledge_item'), ids.new_id('knowledge_item')
MISSING = ids.new_id('knowledge_item')


@pytest.fixture
def homes():
    return Homes([HOME], [('h', KEY, HOME)], shorts=lambda _: None, path_flavour='windows')


class Ent(SimpleNamespace):
    def to_dict(self):
        return dict(vars(self))


def row(id_, **fields):
    return SimpleNamespace(entity=Ent(id=id_, **fields), version=1, created_at=AT,
                           updated_at=AT, created_by=None, updated_by=None)


class Rows:
    def __init__(self, **tables):
        self.tables = {getattr(entities, k): list(v) for k, v in tables.items()}

    def get(self, conn, cls, entity_id):
        return next((r for r in self.tables.get(cls, ()) if r.entity.id == entity_id), None)

    def where(self, conn, cls, **eq):
        return [r for r in self.tables.get(cls, ())
                if all(getattr(r.entity, k, object()) == v for k, v in eq.items())]

    def install(self, monkeypatch):
        monkeypatch.setattr(queries.rows, 'get', self.get)
        monkeypatch.setattr(queries.rows, 'where', self.where)
        return self


def _missions(*titles):
    return [row(ids.new_id('mission'), title=t, state='RUNNING', home_ref=HOME)
            for t in titles]


# ── search: passing edges ──────────────────────────────────────────────────────────

def test_an_empty_needle_matches_every_row_and_still_cuts_each_kind_to_the_limit(monkeypatch):
    Rows(Mission=_missions('a', 'b', 'c'), Project=[], KnowledgeItem=[]).install(monkeypatch)
    got = queries.search(None, '', limit=2)
    assert [m['title'] for m in got['missions']] == ['a', 'b']
    assert got['projects'] == [] and got['knowledge'] == []


def test_a_zero_limit_answers_nothing_and_a_huge_limit_answers_every_hit(monkeypatch):
    Rows(Mission=_missions('alpha 1', 'alpha 2', 'alpha 3'), Project=[],
         KnowledgeItem=[]).install(monkeypatch)
    assert queries.search(None, 'alpha', limit=0)['missions'] == []
    assert len(queries.search(None, 'alpha', limit=10 ** 400)['missions']) == 3


@pytest.mark.parametrize('limit', ['2', float('nan')])
def test_a_non_integer_limit_is_refused_and_never_read_as_everything(monkeypatch, limit):
    Rows(Mission=_missions('alpha 1', 'alpha 2'), Project=[],
         KnowledgeItem=[]).install(monkeypatch)
    with pytest.raises(TypeError):
        queries.search(None, 'alpha', limit=limit)


# ── events: a bad limit or cursor is refused before the store is read ──────────────

@pytest.mark.parametrize('kwargs', [{'limit': 0}, {'limit': -1}, {'limit': True},
                                    {'limit': float('nan')}, {'limit': outbox.MAX_LIMIT + 1}])
def test_events_refuses_a_limit_outside_one_to_the_page_size(kwargs):
    with pytest.raises(ValueError):
        queries.events(None, 0, **kwargs)


@pytest.mark.parametrize('cursor', [-1, True, '0', None])
def test_events_refuses_a_cursor_that_is_not_a_non_negative_integer(cursor):
    with pytest.raises(ValueError):
        queries.events(None, cursor)


# ── ids: missing, None and malformed ids are NotFound, never an empty answer ──────

@pytest.mark.parametrize('bad', [None, '', 'junk', 'ki_', ids.new_id('mission')])
def test_an_unknown_knowledge_or_plan_id_is_not_found(monkeypatch, bad):
    Rows(KnowledgeItem=[], Plan=[]).install(monkeypatch)
    with pytest.raises(NotFound):
        queries.get_knowledge(None, bad)
    with pytest.raises(NotFound):
        queries.get_plan(None, bad)


# ── task order: non-ASCII decimal digits are numbers, ties go to the key text ─────

def test_task_keys_with_non_ascii_decimal_digits_sort_by_value_then_by_text():
    keys = ['T10', 'T\u0663', 'T3', 'T1', 'T\u00b2', 'other']
    got = sorted(({'key': k} for k in keys), key=queries._task_order)
    assert [t['key'] for t in got] == ['T1', 'T3', 'T\u0663', 'T10', 'T\u00b2', 'other']


# ── strict xfails: real source defects ─────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="archeus/core/application/queries.py:219 hits() "
                   "slices [:limit], so a negative limit drops only the last hit and "
                   "answers the rest instead of nothing")
def test_a_negative_search_limit_answers_nothing(monkeypatch):
    Rows(Mission=_missions('alpha 1', 'alpha 2', 'alpha 3'), Project=[],
         KnowledgeItem=[]).install(monkeypatch)
    assert queries.search(None, 'alpha', limit=-1)['missions'] == []


@pytest.mark.xfail(strict=True, reason="archeus/core/application/queries.py:232-237 walks "
                   "supersedes_id with no visited set, so a cycle in stored links never "
                   "ends the chain walk")
def test_a_cyclic_supersession_chain_ends_the_walk(monkeypatch):
    Rows(KnowledgeItem=[row(K1, type='FACT', title='a', supersedes_id=K2,
                            superseded_by_id=None),
                        row(K2, type='FACT', title='b', supersedes_id=K1,
                            superseded_by_id=None)], Relation=[]).install(monkeypatch)
    real_get, steps = queries.rows.get, []

    def bounded_get(conn, cls, entity_id):
        steps.append(entity_id)
        assert len(steps) < 50, 'the chain walk never ended'
        return real_get(conn, cls, entity_id)
    monkeypatch.setattr(queries.rows, 'get', bounded_get)
    out = queries.get_knowledge(None, K1)
    assert sorted(out['chain']) == sorted([K1, K2])


@pytest.mark.xfail(strict=True, reason="archeus/core/application/queries.py:240-245 walks "
                   "superseded_by_id with no visited set, so a cycle in stored links never "
                   "ends the forward walk")
def test_a_cyclic_superseded_by_chain_ends_the_walk(monkeypatch):
    Rows(KnowledgeItem=[row(K1, type='FACT', title='a', supersedes_id=None,
                            superseded_by_id=K2),
                        row(K2, type='FACT', title='b', supersedes_id=None,
                            superseded_by_id=K1)], Relation=[]).install(monkeypatch)
    real_get, steps = queries.rows.get, []

    def bounded_get(conn, cls, entity_id):
        steps.append(entity_id)
        assert len(steps) < 50, 'the forward walk never ended'
        return real_get(conn, cls, entity_id)
    monkeypatch.setattr(queries.rows, 'get', bounded_get)
    out = queries.get_knowledge(None, K1)
    assert sorted(out['chain']) == sorted([K1, K2])


def _nested(depth):
    text = '"' + HOME + '"'
    for _ in range(depth):
        text = '{"a":' + text + '}'
    return text


@pytest.mark.xfail(strict=True, reason="archeus/core/application/public.py:11-14 recurses once "
                   "per nesting level (two frames each), so a payload the JSON decoder "
                   "accepts raises RecursionError and fails the whole events read")
def test_a_deep_payload_the_decoder_accepts_is_projected_not_refused(homes):
    text = _nested(480)
    deep = json.loads(text)
    env = {'seq': 7, 'id': 'ev', 'type': 'x.unknown', 'at': 'then',
           'actor': {'kind': 'user_device', 'id': 'prn_x'}, 'cause_chain': [],
           'subject': {'kind': 'mission', 'id': 'mis_x'},
           'scope': {'workspace': 'w', 'project': None}, 'visibility': 'user',
           'payload': {'p': deep}}
    got = public.public_event(env, homes)['payload']['p']
    node = got
    for _ in range(480):
        node = node['a']
    assert node == 'its home'
