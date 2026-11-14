"""T-1858 · round-27 probes for claude_sessions/memory.py: the graph file's shape,
encoding and version gates, the save-after-load path, what reaches the rendered
digest, and bounded work on large graphs. Existing suites (test_gaps11_memory_a/b,
test_gaps15_memory_a/b, test_gaps18_memory_a/b, test_memory*.py) pin the forget
pass, auto_cycle, _add_unlinked_mentions and the refresh loop; these probes do not
repeat them.

Probes (file:line at the worktree tip):
 1. memory.py:90-101, jsonstore.py:37-45  BOM + CRLF graph loads intact (pass)
 2. memory.py:90-101, jsonstore.py:37-45  truncated JSON is moved aside, bytes kept (pass)
 3. memory.py:90-101, jsonstore.py:53-55  a top-level list is quarantined, not loaded (pass)
 4. memory.py:99-101      XFAIL: an OSError read (unreadable, not corrupt) falls through to
                          _empty() and the next save overwrites the healthy graph
 5. memory.py:86          XFAIL: a schema_version 4 graph is saved back as 3
 6. memory.py:83-85       XFAIL: schema < 3 with a non-list entities / non-dict entry
                          raises AttributeError inside load_memory (three shapes)
 7. memory.py:90-101      XFAIL: schema 3 with entities as a string loads unchanged
 8. memory.py:993         XFAIL: a str rank in the graph raises TypeError in _prioritise,
                          reached from refresh before the rank is rewritten (1110, 1259)
 9. memory.py:1783        XFAIL: a str hits value raises TypeError in build_digest_micro
10. memory.py:1480-1497,  NaN and bool hits/rank: no exception, cap holds (pass)
    1410-1412, 1783
11. memory.py:1786        XFAIL: a newline in an entity name opens a markdown heading in the
                          digest (1771 and 1826 share the cause)
12. memory.py:1786        XFAIL: an ESC sequence in an entity name reaches the digest
13. memory.py:1491-1492   relations to a missing name are dropped by _consolidate (pass)
14. memory.py:1431-1468   names merge within one repo only; non-str id tolerated (pass)
15. memory.py:1410        XFAIL: a non-dict entry in a schema 3 graph raises in _consolidate
16. memory.py:1483-1497   850 entities and 100 invalid: cap 500 and invalid cap 40 hold (pass)
17. memory.py:1792-1795   a 300-module digest is trimmed to 250 tokens and keeps the pointer (pass)
18. memory.py:99-101      a corrupt copy never hides a healthy mirror (pass)
19. memory.py:135-147,    secrets: raw in graph.json (at rest), redacted by the digest
    claude_md.py:155,     export seams (claude_md.py:155, memrules.py:127); owner decision,
    memrules.py:127       pinned as current behaviour, not xfailed (pass)

All roots are under tmp_path. events.record, diffview.record and load_settings are
faked. The save path writes only into the project's .archeus/memory directory.
"""
import builtins
import json
import os

import pytest

from claude_sessions import config, diffview, events, memory
from archeus.core.redact import redact

_REAL_OPEN = builtins.open
TOKEN = 'sk-ant-' + 'Ab3dEf7hIj9kLm1n'


@pytest.fixture
def project(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    proj.mkdir()
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(events, 'record', lambda *a, **k: False)
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: None)
    return str(proj)


def _gpath(project):
    return os.path.join(project, memory.MEM_SUBDIR, memory.GRAPH_NAME)


def _put(project, data=None, raw=None):
    p = _gpath(project)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    body = raw if raw is not None else json.dumps(data).encode('utf-8')
    with _REAL_OPEN(p, 'wb') as f:
        f.write(body)
    return body


def _read(project):
    with _REAL_OPEN(_gpath(project), 'rb') as f:
        return f.read()


def _ent(name, **over):
    e = {'id': f'entity:r:m:{name}', 'name': name, 'type': 'concept', 'summary': '',
         'repo': 'r', 'module': 'm', 'valid': True, 'hits': 0, 'rank': 0}
    e.update(over)
    return e


