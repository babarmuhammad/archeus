"""T-1725: branches of claude_sessions/connections.py that no test pins yet.

Strict xfails (source defects, not fixture mistakes):
- connections.py:361  build_hierarchy(): a cache file that parses to a JSON list raises
  AttributeError; _load_cache treats corrupt caches as a miss (connections.py:334-336).
- connections.py:318  _signature(): int() truncates the newest mtime, so an edit made in the
  same wall-clock second as the last build keeps the old signature and the stale graph.

Project folders are tmp_path. Repo discovery is replaced in-process so no extra-paths file
is read and the real config is never touched. No subprocess, no network.
"""

import os

import pytest

from claude_sessions import config, connections


@pytest.fixture
def proj(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(cfg))
    monkeypatch.setattr(connections, '_discover_repos', lambda root, pf: [])
    root = tmp_path / 'proj'
    root.mkdir()
    return str(root)


def _put(root, rel, text):
    p = os.path.join(root, *rel.split('/'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    return p


def _edges(graph):
    return {(e['source'], e['target']) for e in graph['dep_edges']}


@pytest.mark.xfail(strict=True, reason=(
    "connections.py:361 cached.get('meta') raises AttributeError when the cache file parses to "
    "a JSON list; _load_cache (connections.py:334-336) treats corrupt caches as a miss, and this "
    "one should be a miss too"))
def test_a_cache_file_that_is_json_but_not_a_graph_is_a_miss(proj):
    _put(proj, 'a.py', 'x = 1\n')
    path = connections._cache_path(proj, None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('["not", "a", "graph"]')
    graph = connections.build_hierarchy(proj)
    assert graph['meta']['counts']['files'] == 1


def test_cluster_of_does_not_match_a_sibling_that_shares_a_name_prefix(tmp_path):
    root = str(tmp_path)
    repo = os.path.abspath(os.path.join(root, 'app'))
    rsorted = [repo]
    assert connections._cluster_of(os.path.join(root, 'app', 'x.py'), root, rsorted) == 'app'
    assert connections._cluster_of(os.path.join(root, 'app2', 'x.py'), root, rsorted) == 'app2'
    assert connections._cluster_of(repo, root, rsorted) == 'app'


def test_an_unparseable_python_file_adds_no_edges_and_the_rest_still_resolve(proj):
    _put(proj, 'a.py', 'import b\n')
    _put(proj, 'b.py', 'VALUE = 1\n')
    _put(proj, 'broken.py', 'def (:\n')
    with open(os.path.join(proj, 'nul.py'), 'wb') as f:
        f.write(b'import b\x00\n')
    graph = connections.build_hierarchy(proj, force=True)
    edges = _edges(graph)
    assert ('file:a.py', 'file:b.py') in edges
    assert not any(s.endswith(('broken.py', 'nul.py')) for s, _ in edges)


@pytest.mark.parametrize('cap, truncated, kept', [(2, False, 2), (1, True, 1)])
def test_the_dependency_edge_cap_is_inclusive_at_its_limit(proj, monkeypatch, cap, truncated, kept):
    _put(proj, 'a.py', 'import b\nimport c\n')
    _put(proj, 'b.py', 'X = 1\n')
    _put(proj, 'c.py', 'Y = 1\n')
    monkeypatch.setattr(connections, 'MAX_DEP_EDGES', cap)
    graph = connections.build_hierarchy(proj, force=True)
    assert len(graph['dep_edges']) == kept
    assert graph['meta']['truncated'] is truncated


def test_a_typescript_file_with_a_bom_and_crlf_still_yields_its_import(proj):
    with open(os.path.join(proj, 'a.ts'), 'wb') as f:
        f.write(b'\xef\xbb\xbfimport { x } from "./b";\r\nexport const y = x;\r\n')
    with open(os.path.join(proj, 'b.ts'), 'wb') as f:
        f.write(b'export const x = 1;\r\n')
    graph = connections.build_hierarchy(proj, force=True)
    assert ('file:a.ts', 'file:b.ts') in _edges(graph)


def test_a_path_on_another_root_is_reported_by_its_base_name(monkeypatch, tmp_path):
    def no_relpath(a, b):
        raise ValueError('path is on a different drive')

    target = os.path.join(str(tmp_path), 'x', 'y.py')
    monkeypatch.setattr(os.path, 'relpath', no_relpath)
    assert connections._rel(str(tmp_path), target) == 'y.py'


@pytest.mark.xfail(strict=True, reason=(
    "connections.py:318 int(max mtime) hides an edit made in the same second as the last build: "
    "the signature is unchanged, so the cached graph without the new edge is served"))
def test_an_edit_in_the_same_second_as_the_last_build_is_seen(proj):
    a = _put(proj, 'a.py', 'X = 1\n')
    b = _put(proj, 'b.py', 'Y = 1\n')
    base = 1_800_000_000
    os.utime(b, (base - 100, base - 100))
    os.utime(a, (base + 0.1, base + 0.1))
    first = connections.build_hierarchy(proj)
    assert ('file:a.py', 'file:b.py') not in _edges(first)

    with open(a, 'w', encoding='utf-8') as f:
        f.write('import b\n')
    os.utime(a, (base + 0.7, base + 0.7))
    second = connections.build_hierarchy(proj)
    assert ('file:a.py', 'file:b.py') in _edges(second)
