"""Gap tests for the Memory tab state payload (gui_api.api_memory_state).

The top entities, the defaults the tab shows when nothing is stored, the
fallbacks when a lookup fails, and the arguments each lookup is given.
"""
import pytest

from claude_sessions import gui_api, hooks, lessons, memhub, memory, recall
from harness import Sandbox


def _state(entities=(), mem=None, settings=None):
    return {'mem': {} if mem is None else mem, 'entities': list(entities),
            'lessons': [], 'pending': [], 'hook_on': True, 'rules_on': False,
            'auto_on': False, 'settings': settings, 'est': {'tokens': 1}}


def _q(tmp_path):
    return {'path': str(tmp_path / 'proj'), 'enc': 'Ex', 'cfgdir': 'C'}


def _wire(monkeypatch, tmp_path, st, calls):
    Sandbox(monkeypatch, tmp_path)
    (tmp_path / 'proj').mkdir(exist_ok=True)
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(tmp_path / 'proj'), 'Ex', None)])

    def state(path, folder):
        calls['state'] = (path, folder)
        return st

    def written(path, folder):
        calls['written'] = (path, folder)
        return 1700000000.5

    def dirty(path):
        calls['dirty'] = (path,)
        return 4

    def hits(path, folder):
        calls['hits'] = (path, folder)
        return 6

    def folder_of(cfgdir, enc):
        calls['folder'] = (cfgdir, enc)
        return 'FOLDER'

    monkeypatch.setattr(memhub, '_state', state)
    monkeypatch.setattr(memhub, 'last_written', written)
    monkeypatch.setattr(lessons, 'pending_sids', lambda folder, mem: ['s1', 's2'])
    monkeypatch.setattr(memory, 'dirty_count', dirty)
    monkeypatch.setattr(recall, 'hits_pending', hits)
    monkeypatch.setattr(gui_api, '_folder', folder_of)
    monkeypatch.setattr(hooks, 'TEMPLATES', {'memory-stale-on-change': {'entry': {}}})
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(gui_api, '_template_installed', lambda h, d, tpl: True)


def test_memory_state_top_eight_by_hits(monkeypatch, tmp_path):
    """Only entities with truthy hits are ranked, highest first, and only the
    first eight are returned. Zero, None and missing hits are left out."""
    ents = [{'name': 'e%d' % h, 'hits': h} for h in range(1, 11)]
    ents += [{'name': 'zero', 'hits': 0}, {'name': 'none', 'hits': None},
             {'name': 'missing'}]
    _wire(monkeypatch, tmp_path, _state(entities=ents), {})

    out = gui_api.api_memory_state(_q(tmp_path), None)

    assert [t['name'] for t in out['top']] == [
        'e10', 'e9', 'e8', 'e7', 'e6', 'e5', 'e4', 'e3']
    assert out['n_entities'] == 13


def test_memory_state_top_item_shape(monkeypatch, tmp_path):
    """Each top item is exactly name, hits and module, with '' for a missing
    name or module."""
    ents = [{'name': 'n', 'hits': 3}, {'hits': 2, 'module': 'm'}]
    _wire(monkeypatch, tmp_path, _state(entities=ents), {})

    out = gui_api.api_memory_state(_q(tmp_path), None)

    assert out['top'] == [{'name': 'n', 'hits': 3, 'module': ''},
                          {'name': '', 'hits': 2, 'module': 'm'}]


def test_memory_state_unscanned_failure_zero(monkeypatch, tmp_path):
    """When the unscanned count cannot be computed it is 0, and the rest of the
    payload still comes back."""
    _wire(monkeypatch, tmp_path, _state(entities=[{'name': 'a', 'hits': 1}]), {})

    def boom(folder, mem):
        raise OSError('gone')
    monkeypatch.setattr(lessons, 'pending_sids', boom)

    out = gui_api.api_memory_state(_q(tmp_path), None)

    assert out['n_unscanned'] == 0
    assert out['n_entities'] == 1
    assert out['dirty'] == 4
    assert out['generated_at'] == ''


def _unreadable(*a):
    raise RuntimeError('unreadable')


