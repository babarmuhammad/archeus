"""Gap tests for the stalest-first queue and the build loop in gui_api.

The order decides which project spends next, the busy pause and the account
stop decide when it spends, and the sweep cap decides how long it keeps going.
Every Claude call, lock and flash is faked here; nothing reads a real config.
"""
import os
import threading

import pytest

from claude_sessions import gui, gui_api, memory, quota, store, ui
from harness import Sandbox


def _store_under(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(store, 'project_folder',
                        lambda cfgdir, enc: str(tmp_path / enc))


def _base(monkeypatch, tmp_path, stale=lambda p, f: True):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(gui_api, '_LAST_REFRESH', {})
    monkeypatch.setattr(gui_api, 'machine_busy', lambda exclude='': '')
    monkeypatch.setattr(quota, 'reason', lambda cfgdir=None: '')
    monkeypatch.setattr(quota, 'is_limit_error', lambda text: False)
    monkeypatch.setattr(memory, 'is_stale', stale)
    flashes = []
    monkeypatch.setattr(ui, 'flash', flashes.append)
    return flashes


def _row(name, cfgdir=''):
    return {'path': '/p/' + name, 'folder': '/f/' + name, 'name': name,
            'cfgdir': cfgdir, 'pending': 0, 'built': True, 'at': '2026-01-01'}


def _refresh_fake(monkeypatch, results=None, calls=None):
    results = results or {}
    calls = [] if calls is None else calls

    def fake(path, folder, auto_cap=6, cfgdir=None):
        calls.append(path)
        r = results.get(path, {'ok': True, 'extracted': 1, 'lessons': 0, 'pending': 0})
        if r is False:
            return False
        gui_api._LAST_REFRESH[os.path.abspath(path)] = r
        return True
    monkeypatch.setattr(gui_api, '_refresh_project', fake)
    return calls


def _proj(name, hidden=False):
    return {'path': '/p/' + name, 'name': name, 'encoded': 'E' + name,
            'primary_cfgdir': '', 'hidden': hidden}


def test_queue_order_sort_key(monkeypatch, tmp_path):
    """More pending first; at equal pending, never-built before built; then the
    oldest generated_at. Hidden projects never make the list."""
    _store_under(monkeypatch, tmp_path)
    specs = {'a': (2, [1], '2026-05-01'),
             'b': (2, [], ''),
             'c': (2, [1], '2026-01-01'),
             'd': (5, [1], '2026-09-01'),
             'e': (0, [], '')}
    projects = [_proj(n) for n in specs] + [_proj('h', hidden=True)]
    monkeypatch.setattr(gui, 'list_projects', lambda: projects)

    def load(path, folder=None):
        pend, ents, at = specs[path.rsplit('/', 1)[1]]
        return {'entities': ents, 'pending_units': pend, 'generated_at': at}
    monkeypatch.setattr(memory, 'load_memory', load)

    assert [r['name'] for r in gui_api._queue_order()] == ['d', 'b', 'c', 'a', 'e']


def test_queue_order_skips_unreadable(monkeypatch, tmp_path):
    """A project whose folder or memory cannot be read is left out, and the
    rest of the queue is still built."""
    _store_under(monkeypatch, tmp_path)
    projects = [_proj('ok'), _proj('nofolder'), _proj('noload')]
    monkeypatch.setattr(gui, 'list_projects', lambda: projects)

    real_folder = store.project_folder

    def folder(cfgdir, enc):
        if enc == 'Enofolder':
            raise ValueError('not a project folder name')
        return real_folder(cfgdir, enc)

    def load(path, folder=None):
        if path.endswith('noload'):
            raise OSError('unreadable')
        return {'entities': [1], 'pending_units': 1, 'generated_at': '2026-01-01'}
    monkeypatch.setattr(store, 'project_folder', folder)
    monkeypatch.setattr(memory, 'load_memory', load)

    assert [r['name'] for r in gui_api._queue_order()] == ['ok']


def test_queue_order_missing_fields(monkeypatch, tmp_path):
    """Missing name falls back to the path, None pending is 0, None generated_at
    is the empty string, and a project with no entities counts as never built."""
    _store_under(monkeypatch, tmp_path)
    monkeypatch.setattr(gui, 'list_projects', lambda: [
        {'path': '/p/x', 'encoded': 'Ex', 'primary_cfgdir': '', 'hidden': False}])
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: {
        'pending_units': None, 'generated_at': None})

    assert gui_api._queue_order() == [{
        'path': '/p/x', 'folder': str(tmp_path / 'Ex'), 'name': '/p/x',
        'cfgdir': '', 'pending': 0, 'built': False, 'at': ''}]


def test_build_queue_empty_backlog(monkeypatch, tmp_path):
    """Nothing to build: the loop ends at once with the zeroed result and never
    asks a project to refresh."""
    _base(monkeypatch, tmp_path)
    monkeypatch.setattr(gui_api, '_queue_order', lambda: [])
    refreshed = _refresh_fake(monkeypatch)

    assert gui_api.build_queue(None) == {'built': 0, 'failed': 0, 'accounts_blocked': []}
    assert refreshed == []


