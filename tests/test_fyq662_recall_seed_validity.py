"""expand_relations must not walk out of a superseded seed (T-2440 F10).

The validity filter guards the neighbour lookup tables only; a seed passed in
directly with valid=False still injected its neighbours. Superseded facts are
history only, whichever way they arrive."""

from claude_sessions import recall


def test_superseded_seed_injects_no_neighbours():
    old = {'name': 'old', 'repo': 'r', 'module': 'm', 'valid': False, 'type': 'fact'}
    live = {'name': 'live', 'repo': 'r', 'module': 'm', 'valid': True, 'type': 'fact'}
    mem = {'entities': [old, live], 'relations': []}
    index = {'rel_adj': {'old': [('live', 'relates')]}, 'mod_adj': {}}
    assert recall.expand_relations(mem, index, [(1.0, old)], hops=1) == []
