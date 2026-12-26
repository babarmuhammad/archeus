"""fyq697: hand-edited graph shapes must not raise in recall (Qwen T-2520
#1, #6, #7, #8)."""
from claude_sessions import recall


def test_module_edges_with_non_dict_entries_do_not_raise():
    recall.build_index({'entities': [], 'module_edges': [None, 'x', {'source': ['a'], 'target': 'b'}]})


def test_episodes_with_mixed_ended_at_types_do_not_raise():
    eps = [(1.0, {'summary': 'deploy cache', 'files': [], 'ended_at': 5}),
           (1.0, {'summary': 'deploy cache', 'files': [], 'ended_at': '2026-01-01'})]
    recall.score_episodes([e for _, e in eps], {'idf': {}, 'avg_len': 1.0}, 'deploy cache deploy')


def test_source_files_given_as_a_tuple_still_give_path_segments():
    assert 'memory' in recall._path_segments({'source_files': ('archeus/memory.py',)})


def test_an_unhashable_entity_name_does_not_raise_in_render():
    recall.render_context([(1.0, {'name': {'a': 1}, 'type': 'concept', 'summary': 's'})], {}, 500)
