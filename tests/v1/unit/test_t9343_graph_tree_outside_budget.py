"""Gap probes for archeus/core/application/graph.py repository tree (_tree: focus,
depth, edge lift, limit). Plain payload dicts; no database, artifact store, network
or subprocess. Each test names the source branch it catches.

T-3261: _tree caps the nodes it derives from files (`:533-534` the cap, `kept,
cut = names[:limit], names[limit:]`) but appends the `outside:` endpoint nodes
after the cap (`:554-570` the outside loop, `:575-579` the return), so a payload
whose edges leave the focus through many top-level directories returns more nodes
than the caller asked for and reports nothing as hidden. The entity half of the
same module (`:411-423`, `:415` counting the cut side, `:418` appending only the
endpoints it kept) already budgets its endpoint nodes; this half does not. (Line
numbers are the card's snapshot; in this checkout they sit ~20 lines later: cap
552-553, outside loop 588-590, return 594-598, entity half 413-423.) Remember:
the payload's edge list is extractor data, which is why the caller clamps limit
at all.
"""

import pytest

from archeus.core.application import graph
from archeus.infra.db.writer import NotFound


def _tree(files, edges=(), focus='', depth=1, limit=500):
    payload = {'files': list(files), 'edges': [list(e) for e in edges]}
    return graph._tree(payload, focus, depth, limit)


def assert_closed(out):
    """No edge may name a node the view never received. An `outside:` id is
    reported as {'kind': 'directory', 'id': 'outside:b', 'endpoint': True} while
    the edge ends carry kind 'path', so match on the id, not the kind."""
    nodes = {(n['kind'], n['id']) for n in out['nodes']}
    present = {i for _kind, i in nodes}
    for e in out['edges']:
        assert e['from']['id'] in present
        assert e['to']['id'] in present


FIVE_DIRS = [('a/x.py', 'b0/y.py'), ('a/x.py', 'b1/y.py'), ('a/x.py', 'b2/y.py'),
             ('a/x.py', 'b3/y.py'), ('a/x.py', 'b4/y.py')]


@pytest.mark.xfail(strict=True, reason='OWNER: _tree lets outside endpoints exceed limit (graph.py:589-596); the fix adds a second hidden group, which breaks test_gaps_core_application_graph.py::test_the_tree_honours_the_focus_the_depth_and_the_limit (one group pinned)')
def test_outside_endpoints_count_against_the_limit():
    # graph.py:552-553 the cap is bypassed by the appends at 588-590: today
    # nodes is 6 (the kept a/x.py plus five outside:bN), limit was 1
    out = _tree(['a/x.py'], edges=FIVE_DIRS, focus='a', depth=1, limit=1)
    assert len(out['nodes']) <= 1


@pytest.mark.xfail(strict=True, reason='OWNER: _tree lets outside endpoints exceed limit (graph.py:589-596); the fix adds a second hidden group, which breaks test_gaps_core_application_graph.py::test_the_tree_honours_the_focus_the_depth_and_the_limit (one group pinned)')
def test_the_nodes_that_did_not_fit_are_reported_as_hidden():
    # graph.py:594-598: hidden only counts `cut` today, so the five dropped
    # endpoint nodes are silent; truncated must be True and the overflow must
    # take the shape the module already uses: {'parent': …, 'kind': …, 'count': …}
    out = _tree(['a/x.py'], edges=FIVE_DIRS, focus='a', depth=1, limit=1)
    assert out['truncated'] is True
    assert {'parent': {'kind': 'directory', 'id': 'a'}, 'kind': 'endpoint',
            'count': 5} in out['hidden']
    # the exact total, so an endpoint drop can never merge silently into the
    # 'path' group: nothing else may hide, and the five must add up
    assert sum(g['count'] for g in out['hidden']) == 5


