"""T-2029: round-2 probes for claude_sessions/connections.py (write_graph_html, the memory
hierarchy builder) and claude_sessions/recall.py + recall_hook.py (budget and query types).

Earlier probes are not repeated here: test_gaps27_cs_connections_a (cache shapes, CRLF,
HTML escaping, graph writer twice, open_graph fallback), test_gaps27_cs_recall_a (partial
graphs, budget boundaries, CRLF sidecars) and test_gaps27_cs_small_hooks_a.

Strict xfails name the defect as file:line. Seams: config.config_dir, connections
._discover_repos, agents.suggest_agents, recall.hits_log_path and sys.stdin are replaced;
every path lives under tmp_path. No subprocess, no network.
"""

import io
import json
import os
import sys

import pytest

from claude_sessions import agents as _ag
from claude_sessions import config, connections, recall, recall_hook
from claude_sessions import memory as mem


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


def _memory_file(proj):
    return os.path.join(proj, mem.MEM_SUBDIR, mem.GRAPH_NAME)


def _write_raw(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def _entity(**over):
    e = {'id': 'entity:R:m:A', 'name': 'A', 'type': 'component', 'repo': 'R', 'module': 'm',
         'summary': 'a', 'valid': True, 'hits': 0, 'rank': 0}
    e.update(over)
    return e


def _write_memory(proj, entities, relations=()):
    doc = {'schema_version': 3, 'entities': list(entities), 'relations': list(relations)}
    _write_raw(_memory_file(proj), json.dumps(doc))


def _nodes_by_id(graph):
    return {n['id']: n for n in graph['nodes']}


# ── connections.write_graph_html ──────────────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/connections.py:1082-1083 open(p, "w") truncates '
                          'the existing graph page before render_html runs, so a failed render empties it')
def test_a_failed_render_keeps_the_previous_graph_html(proj, monkeypatch):
    """connections.py:1082-1083: open(p, 'w') truncates the file before render_html runs
    inside the write call, so a render or write failure leaves an empty graph page
    where the last good one was. The graph page is regenerated on demand, so the
    previous copy should survive a failed rewrite."""
    graph = connections.build_hierarchy(proj)
    path = connections.write_graph_html(graph, proj)
    with open(path, 'wb') as f:
        f.write(b'PREVIOUS GRAPH')

    def boom(*_a, **_k):
        raise RuntimeError('render failed')

    monkeypatch.setattr(connections, 'render_html', boom)
    connections.write_graph_html(graph, proj)

    with open(path, 'rb') as f:
        assert f.read() == b'PREVIOUS GRAPH'


# ── connections.build_memory_hierarchy: wrong types and numerics ──────────────

def test_a_memory_entity_with_nan_hits_and_rank_is_counted_as_zero(proj):
    """connections.py:873-877 _num: int(nan) raises ValueError, which _num catches and
    returns 0. A NaN written as a JSON literal is accepted by json.loads and must
    not discard the entity or the graph."""
    _write_memory(proj, [_entity(hits=float('nan'), rank=float('nan'))])
    graph = connections.build_memory_hierarchy(proj)
    node = _nodes_by_id(graph)['entity:R:m:A']
    assert node['rank'] == 0
    assert node['total_files'] == 1


@pytest.mark.xfail(strict=True, raises=OverflowError,
                   reason='defect: claude_sessions/connections.py:873-877 _num catches only '
                          'TypeError and ValueError; int(inf) raises OverflowError and aborts '
                          'build_memory_hierarchy for the whole memory graph')
def test_an_infinite_rank_does_not_discard_the_memory_graph(proj):
    _write_memory(proj, [_entity(rank=float('inf')), _entity(id='entity:R:m:B', name='B')])
    graph = connections.build_memory_hierarchy(proj)
    assert 'entity:R:m:B' in _nodes_by_id(graph)


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/connections.py:916 name2id[e["name"]] is a dict '
                          'key write, so a list name raises TypeError and the whole memory graph is lost')
