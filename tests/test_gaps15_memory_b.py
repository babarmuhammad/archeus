"""T-1494 · Close the test gaps in claude_sessions/memory.py unlinked-mention
edges, repo rollup and module graph (1491-1568: _add_unlinked_mentions,
_rollup_summaries, _module_graph).

Source range: ``claude_sessions/memory.py`` lines 1491-1568 inclusive at tip
d90db18a. Highest-risk uncovered branches, mention-edge writer first (it mutates
the graph recall reads), then the rollup cap, then the module graph:

 1. memory.py:1495-1514  a name of length >= 4 found as a whole word in another
                         entity's summary adds a 'mentions' edge
                         -> test_mentions_adds_whole_word_edge
 2. memory.py:1498,1508  names shorter than 4 are ignored; 'cache' inside
                         'cachedir' is not linked -> test_mentions_short_and_substring_ignored
 3. memory.py:1495-1496  an existing relation in either direction suppresses a new edge
                         -> test_mentions_dedupes_both_directions
 4. memory.py:1506-1507  a self-mention is skipped -> test_mentions_skips_self
 5. memory.py:1508       a name with regex metacharacters goes through re.escape
                         -> test_mentions_regex_metachars
 6. memory.py:1515-1516  cap stops after cap added edges -> test_mentions_cap_stops_early
 7. memory.py:1500-1503  empty or None summary is skipped
                         -> test_mentions_skip_empty_summary
 8. memory.py:1524-1534  top per_repo modules by rank, missing summaries skipped,
                         trailing '.' stripped, joined '; ' -> test_rollup_top_by_rank_and_join
 9. memory.py:1536-1537  a rollup over 220 chars is cut to 220 plus an ellipsis; exactly
                         220 is kept whole -> test_rollup_truncates_at_220
10. memory.py:1545-1568  unit edges aggregate, self-unit edges dropped, rank sums both
                         ends, edges sorted by weight -> test_module_graph_aggregates_and_drops_self_edges;
                         a build_hierarchy failure gives ([], {}) -> test_module_graph_failure_returns_empty

Not kept as a test: memory.py:1509 mem['relations'].append raises KeyError when
a memory lacks 'relations'. The only caller is reached after load_memory, and
_migrate sets the key, so no user-producible path exists; pinning the KeyError
would enshrine a crash, not a premise.

Observation for the report, not a test: an entry without a 'name' is not in the
name list, but it is still iterated as a source, so a nameless entry whose summary
names another entity appends an edge with source None. No producer is known.

connections.build_hierarchy is faked. All paths are under tmp_path. No subprocess,
no network, no real home.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import connections, memory    # noqa: E402


def _ent(name, summary, module='m', repo='r'):
    return {'name': name, 'summary': summary, 'repo': repo, 'module': module}


def _mention(source, target, unit):
    return {'source': source, 'target': target, 'rel': 'mentions', 'unit': unit}


def test_mentions_adds_whole_word_edge():
    mem = {'relations': []}
    reg = [_ent('Scheduler', 'Calls the Dispatcher loop.', module='m1'),
           _ent('Dispatcher', 'Core.', module='m2')]
    memory._add_unlinked_mentions(mem, reg)
    assert mem['relations'] == [_mention('Scheduler', 'Dispatcher', 'r/m1')]


def test_mentions_short_and_substring_ignored():
    mem = {'relations': []}
    reg = [_ent('Loader', 'reads cachedir and the api', module='a'),
           _ent('cache', 'x', module='b'),
           _ent('api', 'y', module='c')]
    memory._add_unlinked_mentions(mem, reg)
    assert mem['relations'] == []


def test_mentions_dedupes_both_directions():
    mem = {'relations': [{'source': 'Beta', 'target': 'Alpha', 'rel': 'calls'}]}
    reg = [_ent('Alpha', 'uses beta'), _ent('Beta', 'uses alpha')]
    memory._add_unlinked_mentions(mem, reg)
    assert mem['relations'] == [{'source': 'Beta', 'target': 'Alpha', 'rel': 'calls'}]


def test_mentions_skips_self():
    mem = {'relations': []}
    reg = [_ent('Alpha', 'alpha again')]
    memory._add_unlinked_mentions(mem, reg)
    assert mem['relations'] == []


def test_mentions_regex_metachars():
    mem = {'relations': []}
    reg = [_ent('c++x', 'nope', module='a'),
           _ent('Parser', 'wraps c++x and more', module='b')]
    memory._add_unlinked_mentions(mem, reg)
    assert mem['relations'] == [_mention('Parser', 'c++x', 'r/b')]


def test_mentions_cap_stops_early():
    mem = {'relations': []}
    reg = [_ent('Ingest', 'feeds alpha, bravo and gamma', module='i'),
           _ent('Alpha', '', module='a'),
           _ent('Bravo', '', module='b'),
           _ent('Gamma', '', module='g')]
    assert memory._add_unlinked_mentions(mem, reg, cap=2) is None
    assert [r['target'] for r in mem['relations']] == ['Alpha', 'Bravo']


def test_mentions_skip_empty_summary():
    mem = {'relations': []}
    reg = [{'name': 'Ghost', 'summary': '', 'repo': 'r', 'module': 'g'},
           {'name': 'Phantom', 'summary': None, 'repo': 'r', 'module': 'p'},
           _ent('Gamma', 'uses alpha', module='c'),
           _ent('Alpha', 'x', module='a')]
    memory._add_unlinked_mentions(mem, reg)
    assert mem['relations'] == [_mention('Gamma', 'Alpha', 'r/c')]


def test_rollup_top_by_rank_and_join():
    units = [('r', 'a', []), ('r', 'b', []), ('r', 'c', []),
             ('r', 'd', []), ('r', 'e', [])]
    summaries = {'r/a': 'Alpha does x.', 'r/b': 'Bravo does y',
                 'r/c': 'Charlie.', 'r/d': 'Delta z.'}
    unit_rank = {('r', 'a'): 1, ('r', 'b'): 5, ('r', 'c'): 3,
                 ('r', 'd'): 9, ('r', 'e'): 10}
    out = memory._rollup_summaries(units, summaries, unit_rank)
    assert out == {'r': 'Delta z; Bravo does y'}


def test_rollup_truncates_at_220():
    units = [('r', 'm', [])]
    over = memory._rollup_summaries(units, {'r/m': 'x' * 300}, {})
    assert over == {'r': 'x' * 220 + '…'}
    exact = memory._rollup_summaries(units, {'r/m': 'y' * 220}, {})
    assert exact == {'r': 'y' * 220}


def _units(tmp_path):
    return [('r1', 'm1', [str(tmp_path / 'r1' / 'a.py'), str(tmp_path / 'r1' / 'z.py')]),
            ('r2', 'm2', [str(tmp_path / 'r2' / 'b.py'), str(tmp_path / 'r2' / 'c.py')])]


def test_module_graph_aggregates_and_drops_self_edges(tmp_path, monkeypatch):
    edges = [
        {'source': 'file:r1/a.py', 'target': 'file:r2/b.py', 'weight': 2},
        {'source': 'file:r2/b.py', 'target': 'file:r2/c.py', 'weight': 3},
        {'source': 'file:r1/a.py', 'target': 'file:r1/z.py', 'weight': 1},
        {'source': 'file:r2/b.py', 'target': 'file:r1/a.py', 'weight': 5},
    ]
    monkeypatch.setattr(connections, 'build_hierarchy',
                        lambda project_path, proj_folder: {'dep_edges': edges})
    got_edges, rank = memory._module_graph(str(tmp_path), None, _units(tmp_path))
    assert got_edges == [
        {'source': 'r2/m2', 'target': 'r1/m1', 'weight': 5},
        {'source': 'r1/m1', 'target': 'r2/m2', 'weight': 2},
    ]
    assert rank == {('r1', 'm1'): 9, ('r2', 'm2'): 13}


def test_module_graph_failure_returns_empty(tmp_path, monkeypatch):
    def boom(project_path, proj_folder):
        raise RuntimeError('hierarchy unavailable')

    monkeypatch.setattr(connections, 'build_hierarchy', boom)
    assert memory._module_graph(str(tmp_path), None, _units(tmp_path)) == ([], {})
