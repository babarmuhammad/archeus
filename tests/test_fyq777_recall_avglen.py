from claude_sessions import recall


def test_avg_len_averages_only_the_entities_that_can_be_retrieved():
    live = {'name': 'cache key', 'summary': 'a b c d e', 'valid': True}
    dead = {'name': 'x', 'summary': '', 'valid': False}
    idx = recall.build_index({'entities': [live, dead]})
    assert idx['ent_lens'][0] > 1
    assert idx['avg_len'] == idx['ent_lens'][0]
