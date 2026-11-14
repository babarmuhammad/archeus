"""T-1841: probes for claude_sessions/connections.py branches no existing test pins
(stored-cache and memory-graph record shapes, cache encoding, CRLF sources, HTML escaping,
graph-html writer, browser fallback).

Card premises that do not exist in this module: connections.py has no URL validation, no
token or key handling and no id/name traversal check. It reads source files, one JSON cache,
one memory graph, and writes one HTML file, so the card's URL, secret and traversal probes
have no branch to pin. The id probe below covers the memory-graph node-id path only.

Probes (file:line at worktree tip pv20-fxu5):
1. connections.py:366 a cache whose meta is null or a string is a miss. STRICT XFAIL:
   cached.get('meta', {}).get('signature') raises AttributeError and build_hierarchy has no guard.
2. connections.py:336-337 a cache holding a scalar JSON value (null, 3, "x") is a miss and is
   rebuilt over.
3. connections.py:335-339 a cache that is not UTF-8 is a miss and is rewritten with a valid graph.
4. connections.py:330-336 a CRLF-written cache with a matching signature is served, not rebuilt.
5. connections.py:73-78 and 183-187 a Python file with CRLF line endings keeps its import edge.
6. connections.py:910-911 a memory entity whose hits is not numeric. STRICT XFAIL: int() raises
   ValueError inside build_memory_hierarchy; the code coerces with `or 0`, so one bad record
   should not discard the whole memory graph.
7. connections.py:915-918 a memory relation that is not an object. STRICT XFAIL: r.get raises
   AttributeError.
8. connections.py:909 an entity whose id is 'root:' must not replace the root node. STRICT XFAIL:
   add() overwrites nodes['root:'] (weakest of the xfails: an id that reserved is unlikely).
9. connections.py:985-996 and 1016-1028 a memory summary carrying a closing script tag cannot end
   the inline script in render_html output, and a project name cannot close the title.
10. connections.py:1065-1077 write_graph_html called twice writes identical bytes to one path.
11. connections.py:1080-1092 open_graph with no os.startfile hands a file:// URL to webbrowser;
    an opener that raises returns (False, message).

Seams: config.config_dir and connections._discover_repos are monkeypatched, agents.suggest_agents
is stubbed, and every path lives under tmp_path. Memory graphs are written raw so the record
shapes reach build_memory_hierarchy unnormalised. webbrowser.open is faked; no browser, no
subprocess, no network.
"""

import json
import os
import webbrowser

import pytest

from claude_sessions import agents as _ag
from claude_sessions import config, connections
from claude_sessions import memory as mem
from claude_sessions import store as _store


@pytest.fixture
def proj(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(cfg))
    monkeypatch.setattr(connections, '_discover_repos', lambda root, pf: [])
    monkeypatch.setattr(_ag, 'suggest_agents', lambda *a, **k: [])
    root = tmp_path / 'proj'
    root.mkdir()
    (root / 'a.py').write_text('x = 1\n', encoding='utf-8')
    return str(root)


def _cache_file(proj):
    return _store.workfile(proj, connections._CACHE_NAME)


