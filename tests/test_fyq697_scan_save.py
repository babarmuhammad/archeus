"""fyq697: save_scan must survive a hand-edited persisted graph and must not
restore a pinned lesson twice (Qwen T-2520 #3, #9)."""
import copy

from claude_sessions import memory


def _lesson(id_, status='pinned'):
    return {'id': id_, 'name': id_, 'type': 'lesson', 'summary': 's', 'status': status,
            'valid': True}


def _store(monkeypatch, persisted):
    state = {'graph': None}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: {'entities': copy.deepcopy(persisted)})

    def _save(p, f, m):
        state['graph'] = copy.deepcopy(m)
        return True
    monkeypatch.setattr(memory, 'save_memory', _save)
    return state


def test_a_non_dict_or_unhashable_persisted_entry_does_not_abort_the_save(monkeypatch):
    state = _store(monkeypatch, [None, 5, {'id': ['x'], 'type': 'lesson', 'status': 'pinned'},
                                 _lesson('l1')])
    memory.save_scan('/p', '/f', {'entities': [], 'session_counter': 0, 'lessons_scanned': {}})
    assert [e['id'] for e in state['graph']['entities']] == ['l1']


def test_a_pin_persisted_twice_is_restored_once(monkeypatch):
    state = _store(monkeypatch, [_lesson('l1'), _lesson('l1')])
    memory.save_scan('/p', '/f', {'entities': [], 'session_counter': 0, 'lessons_scanned': {}})
    assert [e['id'] for e in state['graph']['entities']] == ['l1']
