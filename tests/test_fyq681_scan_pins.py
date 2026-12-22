"""A lesson pinned while a scan runs must survive the scan's own saves.

The scan loads the graph once and saves its whole copy back at every checkpoint;
a user's status change written in between was overwritten (fyq681, claim 1).
"""
import copy

import pytest

from claude_sessions import config, conventions, lessons, memory, recall

NOW = '2026-12-04T00:00:00+00:00'


def _lesson(id_, status='approved'):
    return {'id': id_, 'name': id_, 'type': 'lesson', 'summary': 'summary ' + id_,
            'kind': 'decision', 'confidence': 0.5, 'status': status, 'sid': 's0',
            'sids': ['s0'], 'last_used': 0, 'valid': True}


@pytest.fixture
def store(monkeypatch, tmp_path):
    state = {'graph': {'entities': [_lesson('l1')], 'session_counter': 0,
                       'lessons_scanned': {}}}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: copy.deepcopy(state['graph']))

    def _save(p, f, m):
        state['graph'] = copy.deepcopy(m)
        return True
    monkeypatch.setattr(memory, 'save_memory', _save)
    monkeypatch.setattr(memory, 'charge', lambda mem, cost: 0.0)
    monkeypatch.setattr(memory, '_report_progress', lambda *a, **k: None)
    monkeypatch.setattr(memory, '_iso', lambda: NOW)
    monkeypatch.setattr(memory, 'scan_lock_status', lambda p: None)
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(conventions, 'sync_to_global', lambda cfgdir=None: None)
    monkeypatch.setattr(recall, 'hits_log_path', lambda pp, pf: str(tmp_path / 'hits.log'))
    return state


def test_a_pin_made_during_a_lesson_scan_survives_the_scan_saves(store, monkeypatch, tmp_path):
    def extract_and_pin(project_path, proj_folder, sid):
        lessons._set_status(project_path, proj_folder, 'l1', 'pinned')
        return []
    monkeypatch.setattr(lessons, 'extract_lessons', extract_and_pin)

    lessons.scan_sessions(str(tmp_path), '/f', ['s1'])

    assert store['graph']['entities'][0]['status'] == 'pinned'


def test_a_pin_made_during_a_refresh_survives_the_final_save(store, monkeypatch, tmp_path):
    units = [('r', 'm', [str(tmp_path / 'r' / 'x.py')]), ('r', 'n', [str(tmp_path / 'r' / 'y.py')])]
    monkeypatch.setattr(memory, '_units', lambda pp, pf: [])
    monkeypatch.setattr(memory, '_changed_units', lambda root, u, mem: (units, [], {}))
    monkeypatch.setattr(memory, '_unit_corpus', lambda root, f: 'corpus')
    monkeypatch.setattr(memory, '_representative', lambda fs: fs[0])
    monkeypatch.setattr(memory, '_module_graph', lambda pp, pf, units: ({}, {}))
    monkeypatch.setattr(memory, 'drain_dirty', lambda pp: set())
    monkeypatch.setattr(memory, '_consolidate', lambda mem: None)
    monkeypatch.setattr(memory, 'sync_to_claudemd', lambda *a, **k: None)
    monkeypatch.setattr(memory, '_stamp_fresh', lambda *a, **k: None)

    calls = []

    def extract_and_pin(corpus, cwd, unit='', progress=''):
        calls.append(unit)
        if len(calls) == 1:
            lessons._set_status('/p', '/f', 'l1', 'pinned')   # pin lands before the checkpoint save
            return {'entities': [], 'relations': [], 'summary': ''}
        return None                     # second unit fails: the final save runs with no new facts
    monkeypatch.setattr(memory, '_extract', extract_and_pin)

    memory._refresh_locked('/p', '/f', 'proj')

    assert store['graph']['entities'][0]['status'] == 'pinned'