def _graph(entities=None, **over):
    g = {'schema_version': 3, 'entities': entities or [], 'relations': [],
         'summaries': {}, 'repo_summaries': {}, 'module_edges': []}
    g.update(over)
    return g


def test_bom_and_crlf_graph_loads_intact(project):
    """memory.py:90-101 loads through jsonstore, which reads utf-8-sig, so a BOM and
    CRLF line endings must not change the entities or the schema version."""
    data = _graph([_ent('Alpha'), _ent('Beta')])
    raw = b'\xef\xbb\xbf' + json.dumps(data, indent=2).replace('\n', '\r\n').encode('utf-8')
    _put(project, raw=raw)
    g = memory.load_memory(project)
    assert [e['name'] for e in g['entities']] == ['Alpha', 'Beta']
    assert g['schema_version'] == 3


def test_truncated_graph_is_moved_aside_not_overwritten(project):
    """memory.py:90-101 returns the empty graph for a truncated file, and jsonstore.py:37-45
    moves the original to graph.json.corrupt-* so the next save cannot erase it."""
    raw = b'{"schema_version": 3, "entities": [{"name": "Alpha"'
    _put(project, raw=raw)
    g = memory.load_memory(project)
    assert g['entities'] == []
    assert not os.path.exists(_gpath(project))
    gdir = os.path.dirname(_gpath(project))
    kept = [n for n in os.listdir(gdir) if n.startswith('graph.json.corrupt-')]
    assert len(kept) == 1
    with _REAL_OPEN(os.path.join(gdir, kept[0]), 'rb') as f:
        assert f.read() == raw


def test_top_level_list_is_quarantined_not_loaded(project):
    """memory.py:90-101 with jsonstore.py:53-55: a list where a dict is expected is
    treated as corrupt, so the graph is empty and the file is moved aside."""
    _put(project, raw=json.dumps([_ent('Alpha')]).encode('utf-8'))
    g = memory.load_memory(project)
    assert g['entities'] == []
    assert not os.path.exists(_gpath(project))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: memory.py:99-101 an unreadable graph loads as empty and the '
                          'save at memory.py:147 replaces it')
def test_unreadable_graph_is_not_overwritten_by_a_save(project, monkeypatch):
    """memory.py:99-101 checks only last_corruption, so a file jsonstore could not read
    (OSError, jsonstore.py:41-42, left in place) loads as the empty graph. The save that
    follows then replaces the healthy file at memory.py:147. Expected: the bytes survive."""
    healthy = _put(project, _graph([_ent('Alpha')]))
    gp = os.path.abspath(_gpath(project))

    def _open(file, mode='r', *a, **k):
        if os.path.abspath(str(file)) == gp and mode in ('r', 'rb'):
            raise PermissionError(13, 'denied', str(file))
        return _REAL_OPEN(file, mode, *a, **k)
    monkeypatch.setattr(builtins, 'open', _open)

    g = memory.load_memory(project)
    memory.save_memory(project, None, g)
    assert _read(project) == healthy


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: memory.py:86 schema_version forced to 3 on load')
def test_future_schema_version_is_not_downgraded(project):
    """memory.py:86 sets schema_version to SCHEMA_VERSION unconditionally, so a graph
    written by a newer archeus is saved back labelled 3. Expected: the version survives."""
    _put(project, _graph([_ent('Alpha')], schema_version=4, future_field={'k': 1}))
    g = memory.load_memory(project)
    memory.save_memory(project, None, g)
    assert json.loads(_read(project))['schema_version'] == 4


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: memory.py:83-85 setdefault on a non-list entities or a '
                          'non-dict entry raises inside load_memory')
@pytest.mark.parametrize('shape', ['oops', {'a': 1}, [5]],
                         ids=['str', 'dict', 'int-entry'])
def test_old_schema_with_wrong_entity_shape_loads(project, shape):
    """memory.py:82-85 runs for schema < 3 and assumes entities is an iterable of dicts.
    Expected: load_memory returns without raising."""
    _put(project, {'schema_version': 2, 'entities': shape})
    memory.load_memory(project)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: memory.py:90-101 accepts entities as a string; the '
                          'loader checks only the top-level dict (jsonstore.py:53)')
