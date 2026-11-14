"""T-1708: claude_sessions/recall.py probes, round 25, self-carded.

Probes, with the branch each one reaches:
1. retrieve 419, 442-460, render_context 252-326  a budget too small for any fact reports empty False (strict xfail)
2. estimate_surfaces 511, _rule_frontmatter 465-470  a BOM-prefixed rule file hides its frontmatter (strict xfail)
3. retrieve 413-460       a 20k-term query stays inside the budget and still finds the match
4. score_entities 151-154, 172  path hints alone retrieve; an empty query with no hints retrieves nothing
5. score_entities 202     identical evidence keeps graph order (pins current order)
6. score_entities 166-179 a name with an accented word is found by that word; a non-Latin query retrieves nothing
7. _log_hits 370, _hit_name 358, fold_hits 388  backslash, CR, LF and accented names round-trip the sidecar
8. lexical.py:19 via retrieve  an entity named with a non-ASCII word is retrieved by that word (strict xfail: _WORD is ASCII-only)

Already pinned elsewhere and not repeated: budget fit and rendering (test_recall_eval,
test_recall), hits sidecar (test_gaps8_recall_a), rule frontmatter (test_gaps8_recall_b,
test_memrules), episode scoring (test_gaps12_recall_b).
"""

import pytest

from claude_sessions import recall, worklog


def _ent(name, summary='', module='app/store', **kw):
    e = {'name': name, 'type': 'function', 'summary': summary, 'module': module,
         'source_files': [f'{module}/{name.lower()}.py'], 'valid': True}
    e.update(kw)
    return e


def _mem(*entities):
    return {'entities': list(entities), 'relations': [], 'module_edges': []}


def _retrieve(monkeypatch, mem, query, budget=600):
    monkeypatch.setattr(recall.memory, 'load_memory', lambda p, f: mem)
    monkeypatch.setattr(worklog, 'load_worklog', lambda p: [])
    return recall.retrieve('/unused', None, query, budget, log=False)


@pytest.mark.xfail(strict=True, reason="recall.py:442-460 reports empty=False when "
                   "render_context emitted only the header and no fact fit; recall.py:419 "
                   "is the only path that sets empty for a retrieval")
def test_a_budget_too_small_for_any_fact_reports_empty(monkeypatch):
    mem = _mem(_ent('Store', 'keeps the transcript rows for the store module'))
    r = _retrieve(monkeypatch, mem, 'store transcript rows', budget=1)
    assert r['items'] == []
    assert r['empty'] is True


@pytest.mark.xfail(strict=True, reason="recall.py:511 reads rule files without utf-8-sig, so "
                   "a BOM from a Windows editor hides the frontmatter; plugins.py:137 already "
                   "reads its JSON with utf-8-sig")
def test_a_bom_prefixed_rule_file_keeps_its_frontmatter(monkeypatch, tmp_path):
    rules = tmp_path / '.claude' / 'rules'
    rules.mkdir(parents=True)
    body = ('---\ndescription: "archeus memory: app/store"\npaths:\n'
            '  - "app/store/**"\n---\nbody\n')
    (rules / 'archeus-mem-app-store.md').write_bytes(b'\xef\xbb\xbf' + body.encode('utf-8'))
    monkeypatch.setattr(recall.memory, 'load_memory', lambda p, f: {'entities': []})
    rule, = recall.estimate_surfaces(str(tmp_path), None, {})['rules']
    assert (rule['unit'], rule['glob'], rule['scoped']) == ('app/store', 'app/store/**', True)


def test_a_huge_query_stays_inside_the_budget(monkeypatch):
    mem = _mem(_ent('Parser', 'parses the transcript'), _ent('Lexer', 'splits tokens'))
    query = ' '.join(f'term{i}' for i in range(20000)) + ' parser'
    r = _retrieve(monkeypatch, mem, query, budget=600)
    assert 'Parser' in r['items']
    assert r['tokens'] <= 600 * 1.2


def test_path_hints_alone_retrieve_and_an_empty_query_does_not_retrieve():
    mem = _mem(_ent('Store', 'keeps rows', module='app/store'),
               _ent('Lexer', 'splits', module='app/lex'))
    idx = recall.build_index(mem)
    assert [e['name'] for _s, e in recall.score_entities(mem, idx, '', path_hints=['store'])] \
        == ['Store']
    assert recall.score_entities(mem, idx, '') == []
    assert recall.score_entities(mem, idx, '', path_hints=['nothere']) == []


def test_identical_evidence_keeps_graph_order():
    mem = _mem(_ent('Zeta', 'cache layer', module='app/cache'),
               _ent('Alpha', 'cache layer', module='app/cache'))
    idx = recall.build_index(mem)
    names = [e['name'] for _s, e in recall.score_entities(mem, idx, 'cache layer')]
    assert names == ['Zeta', 'Alpha']


def test_an_accented_name_is_found_by_its_accented_word_and_non_latin_queries_find_nothing(monkeypatch):
    mem = _mem(_ent('Café parser', 'parses café input'))
    assert 'Café parser' in _retrieve(monkeypatch, mem, 'CAFÉ parser')['items']
    assert _retrieve(monkeypatch, mem, '日本語 検索 ключ') == {
        'text': '', 'tokens': 0, 'items': [], 'empty': True}


@pytest.mark.xfail(strict=True, reason="lexical.py:19 _WORD is [a-z0-9]+, so a name with an accented "
                   "letter tokenizes to a stopword (the name 'Nandu' with acute accents gives 'and'): "
                   "the entity can never be retrieved by its own name")
def test_an_entity_is_retrieved_by_its_own_accented_name(monkeypatch):
    mem = _mem(_ent('Ñandú', 'parses ñandú input'))
    assert 'Ñandú' in _retrieve(monkeypatch, mem, 'ÑANDÚ')['items']


def test_awkward_names_round_trip_through_the_hits_sidecar(monkeypatch, tmp_path):
    side = tmp_path / 'hits.log'
    monkeypatch.setattr(recall, 'hits_log_path', lambda p, f: str(side))
    names = ['a\\nb', 'c\\', 'd\r\ne', 'Ñandú parser']
    recall._log_hits('', '', names)
    assert recall.hits_pending('', '') == 4
    mem = _mem(*[_ent(n) for n in names])
    assert recall.fold_hits('', '', mem) is True
    assert [e['hits'] for e in mem['entities']] == [1, 1, 1, 1]
    assert not side.exists()
