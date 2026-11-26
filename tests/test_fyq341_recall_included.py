"""recall.retrieve reports the entities it injected from its own call, not from a
function attribute that any other retrieve on another thread overwrites."""

from claude_sessions import recall


def _ent(name, summary, module):
    return {'name': name, 'type': 'function', 'summary': summary, 'module': module,
            'source_files': [f'{module}/{name.lower()}.py'], 'valid': True}


GRAPH = {'entities': [_ent('Cache', 'keeps the cache warm', 'app/cache'),
                      _ent('Lexer', 'splits source into tokens', 'app/lexer')],
         'relations': [], 'module_edges': []}


def test_retrieve_items_come_from_its_own_call_when_another_retrieve_runs_inside_it(monkeypatch):
    monkeypatch.setattr(recall.memory, 'load_memory', lambda p, f: GRAPH)
    real = recall.render_context
    nested = {}
    depth = []

    def spy(*args, **kwargs):
        out = real(*args, **kwargs)
        if not depth:
            depth.append(1)
            nested.update(recall.retrieve('/unused', None, 'lexer tokens', log=False))
        return out

    monkeypatch.setattr(recall, 'render_context', spy)
    outer = recall.retrieve('/unused', None, 'cache warm', log=False)
    assert [i for i in outer['items']] == ['Cache']
    assert nested['items'] == ['Lexer']
