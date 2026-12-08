"""T-1749: round-28 gap probes for claude_sessions/connections.py, the branches no test
pins yet (graph building, cache reads and writes, path handling, memory graph).

Probes (file:line at worktree tip pv20-fxj1):
1. connections.py:187 (_read:75) a Python file saved with a UTF-8 BOM yields no import edges.
   STRICT XFAIL: ast.parse rejects U+FEFF, the file is skipped silently.
2. connections.py:333-337 a cache file starting with a UTF-8 BOM is a miss, not a crash, and is
   rewritten.
3. connections.py:328-336 and 362 a cache copied from another root with a matching body is not
   served: the signature carries abspath(root).
4. connections.py:142-151 a file under two nested repos is labelled by the deepest one.
5. connections.py:118-139 _discover_repos skips an extra path that is not a directory and keeps
   one entry when two roots report the same repo.
6. connections.py:181 and 59-70 PREMISE: a src-layout import (src/pkg/n.py doing `import pkg.m`)
   yields an edge. STRICT XFAIL: the module map is keyed by the root-relative dotted path, so
   `pkg.m` never matches `src.pkg.m`.
7. connections.py:311-318 and 362-365 PREMISE: a repo added with no source-file change shows in a
   rebuilt graph. STRICT XFAIL: the signature covers files only, so a cache hit keeps the old repo
   labels.
8. connections.py:893-906 and 914 PREMISE: a relation that names its unit resolves to the entity
   in that unit when two entities share a name. STRICT XFAIL: name2id is keyed by bare name and the
   last one wins, so the relation attaches to the wrong entity.
9. connections.py:914-917 a self-loop and a relation to an unknown name add no edge; the one
   resolvable relation gets weight 1 and the counts agree.
10. connections.py:923 and 962-967 a lesson without an id is skipped, and the root total counts
    leaves only.

Seams: config.config_dir, connections._discover_repos, repos/sessions finders and agents.suggest_agents
are replaced; every path lives under tmp_path. No subprocess, no network, no real home directory.
"""

import json
import os
import shutil

import pytest

from claude_sessions import agents as _ag
from claude_sessions import config, connections
from claude_sessions import memory as mem
from claude_sessions import repos as _repos
from claude_sessions import sessions as _sessions

_REAL_DISCOVER_REPOS = connections._discover_repos


@pytest.fixture
def proj(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(cfg))
    monkeypatch.setattr(connections, '_discover_repos', lambda root, pf: [])
    root = tmp_path / 'proj'
    root.mkdir()
    return str(root)