def test_current_schema_with_string_entities_loads_as_list(project):
    """memory.py:90-101: the shape of entities is never checked on load. Expected: a list."""
    _put(project, {'schema_version': 3, 'entities': 'oops'})
    g = memory.load_memory(project)
    assert isinstance(g['entities'], list)


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: memory.py:993 max() of a str rank; reached from '
                          'refresh at memory.py:1110 before the rank is rewritten at 1259')
def test_str_rank_does_not_break_unit_ordering():
    """memory.py:993 compares the stored rank with an int. Expected: ordering still runs."""
    mem = _graph([_ent('Alpha', repo='r', module='m', rank='3')])
    out = memory._prioritise([('r', 'm', ['/x/a.py'])], mem, root='/x')
    assert len(out) == 1


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: memory.py:1783 unary minus on a str hits value in the '
                          'most-used sort of build_digest_micro')
def test_str_hits_does_not_break_the_digest():
    """memory.py:1783 negates hits. Expected: the digest still renders."""
    mem = _graph([_ent('Alpha', hits='3')])
    assert memory.build_digest_micro(mem)


def test_bool_and_nan_hits_and_rank_keep_the_cap(monkeypatch):
    """memory.py:1480-1497 sorts on rank + hits*2. A bool counts as 1 and NaN sorts
    without raising. Expected: no exception and exactly `cap` valid facts survive."""
    monkeypatch.setattr(config, 'load_settings', lambda: {'memory_max_entities': 2})
    nan = float('nan')
    mem = _graph([_ent('Alpha', hits=nan, rank=nan), _ent('Beta', hits=True, rank=1),
                  _ent('Gamma', hits=0, rank=0)])
    memory._consolidate(mem)
    valid = [e for e in mem['entities'] if e.get('type') != 'lesson' and e.get('valid')]
    assert len(valid) == 2
    assert memory.build_digest_micro(mem)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: memory.py:1786 entity name reaches the digest raw; a newline '
                          'opens a markdown heading (also 1771, 1826)')
def test_newline_in_entity_name_cannot_open_a_heading():
    """memory.py:1786 writes the name unescaped into CLAUDE.md. The digest is read as
    instructions, so a name from extracted source must not start a line with '#'."""
    mem = _graph([_ent('Alpha\n# Injected heading', hits=2)])
    digest = memory.build_digest_micro(mem)
    assert not any(line.startswith('#') for line in digest.splitlines())


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: memory.py:1786 control characters in an entity name are '
                      'kept in the digest')
def test_ansi_in_entity_name_is_not_emitted():
    """memory.py:1786 keeps the ESC of a name. Expected: no control character is written."""
    mem = _graph([_ent('Alpha\x1b[2J', hits=2)])
    assert '\x1b' not in memory.build_digest_micro(mem)


def test_relations_to_missing_names_are_dropped_on_consolidate():
    """memory.py:1491-1492 keeps only relations whose both ends are live entities.
    Expected: A->B survives, and A->Ghost and Ghost2->B are dropped."""
    mem = _graph([_ent('A'), _ent('B')],
                 relations=[{'source': 'A', 'target': 'B', 'rel': 'uses'},
                            {'source': 'A', 'target': 'Ghost', 'rel': 'calls'},
                            {'source': 'Ghost2', 'target': 'B', 'rel': 'calls'}])
    memory._consolidate(mem)
    assert [(r['source'], r['target']) for r in mem['relations']] == [('A', 'B')]


def test_names_merge_within_one_repo_and_non_str_id_is_tolerated():
    """memory.py:1431-1468 merges by normalised name inside one repo only. An int id
    is carried through untouched. Expected: 'Foo' and 'foo' in two modules become one
    fact listing both modules, and 'Foo' in another repo stays separate."""
    mem = _graph([_ent('Foo', module='x', id=7),
                  _ent('foo', module='y'),
                  _ent('Foo', repo='other', module='x')])
    memory._consolidate(mem)
    valid = [e for e in mem['entities'] if e.get('type') != 'lesson']
    assert len(valid) == 2
    merged = next(e for e in valid if e.get('repo') == 'r')
    assert merged['modules'] == ['r/x', 'r/y']
    assert merged['id'] == 7


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: memory.py:1410 a non-dict entry in a current-schema graph '
                      'raises inside _consolidate')