def test_an_entity_with_a_list_name_does_not_discard_the_memory_graph(proj):
    _write_memory(proj, [_entity(name=['A']), _entity(id='entity:R:m:B', name='B')])
    graph = connections.build_memory_hierarchy(proj)
    assert 'entity:R:m:B' in _nodes_by_id(graph)


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/connections.py:907 "mrepo:" + repo raises '
                          'TypeError on a non-string repo and the whole memory graph is lost')
def test_an_entity_with_a_numeric_repo_does_not_discard_the_memory_graph(proj):
    _write_memory(proj, [_entity(repo=7), _entity(id='entity:R:m:B', name='B', repo='R')])
    graph = connections.build_memory_hierarchy(proj)
    assert 'entity:R:m:B' in _nodes_by_id(graph)


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/connections.py:926 name2id.get(r.get("source")) '
                          'raises TypeError on an unhashable source, discarding the whole memory graph')
def test_a_relation_with_a_list_source_keeps_the_graph(proj):
    _write_memory(proj, [_entity()], [{'source': ['A'], 'target': 'A', 'rel': 'uses'}])
    graph = connections.build_memory_hierarchy(proj)
    assert 'entity:R:m:A' in _nodes_by_id(graph)


@pytest.mark.xfail(strict=True, raises=RecursionError,
                   reason='defect: claude_sessions/connections.py:917 and 974-976 an entity id '
                          'equal to a namespace id (mrepo:R) replaces the repo node, the parent links '
                          'form a cycle and _leaves recurses without bound')
def test_an_entity_id_that_collides_with_a_repo_node_id_does_not_loop(proj):
    _write_memory(proj, [_entity(id='mrepo:R', name='A', repo='R', module='m')])
    connections.build_memory_hierarchy(proj)


def test_a_non_dict_entity_row_is_skipped_and_others_survive(proj):
    _write_memory(proj, ['junk', _entity(id='entity:R:m:B', name='B')])
    graph = connections.build_memory_hierarchy(proj)
    assert 'entity:R:m:B' in _nodes_by_id(graph)


# ── recall.retrieve and recall_hook.main: budget and query types ──────────────

@pytest.fixture
def recall_world(proj, monkeypatch, tmp_path):
    monkeypatch.setattr(recall, 'hits_log_path', lambda p, f: str(tmp_path / 'hits.log'))
    _write_memory(proj, [_entity(id='entity:r:m:alpha', name='alpha', repo='r', module='m',
                                 summary='alpha handles billing')])
    return proj


def _hook_stdin(monkeypatch, cwd, prompt):
    payload = json.dumps({'hook_event_name': 'UserPromptSubmit', 'cwd': cwd, 'prompt': prompt})
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(payload.encode('utf-8'))))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)


def _settings(monkeypatch, budget):
    monkeypatch.setattr(config, 'load_settings',
                        lambda: {'memory_prompt_hook': True, 'memory_budget': budget})


def test_the_hook_injects_context_with_a_numeric_budget(recall_world, monkeypatch, capsys):
    """Control for the xfail below: the same fixture injects context when the budget is an int."""
    _settings(monkeypatch, 600)
    _hook_stdin(monkeypatch, recall_world, 'alpha billing')
    assert recall_hook.main() == 0
    out = json.loads(capsys.readouterr().out)
    assert 'alpha' in out['hookSpecificOutput']['additionalContext']


@pytest.mark.parametrize('budget', ['600', None])
@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/recall_hook.py:56 passes a non-numeric '
                          'memory_budget to recall.py:438 (seed_cost < budget * 0.5), which raises '
                          'TypeError out of main(); only the __main__ wrapper turns it into exit 0')
def test_the_hook_main_does_not_raise_on_a_non_numeric_budget(recall_world, monkeypatch, budget):
    _settings(monkeypatch, budget)
    _hook_stdin(monkeypatch, recall_world, 'alpha billing')
    assert recall_hook.main() == 0


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/recall.py:428 (query or "").strip() raises '
                          'AttributeError for a non-string query instead of returning the empty result')
def test_retrieve_with_a_non_string_query_returns_empty(recall_world):
    r = recall.retrieve(recall_world, None, 12345, 600, log=False)
    assert r['empty'] is True