def _write_raw(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def _memory_file(proj):
    return os.path.join(proj, mem.MEM_SUBDIR, mem.GRAPH_NAME)


def _write_memory(proj, doc):
    _write_raw(_memory_file(proj), json.dumps(doc).encode('utf-8'))


@pytest.mark.xfail(strict=True, raises=AttributeError, reason=(
    "defect: connections.py:366 cached.get('meta', {}).get('signature') raises when a dict "
    "cache holds a non-dict meta (null or a string); build_hierarchy has no guard there"))
@pytest.mark.parametrize('meta', [None, 'x'])
def test_a_cache_with_a_non_dict_meta_is_a_miss(proj, meta):
    _write_raw(_cache_file(proj), json.dumps({'meta': meta, 'nodes': []}).encode('utf-8'))
    graph = connections.build_hierarchy(proj)
    assert any(n['id'] == 'file:a.py' for n in graph['nodes'])


@pytest.mark.parametrize('text', ['null', '3', '"x"'])
def test_a_cache_holding_a_scalar_json_value_is_a_miss_and_is_rebuilt(proj, text):
    _write_raw(_cache_file(proj), text.encode('utf-8'))
    graph = connections.build_hierarchy(proj)
    assert graph['meta']['counts']['files'] == 1
    with open(_cache_file(proj), encoding='utf-8') as f:
        assert json.load(f)['meta']['signature'] == graph['meta']['signature']


def test_a_cache_that_is_not_utf8_is_a_miss_and_is_rewritten(proj):
    _write_raw(_cache_file(proj), b'\xff\xfe\x00garbage')
    graph = connections.build_hierarchy(proj)
    assert graph['meta']['counts']['files'] == 1
    with open(_cache_file(proj), encoding='utf-8') as f:
        assert json.load(f)['meta']['signature'] == graph['meta']['signature']


def test_a_crlf_written_cache_with_a_matching_signature_is_served(proj):
    connections.build_hierarchy(proj)
    with open(_cache_file(proj), encoding='utf-8') as f:
        cached = json.load(f)
    cached['meta']['marker'] = 'served'
    text = json.dumps(cached, indent=2).replace('\n', '\r\n')
    _write_raw(_cache_file(proj), text.encode('utf-8'))
    assert connections.build_hierarchy(proj)['meta'].get('marker') == 'served'


def test_a_python_file_with_crlf_line_endings_keeps_its_import_edge(proj):
    os.makedirs(os.path.join(proj, 'pkg'))
    _write_raw(os.path.join(proj, 'pkg', '__init__.py'), b'')
    _write_raw(os.path.join(proj, 'pkg', 'b.py'), b'x = 1\r\n')
    _write_raw(os.path.join(proj, 'pkg', 'a.py'), b'import pkg.b\r\n\r\ny = 2\r\n')
    graph = connections.build_hierarchy(proj)
    edges = {(e['source'], e['target']) for e in graph['dep_edges']}
    assert ('file:pkg/a.py', 'file:pkg/b.py') in edges


@pytest.mark.xfail(strict=True, raises=ValueError, reason=(
    "defect: connections.py:910-911 int(e.get('hits')) raises ValueError on a non-numeric "
    "value; the surrounding `or 0` coercion shows one bad record should not discard the graph"))
def test_a_memory_entity_with_a_non_numeric_hits_keeps_the_graph(proj):
    _write_memory(proj, {'schema_version': 3, 'entities': [
        {'id': 'entity:R:m:A', 'name': 'A', 'type': 'component', 'repo': 'R', 'module': 'm',
         'summary': 'a', 'valid': True, 'hits': 'many', 'rank': 0}],
        'relations': []})
    graph = connections.build_memory_hierarchy(proj)
    assert any(n['id'] == 'entity:R:m:A' for n in graph['nodes'])


@pytest.mark.xfail(strict=True, raises=AttributeError, reason=(
    "defect: connections.py:916 r.get(...) raises AttributeError when a stored relation is a "
    "string, so one malformed relation discards the whole memory graph"))
def test_a_memory_relation_that_is_not_an_object_keeps_the_graph(proj):
    _write_memory(proj, {'schema_version': 3, 'entities': [
        {'id': 'entity:R:m:A', 'name': 'A', 'type': 'component', 'repo': 'R', 'module': 'm',
         'summary': 'a', 'valid': True, 'hits': 0, 'rank': 0}],
        'relations': ['A->B']})
    graph = connections.build_memory_hierarchy(proj)
    assert any(n['id'] == 'entity:R:m:A' for n in graph['nodes'])


@pytest.mark.xfail(strict=True, raises=RecursionError, reason=(
    "defect: connections.py:909 add(eid, ...) overwrites nodes['root:'] when a stored entity "
    "carries the reserved id 'root:'; root then parents its own descendant and _leaves "
    "(connections.py:966) recurses without end"))
def test_an_entity_with_the_reserved_root_id_does_not_replace_the_root(proj):
    _write_memory(proj, {'schema_version': 3, 'entities': [
        {'id': 'root:', 'name': 'R', 'type': 'component', 'repo': 'R', 'module': 'm',
         'summary': 'a', 'valid': True, 'hits': 0, 'rank': 0}],
        'relations': []})
    graph = connections.build_memory_hierarchy(proj)
    root = next(n for n in graph['nodes'] if n['id'] == 'root:')
    assert root['type'] == 'root'


def test_render_html_keeps_a_closing_script_tag_and_a_title_inside_their_elements(proj):
    graph = connections.build_hierarchy(proj)
    graph['meta']['project_name'] = 'a</title><b>'
    memory = {'nodes': [
        {'id': 'root:', 'label': 'm', 'parent': None, 'type': 'root', 'own_files': 0,
         'total_files': 0, 'rank': 0, 'repo': 'root', 'depth': 0},
        {'id': 'entity:x', 'label': 'x', 'parent': 'root:', 'type': 'concept', 'own_files': 0,
         'total_files': 1, 'rank': 0, 'repo': 'r', 'zone': 'z', 'depth': 1,
         'summary': '</script><img src=x onerror=1>'}],
        'dep_edges': [], 'meta': {'counts': {}}}
    html = connections.render_html(graph, memory=memory, default_view='memory')
    assert html.count('</script>') == 1
    assert '<\\/script><img src=x' in html
    assert html.count('</title>') == 1


def test_write_graph_html_twice_writes_the_same_bytes_to_one_path(proj):
    graph = connections.build_hierarchy(proj)
    first = connections.write_graph_html(graph, proj)
    before = open(first, 'rb').read()
    second = connections.write_graph_html(graph, proj)
    assert first == second
    assert open(second, 'rb').read() == before


def test_open_graph_falls_back_to_webbrowser_when_startfile_is_missing(proj, monkeypatch):
    path = connections.write_graph_html(connections.build_hierarchy(proj), proj)
    opened = []
    monkeypatch.delattr(os, 'startfile', raising=False)
    monkeypatch.setattr(webbrowser, 'open', lambda url: opened.append(url) or True)
    assert connections.open_graph(path) == (True, '')
    assert opened == ['file://' + os.path.abspath(path)]


def test_open_graph_returns_the_error_text_when_the_opener_raises(proj, monkeypatch):
    path = connections.write_graph_html(connections.build_hierarchy(proj), proj)

    def boom(_p):
        raise OSError('no handler')

    monkeypatch.setattr(os, 'startfile', boom, raising=False)
    assert connections.open_graph(path) == (False, 'no handler')
