"""fyq1297: four S3 fixes from the Qwen r62 triage (lesson label, lesson vs entity id,
control characters in the digest, cite_check negated fold)."""
import importlib.util
import pathlib

from claude_sessions import agents, connections, context_inject
from claude_sessions import memory as mem

_CITE = pathlib.Path(__file__).resolve().parents[1] / "tools" / "v2_research" / "cite_check.py"
_spec = importlib.util.spec_from_file_location("cite_check", _CITE)
cite_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cite_check)


def _entity(eid, name, repo='R', module='m', etype='component'):
    return {'id': eid, 'name': name, 'type': etype, 'repo': repo, 'module': module,
            'summary': name, 'valid': True}


def _graph(monkeypatch, entities):
    monkeypatch.setattr(mem, 'load_memory', lambda *a, **k: {'entities': entities, 'relations': []})
    monkeypatch.setattr(agents, 'suggest_agents', lambda *a, **k: [])
    return {n['id']: n for n in connections.build_memory_hierarchy('/nowhere/proj')['nodes']}


def test_lesson_with_null_name_is_labelled_by_its_id(monkeypatch):
    nodes = _graph(monkeypatch, [{'id': 'lesson:s:1', 'name': None, 'type': 'lesson',
                                  'summary': 'x', 'status': 'approved'}])
    assert nodes['lesson:s:1']['label'] == 'lesson:s:1'


def test_lesson_with_an_entity_id_does_not_replace_the_entity_node(monkeypatch):
    nodes = _graph(monkeypatch, [_entity('entity:R:m:A', 'A'),
                                 {'id': 'entity:R:m:A', 'name': 'L', 'type': 'lesson',
                                  'summary': 'y', 'status': 'approved'}])
    assert nodes['entity:R:m:A']['type'] == 'component'
    assert nodes['entity:R:m:A']['label'] == 'A'


def test_short_drops_control_characters_like_the_title_path(monkeypatch):
    assert context_inject._short('a\x07b\x9bc', 50) == 'abc'


def test_cite_check_name_is_negated_only_when_every_mention_is_negated():
    quotes = [('make_thing', True, False), ('make_thing', False, False)]
    assert cite_check.classify(quotes, 2, 2, ['a = 1', 'b = 2', 'c = 3']) == ('GONE', 'make_thing')
