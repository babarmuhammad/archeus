"""Reinforcement hits must survive a failed or interrupted graph save.

fold_hits used to delete the sidecar before the caller saved the graph: a failed
save lost the hits, and a save followed by a failed delete counted them twice
(fyq681, claim 2).
"""
import copy
import os
import time

import pytest

from claude_sessions import config, memory, recall


@pytest.fixture
def world(monkeypatch, tmp_path):
    state = {'graph': {'entities': [{'name': 'alpha', 'type': 'fact', 'summary': 'alpha',
                                     'repo': 'r', 'module': 'm', 'valid': True, 'hits': 0}],
                       'session_counter': 0},
             'fail': False}
    side = str(tmp_path / 'hits.log')
    monkeypatch.setattr(recall, 'hits_log_path', lambda pp, pf: side)

    def save(p, f, m):
        if state['fail']:
            return False
        state['graph'] = copy.deepcopy(m)
        return True
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: copy.deepcopy(state['graph']))
    monkeypatch.setattr(memory, 'save_memory', save)
    monkeypatch.setattr(memory, '_changed_units', lambda root, units, mem: ([], [], {}))
    monkeypatch.setattr(memory, '_units', lambda pp, pf: [])
    monkeypatch.setattr(memory, 'drain_dirty', lambda pp: set())
    monkeypatch.setattr(memory, '_stamp_fresh', lambda *a, **k: None)
    monkeypatch.setattr(memory, '_iso', lambda: '2026-12-04T00:00:00+00:00')
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    return state, side


def _hits(state):
    return state['graph']['entities'][0]['hits']


def test_hits_survive_a_failed_graph_save_and_count_once_on_retry(world):
    state, side = world
    folder = os.path.dirname(side)
    recall._log_hits('p', 'f', ['alpha', 'alpha'])

    state['fail'] = True
    memory._refresh_locked('p', 'f', 'proj')
    assert _hits(state) == 0
    kept = [f for f in os.listdir(folder) if '.fold.' in f]
    assert kept and open(os.path.join(folder, kept[0]), encoding='utf-8').read().count('alpha') == 2

    state['fail'] = False
    old = time.time() - 7200     # a fold file is only re-read once it is older than FOLD_ORPHAN_AGE
    for f in kept:
        os.utime(os.path.join(folder, f), (old, old))
    memory._refresh_locked('p', 'f', 'proj')
    assert _hits(state) == 2


def test_a_fold_file_left_after_a_save_is_not_counted_twice(world, monkeypatch):
    state, side = world
    folder = os.path.dirname(side)
    recall._log_hits('p', 'f', ['alpha', 'alpha'])

    def remove_fails(path):
        raise OSError('delete interrupted')
    monkeypatch.setattr(recall.os, 'remove', remove_fails)
    memory._refresh_locked('p', 'f', 'proj')
    assert _hits(state) == 2
    leftover = [f for f in os.listdir(folder) if '.fold.' in f]
    assert leftover, 'the test needs the fold file to survive the interrupted delete'

    monkeypatch.undo()
    monkeypatch.setattr(recall, 'hits_log_path', lambda pp, pf: side)
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: copy.deepcopy(state['graph']))
    monkeypatch.setattr(memory, 'save_memory',
                        lambda p, f, m: (state.__setitem__('graph', copy.deepcopy(m)), True)[1])
    monkeypatch.setattr(memory, '_changed_units', lambda root, units, mem: ([], [], {}))
    monkeypatch.setattr(memory, '_units', lambda pp, pf: [])
    monkeypatch.setattr(memory, 'drain_dirty', lambda pp: set())
    monkeypatch.setattr(memory, '_stamp_fresh', lambda *a, **k: None)
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    old = time.time() - 7200
    for f in leftover:
        os.utime(os.path.join(folder, f), (old, old))
    recall._log_hits('p', 'f', ['alpha'])
    memory._refresh_locked('p', 'f', 'proj')

    assert _hits(state) == 3