def test_build_queue_cancel_before_start(monkeypatch, tmp_path):
    """A job cancelled before its first project raises JobCancelled and touches
    nothing: no refresh and no heartbeat."""
    _base(monkeypatch, tmp_path)
    monkeypatch.setattr(gui_api, '_queue_order', lambda: [_row('a')])
    refreshed = _refresh_fake(monkeypatch)
    job = {'id': 'j1', 'cancel_event': threading.Event(), 'beat': 0}
    job['cancel_event'].set()

    with pytest.raises(gui_api.JobCancelled):
        gui_api.build_queue(job)
    assert refreshed == []
    assert job['beat'] == 0


def test_build_queue_busy_cap_shape(monkeypatch, tmp_path):
    """When the machine stays busy the queue gives up after the wait cap. Its
    result has 'stopped' and no 'accounts_blocked' key, unlike the normal
    return. Pinned as current behaviour, not a defect."""
    flashes = _base(monkeypatch, tmp_path)
    monkeypatch.setattr(gui_api, 'machine_busy',
                        lambda exclude='': 'a Claude session is live')
    monkeypatch.setattr(gui_api, '_queue_order', lambda: [_row('a')])
    refreshed = _refresh_fake(monkeypatch)
    monkeypatch.setattr(gui_api, 'QUEUE_WAIT', 0)
    monkeypatch.setattr(gui_api, 'QUEUE_MAX_WAITS', 2)

    assert gui_api.build_queue(None) == {'built': 0, 'failed': 0, 'stopped': 'busy'}
    assert flashes == ['Paused — a Claude session is live',
                       'Paused — a Claude session is live',
                       'Stopped waiting — a Claude session is live']
    assert refreshed == []


def test_build_queue_blocks_account_on_quota(monkeypatch, tmp_path):
    """A quota reason on one account skips every project under that cfgdir, in
    this sweep and later ones, and the account is reported as blocked."""
    calls = []
    flashes = _base(monkeypatch, tmp_path, stale=lambda p, f: p not in calls)
    rows = [_row('one', 'A'), _row('two', 'A'), _row('three', 'B')]
    monkeypatch.setattr(gui_api, '_queue_order', lambda: list(rows))
    monkeypatch.setattr(quota, 'reason',
                        lambda cfgdir=None: 'weekly limit' if cfgdir == 'A' else '')
    _refresh_fake(monkeypatch, calls=calls)

    assert gui_api.build_queue(None) == {
        'built': 1, 'failed': 0, 'accounts_blocked': ['A']}
    assert calls == ['/p/three']
    assert flashes == ['one skipped — weekly limit',
                       'three (3/3) — building modules…',
                       'three — 1 module(s), 0 lesson(s)']


def test_build_queue_stale_and_locked_skipped(monkeypatch, tmp_path):
    """A project that is not stale is passed over silently. One whose refresh
    returns False (scan lock held elsewhere) counts as neither done nor failed."""
    flashes = _base(monkeypatch, tmp_path, stale=lambda p, f: p != '/p/fresh')
    monkeypatch.setattr(gui_api, '_queue_order',
                        lambda: [_row('fresh'), _row('locked')])
    refreshed = _refresh_fake(monkeypatch, results={'/p/locked': False})

    assert gui_api.build_queue(None) == {'built': 0, 'failed': 0, 'accounts_blocked': []}
    assert refreshed == ['/p/locked']
    assert flashes == ['locked (2/2) — building modules…']


def test_build_queue_ok_and_failed_paths(monkeypatch, tmp_path):
    """An ok result counts as done and flashes module and lesson counts. A failed
    result counts as failed, flashes the first 120 characters of the error, and
    a limit error blocks that account."""
    calls = []
    flashes = _base(monkeypatch, tmp_path, stale=lambda p, f: p not in calls)
    monkeypatch.setattr(gui_api, '_queue_order',
                        lambda: [_row('ok'), _row('bad', 'A')])
    monkeypatch.setattr(quota, 'is_limit_error', lambda text: 'rate limit' in text)
    err = 'rate limit reached ' + 'z' * 200
    _refresh_fake(monkeypatch, calls=calls, results={
        '/p/ok': {'ok': True, 'extracted': 3, 'lessons': 2, 'pending': 0},
        '/p/bad': {'ok': False, 'error': err}})

    assert gui_api.build_queue(None) == {
        'built': 1, 'failed': 1, 'accounts_blocked': ['A']}
    assert flashes == ['ok (1/2) — building modules…',
                       'ok — 3 module(s), 2 lesson(s)',
                       'bad (2/2) — building modules…',
                       'bad failed — ' + err[:120]]


def test_build_queue_sweep_cap(monkeypatch, tmp_path):
    """A project that stays stale is rebuilt every sweep until the sweep cap.
    Each sweep spends real Claude calls, so the cap is the cost ceiling."""
    _base(monkeypatch, tmp_path)
    monkeypatch.setattr(gui_api, '_queue_order', lambda: [_row('a')])
    calls = _refresh_fake(monkeypatch)

    assert gui_api.build_queue(None) == {'built': 20, 'failed': 0, 'accounts_blocked': []}
    assert len(calls) == gui_api.QUEUE_MAX_SWEEPS == 20