def test_non_dict_entry_is_skipped_by_consolidate():
    """memory.py:1410 calls e.get on every entry. Expected: the bad entry is dropped and
    the valid one kept."""
    mem = _graph([5, _ent('A')])
    memory._consolidate(mem)
    assert [e['name'] for e in mem['entities'] if isinstance(e, dict)] == ['A']


def test_very_large_graph_is_capped_and_bounded(monkeypatch):
    """memory.py:1483-1497 evicts to memory_max_entities (default 500) and
    memory.py:1414 keeps at most _INVALID_CAP (40) invalid facts. Expected: 1200 live
    facts become 500, the 100 invalid become 40, and the highest-rank fact survives."""
    live = [_ent(f'Entity{i:04d}', module=f'm{i}', rank=i) for i in range(1200)]
    dead = [_ent(f'Old{i:03d}', module=f'd{i}', valid=False,
                 invalidated_at=f'2026-01-{(i % 28) + 1:02d}T00:00:00') for i in range(100)]
    mem = _graph(live + dead)
    memory._consolidate(mem)
    valid = [e for e in mem['entities'] if e.get('valid') and e.get('type') != 'lesson']
    invalid = [e for e in mem['entities'] if not e.get('valid')]
    assert len(valid) == 500
    assert len(invalid) == memory._INVALID_CAP
    assert any(e['name'] == 'Entity1199' for e in valid)
    assert mem['evicted_entities'] == 700


def test_digest_of_a_wide_graph_fits_the_budget():
    """memory.py:1792-1795 trims from the end until the digest fits max_tokens, and the
    recall pointer is never the line dropped. Expected: a 300-module graph with 50
    long lessons fits in 250 tokens and ends with the pointer."""
    ents = [_ent(f'Mod{i}', module=f'mod{i}', hits=i % 7) for i in range(300)]
    ents += [_ent(f'Lesson{i}', type='lesson', status='approved', confidence=0.9,
                  summary='word ' * 60) for i in range(50)]
    mem = _graph(ents, summaries={f'r/mod{i}': f'Module {i} does things.' for i in range(300)},
                 module_edges=[{'source': f'r/mod{i}', 'target': f'r/mod{i + 1}', 'weight': i}
                               for i in range(40)])
    digest = memory.build_digest_micro(mem, max_tokens=250)
    assert memory.tokens_estimate(digest) <= 250
    assert digest.splitlines()[-1].startswith('Detail on demand')


def test_corrupt_project_copy_does_not_hide_healthy_mirror(project, tmp_path):
    """memory.py:99-100 skips a corrupt copy and goes on to the next directory, so a
    healthy mirror under the encoded folder is what loads."""
    folder = str(tmp_path / 'enc')
    _put(folder, _graph([_ent('Mirror')]))
    _put(project, raw=b'{"schema_version": 3, "entities": [')
    g = memory.load_memory(project, folder)
    assert [e['name'] for e in g['entities']] == ['Mirror']


def test_secret_is_stored_raw_and_redacted_only_at_export(project):
    """Owner decision, pinned as current behaviour. save_memory (memory.py:135-147) writes
    summaries unredacted; the digest is redacted at export by claude_md.py:155 and
    memrules.py:127. The token is caught by redact(), so the export seams do the work."""
    assert redact(TOKEN) != TOKEN
    mem = _graph([_ent('Alpha')], summaries={'r/m': f'authenticates with {TOKEN}'})
    memory.save_memory(project, None, mem)
    assert TOKEN.encode() in _read(project)
    digest = memory.build_digest_micro(mem)
    assert TOKEN in digest
    assert TOKEN not in redact(digest)
