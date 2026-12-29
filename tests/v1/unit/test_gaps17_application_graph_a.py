"""Gap probes for archeus/core/application/graph.py repository tree (_tree: focus,
depth, edge lift, limit). Plain payload dicts; no database, artifact store, network
or subprocess. Each test names the source branch it catches."""

import pytest

from archeus.core.application import graph
from archeus.infra.db.writer import NotFound


def _tree(files, edges=(), focus='', depth=1, limit=500):
    payload = {'files': list(files), 'edges': [list(e) for e in edges]}
    return graph._tree(payload, focus, depth, limit)


def test_tree_missing_focus_is_not_found():
    # graph.py:495-496
    with pytest.raises(NotFound):
        _tree(['a/b.py'], focus='x')


def test_tree_file_focus_is_its_own_node():
    # graph.py:497-499
    assert _tree(['a/b/c.py', 'a/x.py'], focus='a/b/c.py', depth=1) == {
        'nodes': [{'kind': 'file', 'id': 'a/b/c.py', 'label': 'c.py', 'parent': None}],
        'edges': [], 'truncated': False, 'hidden': []}


def test_tree_directory_prefix_needs_the_slash():
    # graph.py:501-502
    assert _tree(['a/x.py', 'ab.py', 'a.py'], focus='a') == {
        'nodes': [{'kind': 'file', 'id': 'a/x.py', 'label': 'x.py', 'parent': None}],
        'edges': [], 'truncated': False, 'hidden': []}


def test_tree_depth_collapses_to_ancestor():
    # graph.py:507-509
    dir_a = {'kind': 'directory', 'id': 'a', 'label': 'a', 'parent': None,
             'counts': {'files': 1}}
    dir_ab = {'kind': 'directory', 'id': 'a/b', 'label': 'b',
              'parent': {'kind': 'directory', 'id': 'a'}, 'counts': {'files': 1}}
    file_c = {'kind': 'file', 'id': 'a/b/c.py', 'label': 'c.py',
              'parent': {'kind': 'directory', 'id': 'a/b'}}
    assert _tree(['a/b/c.py'], depth=1)['nodes'] == [dir_a]
    assert _tree(['a/b/c.py'], depth=3)['nodes'] == [dir_a, dir_ab, file_c]


def test_tree_directory_counts_files_below():
    # graph.py:531-532
    assert _tree(['p/x.py', 'p/q/y.py', 'other.py'], depth=1)['nodes'] == [
        {'kind': 'directory', 'id': 'p', 'label': 'p', 'parent': None, 'counts': {'files': 2}},
        {'kind': 'file', 'id': 'other.py', 'label': 'other.py', 'parent': None}]


def test_tree_adds_intermediate_directories():
    # graph.py:517-520 and the parent rule at 529-530
    assert _tree(['a/b/c/d.py'], depth=2)['nodes'] == [
        {'kind': 'directory', 'id': 'a', 'label': 'a', 'parent': None, 'counts': {'files': 1}},
        {'kind': 'directory', 'id': 'a/b', 'label': 'b',
         'parent': {'kind': 'directory', 'id': 'a'}, 'counts': {'files': 1}}]


def test_tree_directories_sort_first():
    # graph.py:521
    nodes = _tree(['a.py', 'a/x.py'], depth=1)['nodes']
    assert [(n['kind'], n['id']) for n in nodes] == [('directory', 'a'), ('file', 'a.py')]


def test_tree_limit_reports_hidden_nodes():
    # graph.py:522-523 and 563-567; the ancestor 'a/b' is a cut node too
    assert _tree(['a/x.py', 'b.py', 'c.py'], depth=1, limit=2) == {
        'nodes': [
            {'kind': 'directory', 'id': 'a', 'label': 'a', 'parent': None, 'counts': {'files': 1}},
            {'kind': 'file', 'id': 'b.py', 'label': 'b.py', 'parent': None}],
        'edges': [], 'truncated': True,
        'hidden': [{'parent': {'kind': 'directory', 'id': ''}, 'kind': 'path', 'count': 1}]}
    assert _tree(['a/b/c.py'], depth=2, limit=1) == {
        'nodes': [{'kind': 'directory', 'id': 'a', 'label': 'a', 'parent': None,
                   'counts': {'files': 1}}],
        'edges': [], 'truncated': True,
        'hidden': [{'parent': {'kind': 'directory', 'id': ''}, 'kind': 'path', 'count': 1}]}


def test_tree_outside_endpoint_node():
    # graph.py:535-553: 'outside:<top>' endpoint; both ends outside is dropped (546)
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


def test_tree_aggregates_parallel_edges():
    # graph.py:554-562: a self-loop after lifting is dropped; parallel edges count
    assert _tree(['a/x.py', 'a/y.py', 'b.py'],
                 edges=[('a/x.py', 'a/y.py'), ('a/x.py', 'b.py'), ('b.py', 'a/y.py'),
                        ('a/x.py', 'b.py')], depth=1)['edges'] == [
        {'id': 'a|b.py', 'from': {'kind': 'path', 'id': 'a'},
         'to': {'kind': 'path', 'id': 'b.py'}, 'field': 'payload.edges', 'count': 2},
        {'id': 'b.py|a', 'from': {'kind': 'path', 'id': 'b.py'},
         'to': {'kind': 'path', 'id': 'a'}, 'field': 'payload.edges', 'count': 1}]