def test_no_edge_names_a_node_that_is_not_in_the_graph():
    # the invariant over: probe 1's capped payload, probe 4's single-outside
    # payload, edges only between outside files (dropped at the lift), and a
    # self-loop on a kept file (dropped by la == lb after lifting)
    assert_closed(_tree(['a/x.py'], edges=FIVE_DIRS, focus='a', depth=1, limit=1))
    assert_closed(_tree(['a/x.py', 'b/y.py'], edges=[('a/x.py', 'b/y.py'),
                                                      ('b/y.py', 'c/z.py')], focus='a'))
    assert_closed(_tree(['a/x.py'], edges=[('b/y.py', 'c/z.py')], focus='a'))
    assert_closed(_tree(['a/x.py'], edges=[('a/x.py', 'a/x.py')], focus='a'))


def test_one_outside_endpoint_is_still_a_node_and_still_carries_its_edge():
    # the pin of test_gaps17_application_graph_a.py:84-95, copied: one endpoint
    # under a generous limit keeps its exact shape and its edge — a guard that
    # caps by dropping ALL outside nodes, or forgets endpoint/missing/label, dies here
    assert _tree(['a/x.py', 'b/y.py'], edges=[('a/x.py', 'b/y.py'), ('b/y.py', 'c/z.py')],
                 focus='a') == {
        'nodes': [
            {'kind': 'file', 'id': 'a/x.py', 'label': 'x.py', 'parent': None},
            {'kind': 'directory', 'id': 'outside:b', 'endpoint': True, 'missing': False,
             'label': 'b/', 'parent': None}],
        'edges': [{'id': 'a/x.py|outside:b', 'from': {'kind': 'path', 'id': 'a/x.py'},
                   'to': {'kind': 'path', 'id': 'outside:b'}, 'field': 'payload.edges',
                   'count': 1}],
        'truncated': False, 'hidden': []}


@pytest.mark.xfail(strict=True, reason='OWNER: _tree lets outside endpoints exceed limit (graph.py:589-596); the fix adds a second hidden group, which breaks test_gaps_core_application_graph.py::test_the_tree_honours_the_focus_the_depth_and_the_limit (one group pinned)')
def test_the_kept_outside_nodes_are_the_first_ones_in_sorted_order():
    # graph.py:588 already sorts; the budget must keep the FIRST `room` of that
    # order: outside:b kept, outside:m and outside:z dropped with their edges
    out = _tree(['a/x.py'], edges=[('a/x.py', 'z/1.py'), ('a/x.py', 'b/2.py'),
                                   ('a/x.py', 'm/3.py')], focus='a', depth=1, limit=2)
    assert len(out['nodes']) <= 2
    assert [n for n in out['nodes'] if n['id'].startswith('outside:')] == [
        {'kind': 'directory', 'id': 'outside:b', 'endpoint': True, 'missing': False,
         'label': 'b/', 'parent': None}]
    assert sum(g['count'] for g in out['hidden']) == 2
    assert not [e for e in out['edges']
                if e['from']['id'] in ('outside:z', 'outside:m')
                or e['to']['id'] in ('outside:z', 'outside:m')]
    assert_closed(out)


def test_a_payload_with_no_outside_edges_reports_nothing_hidden():
    # graph.py:594-598 with no edges at all: the file cut alone (the shape of
    # test_gaps17_application_graph_a.py:69-75) and NO 'endpoint' group — that
    # group is added only when endpoint nodes are actually dropped
    out = _tree(['a/x.py', 'a/y.py'], focus='a', depth=1, limit=1)
    assert out['truncated'] is True
    assert out['hidden'] == [{'parent': {'kind': 'directory', 'id': 'a'},
                              'kind': 'path', 'count': 1}]
    # nothing cut at all (no file, no endpoint) is the true empty-hidden control
    assert _tree(['a/x.py'], focus='a', depth=1, limit=1) == {
        'nodes': [{'kind': 'file', 'id': 'a/x.py', 'label': 'x.py', 'parent': None}],
        'edges': [], 'truncated': False, 'hidden': []}