@pytest.mark.parametrize('templates, installed, expected', [
    ({}, lambda *a: True, False),
    ({'memory-stale-on-change': {'entry': {}}}, lambda *a: True, True),
    ({'memory-stale-on-change': {'entry': {}}}, lambda *a: False, False),
    ({'memory-stale-on-change': {'entry': {}}}, _unreadable, False),
])
def test_memory_state_dirty_hook_states(monkeypatch, tmp_path, templates,
                                        installed, expected):
    """dirty_hook is True only when the template exists and is installed; a
    lookup that raises reads as not installed."""
    _wire(monkeypatch, tmp_path, _state(), {})
    monkeypatch.setattr(hooks, 'TEMPLATES', templates)
    monkeypatch.setattr(gui_api, '_template_installed', installed)

    out = gui_api.api_memory_state(_q(tmp_path), None)

    assert out['dirty_hook'] is expected


@pytest.mark.parametrize('settings, budget, interval', [
    (None, 600, 3600),
    ({'memory_budget': 0, 'auto_memory_interval': 0}, 0, 0),
])
def test_memory_state_settings_defaults_and_zero_kept(monkeypatch, tmp_path,
                                                      settings, budget, interval):
    """Missing settings give the defaults. A stored 0 is kept, not replaced by
    the default."""
    _wire(monkeypatch, tmp_path, _state(settings=settings), {})

    out = gui_api.api_memory_state(_q(tmp_path), None)

    assert out['budget'] == budget
    assert out['auto_interval'] == interval


def test_memory_state_cost_fields(monkeypatch, tmp_path):
    """Missing cost is 0, the cost history is a copy of the stored list, and the
    counters are coerced to int."""
    hist = [0.1, 0.2]
    mem = {'last_cost_usd': None, 'cost_usd_total': None, 'cost_history': hist,
           'pending_units': '3', 'last_extracted': '2'}
    _wire(monkeypatch, tmp_path, _state(mem=mem), {})

    out = gui_api.api_memory_state(_q(tmp_path), None)

    assert out['last_cost_usd'] == 0
    assert out['cost_usd_total'] == 0
    assert out['cost_history'] == [0.1, 0.2]
    assert out['cost_history'] is not hist
    assert out['pending_units'] == 3
    assert out['last_extracted'] == 2


def test_memory_state_eviction_and_conflicts(monkeypatch, tmp_path):
    """Eviction count is an int, the names and conflicts are copies, and a
    missing stale count is 0."""
    names = ['a', 'b']
    conflicts = [{'x': 1}]
    mem = {'evicted_entities': '4', 'evicted_names': names,
           'conflicts': conflicts, 'stale_count': None}
    _wire(monkeypatch, tmp_path, _state(mem=mem), {})

    out = gui_api.api_memory_state(_q(tmp_path), None)

    assert out['evicted'] == 4
    assert out['evicted_names'] == ['a', 'b'] and out['evicted_names'] is not names
    assert out['conflicts'] == [{'x': 1}] and out['conflicts'] is not conflicts
    assert out['stale'] == 0


def test_memory_state_passes_path_and_folder(monkeypatch, tmp_path):
    """The folder comes from the request's cfgdir and enc, and every lookup that
    is per-project gets the path and that folder."""
    calls = {}
    _wire(monkeypatch, tmp_path, _state(), calls)
    q = _q(tmp_path)

    out = gui_api.api_memory_state(q, None)

    assert calls['folder'] == ('C', 'Ex')
    assert calls['state'] == (q['path'], 'FOLDER')
    assert calls['written'] == (q['path'], 'FOLDER')
    assert calls['hits'] == (q['path'], 'FOLDER')
    assert calls['dirty'] == (q['path'],)
    assert out['dirty'] == 4
    assert out['hits_pending'] == 6


def test_memory_state_written_and_est_passthrough(monkeypatch, tmp_path):
    """The last-written epoch and the est block are returned as the lookups
    give them, with no formatting."""
    _wire(monkeypatch, tmp_path, _state(), {})

    out = gui_api.api_memory_state(_q(tmp_path), None)

    assert out['written'] == 1700000000.5
    assert out['est'] == {'tokens': 1}
