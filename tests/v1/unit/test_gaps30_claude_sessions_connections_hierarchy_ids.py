"""T-3273 (maps to T-9349): reserved-id handling in build_memory_hierarchy.

The entity loop skips an id that this function already owns (`root:`, `mrepo:*`,
`mmod:*` — connections.py:928-929) but the lessons loop only skips a *missing*
id (:955-956) while `add()` writes unconditionally (:912-916). So one lesson
entity whose id reads like a place in the tree (`lessons:`, `root:`,
`mrepo:<repo>`, `mmod:<repo>/<module>`, `agents:`, `agent:proj:<name>`) silently
replaces that node's dict: the group/root/repo node becomes a lesson and every
node that hung under it is reparented onto a leaf, while `counts` (:1015-1020)
still reports the branch as present.

`build_memory_hierarchy` is a pure transform of the cached memory graph apart
from one agents probe, so the tests feed it a graph (memory.load_memory is
replaced, agents.suggest_agents is stubbed) and read the nodes back by id.
"""

from claude_sessions import agents as _ag
from claude_sessions import connections, memory


def _graph(monkeypatch, ents):
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: {'entities': ents,
                                                                  'relations': []})
    monkeypatch.setattr(_ag, 'suggest_agents', lambda *a, **k: [])
    graph = connections.build_memory_hierarchy('/proj/x')
    return {n['id']: n for n in graph['nodes']}


def test_a_lesson_cannot_take_the_repository_node(monkeypatch):
    """connections.py:957 — the entity loop skips a reserved id (:928-929), the
    lesson loop has no such check, and add() overwrites."""
    nodes = _graph(monkeypatch, [
        {'id': 'e1', 'name': 'Auth', 'type': 'component', 'repo': 'docs', 'module': 'core'},
        {'id': 'mrepo:docs', 'name': 'Retries hide flakiness', 'type': 'lesson'},
    ])
    assert nodes['mrepo:docs']['type'] == 'repo'
    assert nodes['mrepo:docs']['label'] == 'docs'
    assert 'mrepo:docs' not in [n for n in nodes if nodes[n]['type'] == 'lesson']


def test_a_lesson_cannot_take_the_root_or_the_lessons_group(monkeypatch):
    for taken in ('root:', 'lessons:'):
        nodes = _graph(monkeypatch, [
            {'id': 'e1', 'name': 'Auth', 'type': 'component', 'repo': 'docs', 'module': 'core'},
            {'id': taken, 'name': 'Whatever', 'type': 'lesson'},
        ])
        assert nodes[taken]['type'] == ('root' if taken == 'root:' else 'lessons_group')
        assert nodes[taken]['parent'] == ('root:' if taken != 'root:' else None)


def test_an_ordinary_lesson_still_renders(monkeypatch):
    """the guard must not cost the branch it protects"""
    nodes = _graph(monkeypatch, [
        {'id': 'e1', 'name': 'Auth', 'type': 'component', 'repo': 'docs', 'module': 'core'},
        {'id': 'lesson:retries-hide-flakiness', 'name': 'Retries hide flakiness',
         'type': 'lesson', 'summary': 's', 'status': 'pending'},
    ])
    n = nodes['lesson:retries-hide-flakiness']
    assert (n['parent'], n['type'], n['dim']) == ('lessons:', 'lesson', True)
    assert nodes['lessons:']['type'] == 'lessons_group'


def test_a_lesson_cannot_take_a_module_group_or_an_agent_node(monkeypatch):
    """the same overwrite also applies to `mmod:` and to the ids the agents
    block creates after the lessons loop runs (:970, :976)."""
    nodes = _graph(monkeypatch, [
        {'id': 'e1', 'name': 'Auth', 'type': 'component', 'repo': 'docs', 'module': 'core'},
        {'id': 'mmod:docs/core', 'name': 'Stolen module', 'type': 'lesson'},
        {'id': 'agents:', 'name': 'Stolen group', 'type': 'lesson'},
        {'id': 'agent:proj:reviewer', 'name': 'Stolen agent', 'type': 'lesson'},
    ])
    assert nodes['mmod:docs/core']['type'] == 'module_group'
    assert nodes['mmod:docs/core']['parent'] == 'mrepo:docs'
    assert nodes['e1']['parent'] == 'mmod:docs/core'
    # the three colliding lessons are skipped, so the graph has no lesson node
    assert [n for n in nodes if nodes[n]['type'] == 'lesson'] == []


def test_ordinary_ids_are_untouched_by_the_guard(monkeypatch):
    """the guard is about reserved ids only: a namespaced entity id and an
    ordinary `lesson:` id still render normally."""
    nodes = _graph(monkeypatch, [
        {'id': 'entity:docs:core:Auth', 'name': 'Auth', 'type': 'component',
         'repo': 'docs', 'module': 'core'},
        {'id': 'lesson:beats-work', 'name': 'Beats work', 'type': 'lesson'},
    ])
    assert nodes['entity:docs:core:Auth']['type'] == 'component'
    assert nodes['lesson:beats-work']['type'] == 'lesson'
    assert nodes['lesson:beats-work']['parent'] == 'lessons:'
