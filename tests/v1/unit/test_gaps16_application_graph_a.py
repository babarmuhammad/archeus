"""Gap probes for archeus/core/application/graph.py world level (_world_level, _counts,
and the world_graph focus-None entry). A fake conn serves the project rows and the
count queries; outbox.head is patched; no database, no clock. Each test names the
source branch it catches."""

from types import SimpleNamespace

import pytest

from archeus.core.application import graph
from archeus.core.domain import ids
from archeus.infra.db import rows as rows_module
from archeus.infra.eventlog import outbox


class Cur:

    def __init__(self, one=None, many=()):
        self._one, self._many = one, many

    def fetchone(self):
        return self._one

    def fetchall(self):
        return list(self._many)


class Conn:

    def __init__(self, projects=(), states=(), counts=None):
        self.projects, self.states, self.counts = list(projects), list(states), counts or {}
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, params))
        if 'GROUP BY' in sql:
            return Cur(many=self.states)
        table = sql.split('FROM ')[1].split()[0]
        return Cur(one=(self.counts.get(table, 0),))


def project(name, state='ACTIVE', workspace=ids.GLOBAL_WORKSPACE, pid=None):
    return SimpleNamespace(entity=SimpleNamespace(
        id=pid or ids.new_id('project'), name=name, state=state, workspace_id=workspace))


@pytest.fixture
def where(monkeypatch):
    def fake(conn, cls, **eq):
        return [r for r in conn.projects
                if all(getattr(r.entity, k) == v for k, v in eq.items())]
    monkeypatch.setattr(rows_module, 'where', fake)
    monkeypatch.setattr(outbox, 'head', lambda conn: 7)


def test_only_global_workspace_projects_are_listed(where):
    """graph.py:418 a project in another workspace is absent from the world level."""
    mine = project('mine')
    other = project('theirs', workspace=ids.new_id('workspace'))
    out = graph._world_level(Conn([mine, other]), 7, 10)
    assert [n['id'] for n in out['nodes']] == [mine.entity.id]


def test_active_projects_sort_first_then_name_then_id(where):
    """graph.py:419 the sort key: ACTIVE first, then name, then id."""
    a_z = project('zeta', 'ACTIVE', pid=ids.new_id('project'))
    a_a = project('alpha', 'ACTIVE')
    arch = project('aardvark', 'ARCHIVED')
    out = graph._world_level(Conn([arch, a_z, a_a]), 7, 10)
    assert [n['label'] for n in out['nodes']] == ['alpha', 'zeta', 'aardvark']


def test_a_node_carries_its_cleaned_label_and_counts(where):
    """graph.py:421-424 each node is a collapsed project with clean_label(name) and counts."""
    p = project('Alpha\n  Beta')
    conn = Conn([p], counts={'repositories': 2})
    node = graph._world_level(conn, 7, 10)['nodes'][0]
    assert node['kind'] == 'project' and node['id'] == p.entity.id
    assert node['label'] == 'Alpha Beta' and node['parent'] is None
    assert node['counts']['repositories'] == 2


def test_a_cut_names_the_hidden_projects_and_truncates(where):
    """graph.py:426-431 cut is the projects beyond the limit; hidden carries that count."""
    ps = [project('a'), project('b'), project('c')]
    out = graph._world_level(Conn(ps), 7, 1)
    assert len(out['nodes']) == 1 and out['truncated'] is True
    assert out['hidden'] == [{'parent': {'kind': 'workspace', 'id': ids.GLOBAL_WORKSPACE},
                              'kind': 'project', 'count': 2}]


def test_a_limit_at_the_count_hides_nothing_and_a_zero_limit_hides_all(where):
    """graph.py:421-431 limit equal to the count gives cut 0 and no hidden entry; limit 0
    gives no nodes and every project hidden."""
    ps = [project('a'), project('b')]
    full = graph._world_level(Conn(ps), 7, 2)
    assert (full['truncated'], full['hidden']) == (False, [])
    none = graph._world_level(Conn(ps), 7, 0)
    assert none['nodes'] == [] and none['hidden'][0]['count'] == 2


def test_the_world_level_head_is_the_workspace_with_depth_one_and_no_edges(where):
    """graph.py:427-428 focus is the global workspace, depth 1, as_of_seq is the seq given,
    and edges is empty."""
    out = graph._world_level(Conn([project('a')]), 42, 5)
    assert out['focus'] == {'kind': 'workspace', 'id': ids.GLOBAL_WORKSPACE}
    assert (out['depth'], out['as_of_seq'], out['edges'], out['limit']) == (1, 42, [], 5)


def test_counts_sum_mission_states_and_query_each_table_by_project(where):
    """graph.py:434-445 missions total is the sum of the state groups; the mission query is
    scoped to the global workspace and the project; the other counts are per project."""
    pid = ids.new_id('project')
    conn = Conn(states=[('ACTIVE', 2), ('DONE', 1)],
                counts={'repositories': 4, 'sessions': 5, 'knowledge_items': 6})
    got = graph._counts(conn, pid)
    assert got == {'missions': 3, 'mission_states': {'ACTIVE': 2, 'DONE': 1},
                   'repositories': 4, 'sessions': 5, 'knowledge_items': 6}
    assert conn.calls[0][1] == (ids.GLOBAL_WORKSPACE, pid)
    assert all(params == (pid,) for _sql, params in conn.calls[1:])


def test_world_graph_with_no_focus_is_the_world_level(where):
    """graph.py:322-323 focus None routes to _world_level with the head seq."""
    p = project('a')
    out = graph.world_graph(Conn([p]), None, None, 5)
    assert out == graph._world_level(Conn([p]), 7, 5)
