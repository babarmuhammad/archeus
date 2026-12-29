"""Sites that refuse a write over an unreadable state file say so, the way save() does.

F10: config, worklog, memory, loops, hooks and quota return False for an unreadable
file without a refusal event. Each must record the same event save() records.
F4: the refusal is recorded while the caller holds its lock (OWNER, strict xfail).
"""

import contextlib
import os

import pytest

from claude_sessions import config, events, hooks, jsonstore, loops, memory, quota, worklog


@pytest.fixture
def recorded(monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, '_os_error', set())
    calls = []
    monkeypatch.setattr(events, 'record',
                        lambda src, msg, **kw: calls.append((src, msg, kw)) or True)
    return calls


def _unparseable(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('{')
    jsonstore.load(path, expect=dict, quarantine=False)
    assert os.path.abspath(path) in jsonstore.unreadable


def _config(tmp_path, monkeypatch):
    path = str(tmp_path / 'archeus.json')
    monkeypatch.setattr(config, 'settings_file', path)
    _unparseable(path)
    return path, lambda: config.save_settings({})


def _worklog(tmp_path, monkeypatch):
    proj = str(tmp_path / 'proj')
    path = worklog.worklog_path(proj)
    _unparseable(path)
    return path, lambda: worklog.save_worklog(proj, [])


def _memory(tmp_path, monkeypatch):
    proj, folder = str(tmp_path / 'proj'), str(tmp_path / 'folder')
    path = os.path.join(memory._mem_dirs(proj, folder)[0], memory.GRAPH_NAME)
    _unparseable(path)
    return path, lambda: memory.save_memory(proj, folder, {})


def _loops(tmp_path, monkeypatch):
    cfg = str(tmp_path / 'acct')
    path = loops.registry_path(cfg)
    _unparseable(path)
    return path, lambda: loops._save([], cfg)


def _hooks(tmp_path, monkeypatch):
    cfg = str(tmp_path / 'acct')
    path = hooks.settings_path_for(cfg)
    _unparseable(path)
    return path, lambda: hooks._save({}, cfg)


def _quota(tmp_path, monkeypatch):
    path = str(tmp_path / 'archeus-limits.json')
    monkeypatch.setattr(quota, 'latch_file', lambda: path)
    os.makedirs(path)                       # a directory at the path: an OS-error read
    jsonstore.load(path, quarantine=False)
    assert os.path.abspath(path) in jsonstore.unreadable
    return path, lambda: quota.note_limit(str(tmp_path / 'acct'))


SITES = {'config': _config, 'worklog': _worklog, 'memory': _memory,
         'loops': _loops, 'hooks': _hooks, 'quota': _quota}


@pytest.mark.parametrize('site', sorted(SITES))
def test_a_refused_sibling_write_records_the_same_event_as_save(
        tmp_path, monkeypatch, recorded, site):
    path, call = SITES[site](tmp_path, monkeypatch)
    jsonstore.save(path, {})
    (_, reference, _), = recorded
    assert os.path.basename(path) in reference
    recorded.clear()

    assert call() is False
    assert [msg for _, msg, _ in recorded] == [reference]


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a refusal is recorded while the caller holds its lock (quota._latch_lock here, '
    'also worklog lock, SETTINGS_EDIT and diffview _index_lock), and events.record can wait up '
    'to 5 s for the event-log lock. Recommend jsonstore queues the refusal and each caller '
    'records it after its lock is released. Outside this card: diffview.py is not in its file '
    'list, and tests/test_fyq1428_refusal_events.py pins a synchronous record.'))
def test_a_refusal_is_not_recorded_while_the_callers_lock_is_held(tmp_path, monkeypatch):
    path, _ = _quota(tmp_path, monkeypatch)
    state = {'held': False}
    seen = []

    @contextlib.contextmanager
    def flag_lock():
        state['held'] = True
        try:
            yield
        finally:
            state['held'] = False

    monkeypatch.setattr(quota, '_latch_lock', flag_lock)
    monkeypatch.setattr(events, 'record',
                        lambda src, msg, **kw: seen.append(state['held']) or True)
    quota.note_limit(str(tmp_path / 'acct'))
    assert seen and not any(seen)
