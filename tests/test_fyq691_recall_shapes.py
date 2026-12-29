"""fyq691 (T-2508 F4/F8): hand-editable graph fields are shaped before use.

source_files, relations and their endpoints come from the project's memory
JSON; a foreign type must not raise out of render_context (the hook would then
silently drop all project memory) and a string must not be read as a list of
one-letter files.
"""
from claude_sessions import recall


def _ent(**kw):
    e = {'name': 'a', 'type': 'module', 'summary': 's'}
    e.update(kw)
    return e


def test_source_files_given_as_a_string_is_not_split_into_letters():
    out, _cost = recall.render_context([(1.0, _ent(source_files='usage.py'))], {}, 500)
    assert 'u, s' not in out


def test_source_files_of_a_foreign_type_does_not_raise():
    recall.render_context([(1.0, _ent(source_files=5))], {}, 500)


def test_relations_given_as_a_dict_do_not_raise():
    recall.render_context([(1.0, _ent())], {'relations': {'a': {'source': 'a'}}}, 500)


def test_relations_given_as_pairs_do_not_raise():
    recall.render_context([(1.0, _ent())], {'relations': [['a', 'b']]}, 500)


def test_a_relation_whose_source_is_missing_on_a_nameless_entity_does_not_raise():
    nameless = {'type': 'module', 'summary': 's'}
    recall.render_context([(1.0, nameless)], {'relations': [{'target': None}]}, 500)
