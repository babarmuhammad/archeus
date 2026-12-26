"""T-1520 · Close the test gaps in claude_sessions/memory.py graph consolidation:
duplicate merge, conflict flags and importance cap (_overlap, _consolidate).

Source range: ``claude_sessions/memory.py`` lines 1385-1490 at worktree tip 9df6af9c
(card line numbers were at 96c7af15). Highest-risk branches first: the merge
key and its summed rank, the pin and cap rules, then the invalid-fact bound and
the relation filter.

Candidate probes, not measured coverage:
 1. memory.py:1423-1458  merge within one repo only, rank summed, modules and
                         source_files unioned (cap 6)
                         -> test_consolidate_merges_within_repo_only
 2. memory.py:1426-1428  punctuation-only name is kept under its raw key; C, C++
                         and C# stay distinct (were all keyed to 'c')
                         -> test_consolidate_keeps_punctuation_only_name,
                            test_consolidate_keeps_c_family_names_apart
 3. memory.py:1450-1453  conflict flag at overlap < 0.3, not at exactly 0.3
                         -> test_consolidate_conflict_threshold
 4. memory.py:1454-1457  longer summary wins; a pin on the later entry survives
                         -> test_consolidate_longer_summary_and_pin_survives
 5. memory.py:1468-1478  room = max(0, cap - pinned); pins held out of the cap
                         -> test_consolidate_pins_beat_cap
 6. memory.py:1472-1487  eviction order by rank + hits*2 then summary length;
                         evicted_names capped at 50
                         -> test_consolidate_evicts_lowest_rank_and_caps_names
 7. memory.py:1407-1409  invalid non-lesson facts: newest first, cut to 40, after lessons
                         -> test_consolidate_invalid_cap_newest_first
 8. memory.py:1481-1482  relations kept only when both ends survive
                         -> test_consolidate_relation_filter
 9. memory.py:1402-1403  memory_max_entities of 0 or missing falls back to 500,
                         read on every call
                         -> test_consolidate_cap_setting_fallback
10. memory.py:1385-1392  _overlap: identical 1.0, disjoint 0.0, empty 0.0
                         -> test_overlap_edges
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config, memory  # noqa: E402


def _ent(name, rank=0, hits=0, **kw):
    e = {'name': name, 'type': 'component', 'summary': 'x' * 10, 'repo': 'r',
         'module': 'm', 'rank': rank, 'hits': hits, 'valid': True}
    e.update(kw)
    return e


def _cap(monkeypatch, settings):
    monkeypatch.setattr(config, 'load_settings', lambda: settings)


def _live(mem):
    return [e for e in mem['entities'] if e.get('type') != 'lesson']


def test_consolidate_merges_within_repo_only(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 500})
    mem = memory._empty()
    mem['entities'] = [
        _ent('Parser', repo='app', module='a', rank=3,
             source_files=['a.py', 'b.py', 'c.py', 'd.py']),
        _ent('parser!', repo='app', module='b', rank=4,
             source_files=['c.py', 'e.py', 'f.py', 'g.py']),
        _ent('Parser', repo='other', module='a', rank=10),
    ]
    got = memory._consolidate(mem)
    app = [e for e in _live(got) if e['repo'] == 'app']
    assert len(app) == 1
    assert app[0]['rank'] == 7
    assert app[0]['modules'] == ['app/a', 'app/b']
    assert app[0]['source_files'] == ['a.py', 'b.py', 'c.py', 'd.py', 'e.py', 'f.py']
    other = [e for e in _live(got) if e['repo'] == 'other']
    assert len(other) == 1 and other[0]['rank'] == 10


def test_consolidate_keeps_punctuation_only_name(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 500})
    mem = memory._empty()
    mem['entities'] = [_ent('!!!'), _ent('Keep'), _ent('!!!', rank=2)]
    got = memory._consolidate(mem)
    assert sorted(e['name'] for e in _live(got)) == ['!!!', 'Keep']
    assert next(e for e in _live(got) if e['name'] == '!!!')['rank'] == 2


def test_consolidate_keeps_c_family_names_apart(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 500})
    same = 'programming language used for systems and application code'
    mem = memory._empty()
    mem['entities'] = [_ent('C', summary=same), _ent('C++', summary=same),
                       _ent('C#', summary=same)]
    got = memory._consolidate(mem)
    assert sorted(e['name'] for e in _live(got)) == ['C', 'C#', 'C++']
    assert not got['conflicts']


def test_consolidate_conflict_threshold(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 500})
    edge_a = 'c1 c2 c3 a1 a2'
    edge_b = 'c1 c2 c3 b1 b2 b3 b4 b5'
    assert memory._overlap(edge_a, edge_b) == 0.3
    below_a = 'c1 c2 c3 a1 a2 a3 a4 a5 a6 a7'
    below_b = 'c1 c2 c3 b1'
    assert memory._overlap(below_a, below_b) < 0.3
    mem = memory._empty()
    mem['entities'] = [
        _ent('Edge', summary=edge_a), _ent('edge', summary=edge_b),
        _ent('Below', summary=below_a), _ent('below', summary=below_b),
        _ent('Same', summary='writes rows'), _ent('same', summary='writes rows'),
    ]
    got = memory._consolidate(mem)
    flagged = {e['name'] for e in _live(got) if e.get('conflict')}
    assert flagged == {'Below'}
    assert got['conflicts'] == ['Below']


def test_consolidate_longer_summary_and_pin_survives(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 500})
    mem = memory._empty()
    mem['entities'] = [
        _ent('Cache', summary='short cache', rank=1),
        _ent('cache', summary='a much longer cache description', rank=2,
             status='pinned'),
    ]
    got = memory._consolidate(mem)
    merged = _live(got)
    assert len(merged) == 1
    assert merged[0]['summary'] == 'a much longer cache description'
    assert merged[0]['rank'] == 3
    assert merged[0]['status'] == 'pinned'


def test_consolidate_pins_beat_cap(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 3})
    mem = memory._empty()
    mem['entities'] = [
        _ent('p1', status='pinned'), _ent('p2', status='pinned'),
        _ent('o1', rank=1), _ent('o2', rank=2), _ent('o3', rank=3),
    ]
    got = memory._consolidate(mem)
    names = [e['name'] for e in _live(got)]
    assert names[:2] == ['p1', 'p2']
    assert names[2:] == ['o3']
    assert got['evicted_entities'] == 2
    assert set(got['evicted_names']) == {'o1', 'o2'}


def test_consolidate_evicts_lowest_rank_and_caps_names(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 2})
    mem = memory._empty()
    mem['entities'] = [
        _ent('low', rank=1, summary='short'),
        _ent('mid', rank=1, summary='a much longer summary text'),
        _ent('hi', rank=5),
        _ent('hit', rank=0, hits=3),
    ]
    got = memory._consolidate(mem)
    assert {e['name'] for e in _live(got)} == {'hi', 'hit'}
    assert got['evicted_names'] == ['mid', 'low']
    assert got['evicted_entities'] == 2

    _cap(monkeypatch, {'memory_max_entities': 1})
    mem = memory._empty()
    mem['entities'] = [_ent(f'n{i:02d}', rank=i) for i in range(60)]
    got = memory._consolidate(mem)
    assert [e['name'] for e in _live(got)] == ['n59']
    assert got['evicted_entities'] == 59
    assert len(got['evicted_names']) == 50
    assert got['evicted_names'][0] == 'n58'


def test_consolidate_invalid_cap_newest_first(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 500})
    mem = memory._empty()
    invalid = [_ent(f'gone{i:02d}', valid=False,
                    invalidated_at=f'2026-01-01T00:00:{i:02d}') for i in range(45)]
    lesson = _ent('lesson one', type='lesson', valid=False, invalidated_at='2020')
    mem['entities'] = [lesson] + invalid
    got = memory._consolidate(mem)
    names = [e['name'] for e in got['entities']]
    kept_invalid = [n for n in names if n.startswith('gone')]
    assert kept_invalid == [f'gone{i:02d}' for i in range(44, 4, -1)]
    assert 'lesson one' in names
    assert names.index('lesson one') < names.index(kept_invalid[0])


def test_consolidate_relation_filter(monkeypatch):
    _cap(monkeypatch, {'memory_max_entities': 1})
    mem = memory._empty()
    mem['entities'] = [_ent('kept', rank=9), _ent('gone', rank=0)]
    mem['relations'] = [
        {'source': 'kept', 'target': 'kept', 'type': 'uses'},
        {'source': 'kept', 'target': 'gone', 'type': 'uses'},
        {'source': 'gone', 'target': 'kept', 'type': 'uses'},
        {'source': 'kept', 'target': 'nowhere', 'type': 'uses'},
    ]
    got = memory._consolidate(mem)
    assert got['relations'] == [{'source': 'kept', 'target': 'kept', 'type': 'uses'}]


def test_consolidate_cap_setting_fallback(monkeypatch):
    settings = {'memory_max_entities': 0}
    _cap(monkeypatch, settings)

    def fresh():
        m = memory._empty()
        m['entities'] = [_ent(f'e{i}', rank=i) for i in range(501)]
        return m

    assert memory._consolidate(fresh())['evicted_entities'] == 1
    settings.clear()
    assert memory._consolidate(fresh())['evicted_entities'] == 1
    settings['memory_max_entities'] = 2
    assert memory._consolidate(fresh())['evicted_entities'] == 499


def test_overlap_edges():
    assert memory._overlap('alpha beta', 'alpha beta') == 1.0
    assert memory._overlap('Alpha, beta!', 'alpha BETA') == 1.0
    assert memory._overlap('alpha', 'beta') == 0.0
    assert memory._overlap('', '') == 0.0
    assert memory._overlap(None, None) == 0.0
    assert memory._overlap('a', '') == 0.0
