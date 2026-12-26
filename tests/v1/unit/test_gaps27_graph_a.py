"""T-1777: probes for branches of `archeus/core/application/graph.py` and
`archeus/core/execution/origin.py` that the existing graph and origin tests do not
reach. Each test names its source line.

graph.py:98      the repository label falls back to the raw path at a filesystem root
graph.py:479-482 a payload whose `files` is not a list is said payload_missing
graph.py:249-250 a session's handoff successor is a neighbour at depth 1
graph.py:146-147 a mission whose origin names no ref kind holds no origin edge
origin.py:21-29  an automation path keeps its own spelling in `automation_touched`

Everything runs on in-memory rows at the `rows` and `outbox` seams (as in
test_pins_core_application_graph.py); no database, no file, no process.
"""

import dataclasses
from types import SimpleNamespace

import pytest

from archeus.core.application import graph as G
from archeus.core.domain import entities as E
from archeus.core.execution import origin

OLD = '2026-01-01T00:00:00Z'
WS = 'ws_global'


def ent(cls, **kw):
    names = {f.name for f in dataclasses.fields(cls)}
    unknown = set(kw) - names
    if unknown:
        raise KeyError('%s has no field %s' % (cls.__name__, sorted(unknown)))
    data = {f.name: None for f in dataclasses.fields(cls)}
    data.update(kw)
    return SimpleNamespace(**data)


def row_of(e):
    return SimpleNamespace(entity=e, version=1, created_at=OLD, updated_at=OLD,
                           created_by=None, updated_by=None)


class Rows:
    """`rows.get` and `rows.where` over lists; a None filter value matches nothing."""

    def __init__(self):
        self.by_cls = {}

    def add(self, cls, **kw):
        e = ent(cls, **kw)
        self.by_cls.setdefault(cls, []).append(e)
        return e

    def get(self, conn, cls, entity_id):
        for e in self.by_cls.get(cls, ()):
            if entity_id is not None and e.id == entity_id:
                return row_of(e)
        return None

    def where(self, conn, cls, **eq):
        out = []
        for e in self.by_cls.get(cls, ()):
            if all(v is not None and getattr(e, k, None) == v for k, v in eq.items()):
                out.append(row_of(e))
        return out


@pytest.fixture
def rows(monkeypatch):
    r = Rows()
    monkeypatch.setattr(G, 'rows', r)
    monkeypatch.setattr(G, 'outbox', SimpleNamespace(head=lambda conn: 7))
    return r


# ── graph.py:98 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize('path,want', [('/', '/'), ('C:\\', 'C:')])
def test_a_repository_at_a_root_is_labelled_by_what_is_left_of_its_path(path, want):
    e = ent(E.Repository, id='rep_1', path=path, project_id='prj_1')
    assert G.node_of('repository', row_of(e))['label'] == want


# ── graph.py:479-482 ─────────────────────────────────────────────────────────

def test_a_payload_whose_files_is_not_a_list_is_payload_missing(rows, monkeypatch):
    rows.add(E.Repository, id='rep_1', path='Z:/none', project_id='prj_1',
             workspace_id=WS, architecture_state='CONSISTENT', last_inspection_id='ins_1')
    rows.add(E.RepositoryInspection, id='ins_1', repository_id='rep_1', state='COMPLETED',
             payload_sha256='%064x' % 9001, revision='r1')
    got = G.repository_graph(None, 'rep_1', lambda sha: '{"files": 5}', '', 1, 500)
    assert got['available'] is False
    assert got['reason'] == 'payload_missing'


# ── graph.py:249-250 ─────────────────────────────────────────────────────────

def test_a_session_handed_off_to_another_is_a_neighbour_of_its_predecessor(rows):
    rows.add(E.Session, id='ses_1', harness_id='fake')
    rows.add(E.Session, id='ses_2', harness_id='fake', handoff_from_session_id='ses_1')
    g = G.world_graph(None, ('session', 'ses_1'), 1, 500)
    assert ('session', 'ses_2') in [(n['kind'], n['id']) for n in g['nodes']]
    fields = [x['field'] for x in g['edges']
              if (x['from']['id'], x['to']['id']) == ('ses_2', 'ses_1')]
    assert fields == ['sessions.handoff_from_session_id']


# ── graph.py:146-147 ─────────────────────────────────────────────────────────

def test_a_mission_whose_origin_names_no_ref_kind_holds_no_origin_edge(rows):
    m = ent(E.Mission, id='msn_1', origin='manual', origin_ref='x')
    assert not [x for x in G.held_edges(None, 'mission', m)
                if x['field'] == 'Mission.origin_ref']


def test_a_conversation_mission_holds_its_message_as_an_origin_edge(rows):
    m = ent(E.Mission, id='msn_1', origin='conversation', origin_ref='msg_1')
    edges = [x for x in G.held_edges(None, 'mission', m) if x['field'] == 'Mission.origin_ref']
    assert [(x['to']['kind'], x['to']['id']) for x in edges] == [('message', 'msg_1')]


# ── origin.py:21-29 ──────────────────────────────────────────────────────────

def test_an_automation_path_is_reported_in_the_spelling_the_run_wrote():
    got = origin.classify(['M .claude\\Hooks\\Pre.sh', 'A src/a.py'], 3)
    assert got['automation_touched'] == ['.claude\\Hooks\\Pre.sh']
    assert got['origin'] == {'repo': 2, 'agent_added': 1, 'agent_modified': 1,
                             'agent_deleted': 0}
