"""fyq691 (T-2508 F5/F6): a scan's save must not drop a pinned lesson.

apply_decay runs on the scan's copy, where a lesson pinned during the scan is
still unpinned, so it can be evicted there; the save must put the pinned lesson
back. A lesson id reused by a new lesson must not inherit the old status (owner
ruling, see the xfail).
"""
import copy

import pytest

from claude_sessions import memory


def _lesson(id_, status='approved', name=None):
    return {'id': id_, 'name': name or id_, 'type': 'lesson', 'summary': 'summary ' + id_,
            'kind': 'decision', 'confidence': 0.5, 'status': status, 'sid': 's0',
            'sids': ['s0'], 'last_used': 0, 'valid': True}


@pytest.fixture
def store(monkeypatch):
    state = {'graph': {'entities': [], 'session_counter': 0, 'lessons_scanned': {}}}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: copy.deepcopy(state['graph']))

    def _save(p, f, m):
        state['graph'] = copy.deepcopy(m)
        return True
    monkeypatch.setattr(memory, 'save_memory', _save)
    return state


def test_a_pinned_lesson_evicted_from_the_scan_copy_is_written_back(store):
    store['graph']['entities'] = [_lesson('l1', 'pinned')]
    stale = {'entities': [], 'session_counter': 0, 'lessons_scanned': {}}

    memory.save_scan('/p', '/f', stale)

    assert [e['id'] for e in store['graph']['entities']] == ['l1']
    assert store['graph']['entities'][0]['status'] == 'pinned'


def test_an_unpinned_lesson_evicted_from_the_scan_copy_stays_evicted(store):
    store['graph']['entities'] = [_lesson('l1', 'approved')]
    memory.save_scan('/p', '/f', {'entities': [], 'session_counter': 0, 'lessons_scanned': {}})
    assert store['graph']['entities'] == []


@pytest.mark.xfail(strict=True, reason='OWNER: a reused lesson id inherits an old human status '
                   '(fyq691 T-2508 F6); needs the owner ruling on lesson identity')
def test_a_new_lesson_with_a_reused_id_does_not_inherit_the_old_status(store):
    store['graph']['entities'] = [_lesson('lesson:s1:3', 'approved', name='old text')]
    m = {'entities': [_lesson('lesson:s1:3', 'pending', name='new text')]}

    memory.save_scan('/p', '/f', m)

    assert m['entities'][0]['status'] == 'pending'