def _put(base, rel, text=''):
    p = os.path.join(base, *rel.split('/'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(text)
    return p


def _edges(graph):
    return {(e['source'], e['target']) for e in graph['dep_edges']}


def test_a_python_file_with_a_bom_keeps_its_import_edges(proj):
    with open(os.path.join(proj, 'a.py'), 'wb') as f:
        f.write(b'\xef\xbb\xbfimport b\n')
    _put(proj, 'b.py', 'X = 1\n')
    graph = connections.build_hierarchy(proj, force=True)
    assert ('file:a.py', 'file:b.py') in _edges(graph)


def test_a_cache_file_with_a_bom_is_a_miss_and_is_rewritten(proj):
    _put(proj, 'a.py', 'x = 1\n')
    path = connections._cache_path(proj, None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'\xef\xbb\xbf{"meta": {"signature": "stale"}, "nodes": []}')
    graph = connections.build_hierarchy(proj)
    assert graph['meta']['counts']['files'] == 1
    with open(path, encoding='utf-8-sig') as f:
        assert json.load(f)['meta']['signature'] == graph['meta']['signature']


def test_a_cache_copied_from_another_root_is_not_served(proj, tmp_path):
    other = tmp_path / 'other'
    other.mkdir()
    for base in (proj, str(other)):
        p = _put(base, 'a.py', 'x = 1\n')
        os.utime(p, (1_700_000_000, 1_700_000_000))
    connections.build_hierarchy(proj, force=True)
    connections.build_hierarchy(str(other), force=True)
    shutil.copyfile(connections._cache_path(proj, None), connections._cache_path(str(other), None))
    graph = connections.build_hierarchy(str(other))
    assert graph['meta']['root'] == os.path.abspath(str(other))


def test_a_file_under_nested_repos_is_labelled_by_the_deepest_repo(proj, monkeypatch):
    outer = os.path.join(proj, 'outer')
    inner = os.path.join(outer, 'inner')
    monkeypatch.setattr(connections, '_discover_repos', lambda root, pf: [outer, inner])
    _put(proj, 'outer/y.py', 'x = 1\n')
    _put(proj, 'outer/inner/z.py', 'x = 1\n')
    nodes = {n['id']: n for n in connections.build_hierarchy(proj, force=True)['nodes']}
    assert nodes['file:outer/y.py']['repo'] == 'outer'
    assert nodes['file:outer/inner/z.py']['repo'] == 'inner'


def test_discover_repos_skips_a_file_extra_path_and_keeps_one_entry_per_repo(proj, tmp_path, monkeypatch):
    repo = os.path.join(str(tmp_path), 'elsewhere', 'lib')
    extra_dir = str(tmp_path / 'linked')
    extra_file = _put(str(tmp_path), 'note.txt', 'x')
    os.makedirs(extra_dir)
    calls = []

    def find_git(r, *a, **k):
        calls.append(r)
        return [repo] if r == proj else [repo + os.sep]

    monkeypatch.setattr(_repos, 'find_git_repos', find_git)
    monkeypatch.setattr(_repos, 'find_subprojects', lambda r, *a, **k: [])
    monkeypatch.setattr(_sessions, 'read_extra_paths',
                        lambda pf: [extra_dir, extra_file, str(tmp_path / 'missing')])
    monkeypatch.setattr(connections, '_discover_repos', _REAL_DISCOVER_REPOS)
    found = connections._discover_repos(proj, 'pf')
    assert found == [os.path.abspath(repo)]
    assert calls == [proj, extra_dir]


@pytest.mark.xfail(strict=True, reason=(
    "connections.py:181 and 59-70: the module map is keyed by the root-relative dotted name, so "
    "`import pkg.m` from src/pkg/n.py never matches src.pkg.m and the edge is dropped"))
def test_a_src_layout_import_resolves_to_its_module(proj):
    _put(proj, 'src/pkg/m.py', 'X = 1\n')
    _put(proj, 'src/pkg/n.py', 'import pkg.m\n')
    graph = connections.build_hierarchy(proj, force=True)
    assert ('file:src/pkg/n.py', 'file:src/pkg/m.py') in _edges(graph)


def test_a_repo_added_without_a_file_change_shows_in_the_rebuilt_graph(proj, monkeypatch):
    _put(proj, 'pkg/sub/x.py', 'x = 1\n')
    connections.build_hierarchy(proj, force=True)
    sub = os.path.join(proj, 'pkg', 'sub')
    monkeypatch.setattr(connections, '_discover_repos', lambda root, pf: [sub])
    nodes = {n['id']: n for n in connections.build_hierarchy(proj)['nodes']}
    assert nodes['file:pkg/sub/x.py']['repo'] == 'sub'


@pytest.fixture
def memory_env(proj, monkeypatch):
    monkeypatch.setattr(_ag, 'suggest_agents', lambda *a, **k: [])
    return proj


def _entity(eid, name, repo, module='m', etype='component'):
    return {'id': eid, 'name': name, 'type': etype, 'repo': repo, 'module': module,
            'summary': name, 'valid': True}


@pytest.mark.xfail(strict=True, reason=(
    "connections.py:893-906 and 914: relations resolve by bare entity name through name2id, so "
    "with two entities named A the last one wins and the relation's unit S/m is ignored"))
def test_a_relation_with_a_unit_attaches_to_the_entity_in_that_unit(memory_env):
    g = mem._empty()
    g['entities'] = [_entity('entity:S:m:A', 'A', 'S'), _entity('entity:S:m:B', 'B', 'S', etype='concept'),
                     _entity('entity:R:m:A', 'A', 'R')]
    g['relations'] = [{'source': 'A', 'target': 'B', 'rel': 'uses', 'unit': 'S/m'}]
    mem.save_memory(memory_env, None, g)
    graph = connections.build_memory_hierarchy(memory_env)
    assert ('entity:S:m:A', 'entity:S:m:B') in _edges(graph)


def test_memory_relations_to_self_or_unknown_names_add_no_edge(memory_env):
    g = mem._empty()
    g['entities'] = [_entity('entity:R:m:A', 'A', 'R'), _entity('entity:R:m:B', 'B', 'R', etype='concept')]
    g['relations'] = [{'source': 'A', 'target': 'A', 'rel': 'self'},
                      {'source': 'A', 'target': 'Ghost', 'rel': 'ghost'},
                      {'source': 'A', 'target': 'B', 'rel': 'uses'}]
    mem.save_memory(memory_env, None, g)
    graph = connections.build_memory_hierarchy(memory_env)
    assert graph['dep_edges'] == [{'source': 'entity:R:m:A', 'target': 'entity:R:m:B',
                                   'weight': 1, 'rel': 'uses'}]
    assert graph['meta']['counts']['deps'] == 1


def test_a_lesson_without_an_id_is_skipped_and_the_root_total_counts_leaves(memory_env):
    g = mem._empty()
    g['entities'] = [_entity('entity:R:m:A', 'A', 'R'),
                     {'name': 'no id', 'type': 'lesson', 'summary': 'x', 'status': 'approved'},
                     {'id': 'lesson:s:1', 'name': 'L', 'type': 'lesson', 'summary': 'y',
                      'status': 'pending'}]
    mem.save_memory(memory_env, None, g)
    graph = connections.build_memory_hierarchy(memory_env)
    nodes = {n['id']: n for n in graph['nodes']}
    assert not any(n.get('label') == 'no id' for n in graph['nodes'])
    assert nodes['lessons:']['total_files'] == 1
    assert nodes['lesson:s:1']['dim'] is True
    assert nodes['root:']['total_files'] == 2


def test_a_lesson_with_a_non_text_id_is_skipped_not_fatal(memory_env):
    """connections.py:966-968: the lessons loop calls `startswith` on the id, so an
    int id (truthy) raised AttributeError and the whole hierarchy failed to build."""
    g = mem._empty()
    g['entities'] = [_entity('entity:R:m:A', 'A', 'R'),
                     {'id': 5, 'name': 'int id', 'type': 'lesson', 'summary': 'x',
                      'status': 'approved'},
                     {'id': 'lesson:s:1', 'name': 'L', 'type': 'lesson', 'summary': 'y',
                      'status': 'approved'}]
    mem.save_memory(memory_env, None, g)
    nodes = {n['id']: n for n in connections.build_memory_hierarchy(memory_env)['nodes']}
    assert 'lesson:s:1' in nodes and 5 not in nodes
