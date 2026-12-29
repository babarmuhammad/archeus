"""T-3415: a refused repos-cache write must be announced the way every other writer announces one.

`repos._save_cache` checked `os.path.abspath(_cache_file()) in jsonstore.unreadable` by hand
and returned False. The refusal was right and the data was safe — and silent: no `jsonstore`
event, so the user sees a cache that never updates with no line explaining why. Every other
writer (config, worklog, memory, loops, hooks, quota) calls `jsonstore.refused(path)`, which
refuses *and* records the event `jsonstore.save` records.

Pins:
  · the cache path in `jsonstore.unreadable` -> `_save_cache` returns False, nothing is
    written, and exactly one `jsonstore` refusal event is recorded, identical to save()'s.
    The raw membership check records nothing, so replacing `refused()` with it fails here.
  · the same through the real OS-error trigger (a directory at the cache path), with the
    module's own `_load_cache` doing the marking.
  · a readable cache path (not in `unreadable`) -> the write still happens, no event.

State is isolated: `jsonstore.unreadable` / `_os_error` / `_reason` are replaced per test,
`CLAUDE_CONFIG_DIR` and `ARCHEUS_HOME` point at tmp_path (and `config.config_dir`, which
`repos._cache_file` reads, is a module constant set at import), every write lands under
tmp_path, and `repos._fields` is faked to raise so git can never run.
"""

import json
import os
import time

import pytest

from claude_sessions import config as cfg
from claude_sessions import events, jsonstore, repos


@pytest.fixture
def recorded(monkeypatch):
    """Every `events.record` call made during the test, as (src, msg, kwargs)."""
    calls = []
    monkeypatch.setattr(events, 'record',
                        lambda src, msg, **kw: calls.append((src, msg, kw)) or True)
    return calls


def _isolate(monkeypatch, tmp_path):
    """Redirect the cache into tmp_path and hand this test its own jsonstore state."""
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    os.makedirs(cfg.config_dir, exist_ok=True)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, '_os_error', set())
    monkeypatch.setattr(jsonstore, '_reason', {})

    def no_fields(*a, **k):
        raise AssertionError('git must not run here')
    monkeypatch.setattr(repos, '_fields', no_fields)
    return os.path.abspath(repos._cache_file())


def _payload():
    return {'repos': {'alpha': {'at': time.time(), 'dirty': 0}}}


def _refusal_of(recorded):
    return [(src, msg) for src, msg, _kw in recorded if src == 'jsonstore']


def test_a_refused_cache_save_records_the_refusal_event(tmp_path, monkeypatch, recorded):
    key = _isolate(monkeypatch, tmp_path)
    # The card's trigger: the cache path is in `jsonstore.unreadable`. `_load_cache`
    # clears the flag for a file it can read, so the read is stubbed out and the flag
    # is set directly — the writer's check, not the file, is under test.
    monkeypatch.setattr(repos, '_load_cache', lambda: {})
    jsonstore.unreadable.add(key)

    # the event save() records for the same path, as the reference wording
    assert jsonstore.save(repos._cache_file(), {}) is False
    reference, = _refusal_of(recorded)
    assert os.path.basename(repos._cache_file()) in reference[1]
    recorded.clear()

    assert repos._save_cache(_payload()) is False
    assert _refusal_of(recorded) == [reference]        # a raw membership check records nothing
    assert not os.path.exists(repos._cache_file()), 'a refused save must not write the cache'


def test_the_os_error_trigger_refuses_and_records_without_stubs(tmp_path, monkeypatch, recorded):
    # no `_load_cache` stub here: a directory at the cache path is the OS error that
    # puts the path in `unreadable` in the first place, and `_load_cache` marks it
    key = _isolate(monkeypatch, tmp_path)
    os.makedirs(repos._cache_file())

    assert repos._save_cache(_payload()) is False
    assert key in jsonstore.unreadable
    assert len(_refusal_of(recorded)) == 1
    # write_json_atomic names its temp `<path>.<pid>.<tid>.<hex>.tmp` in the same
    # directory: none of it may exist, the refusal comes before any write
    assert not [f for f in os.listdir(cfg.config_dir) if f.endswith('.tmp')]


def test_a_readable_cache_path_is_still_written(tmp_path, monkeypatch, recorded):
    _isolate(monkeypatch, tmp_path)
    payload = _payload()

    assert repos._save_cache(payload) is True
    with open(repos._cache_file(), encoding='utf-8') as f:
        assert json.load(f)['repos'] == payload['repos']
    assert recorded == [], 'a write that was never refused must not record a refusal'


def test_a_path_never_read_is_not_refused(tmp_path, monkeypatch, recorded):
    # the empty-set case for `refused()`: nothing in `unreadable`, so the writer runs
    _isolate(monkeypatch, tmp_path)
    jsonstore.unreadable.add(os.path.abspath(str(tmp_path / 'some-other-file.json')))

    assert repos._save_cache(_payload()) is True
    assert os.path.exists(repos._cache_file())
    assert recorded == []
