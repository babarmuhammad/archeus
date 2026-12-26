"""fyq677: T-2487 findings #1 (non-finite number in the dead-model cache),
#2 (lock timeout swallowed) and #5 (cache vanished between isfile and open)."""

import builtins
import contextlib
import json
import os

import pytest

from claude_sessions import omniroute, proc


@pytest.fixture
def cache(tmp_path, monkeypatch):
    p = tmp_path / 'omniroute-dead.json'
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(p))
    return p


def test_a_nan_already_in_the_cache_does_not_block_later_saves(cache):
    cache.write_text('{"glm/x": {"status": "gone", "ts": NaN}}', encoding='utf-8')
    omniroute.save_dead([{'id': 'mdl/new', 'ok': True, 'status': 'works'}])
    assert 'mdl/new' in json.loads(cache.read_text(encoding='utf-8'))


def test_a_lock_timeout_is_recorded_as_an_event(cache, monkeypatch):
    from claude_sessions import events

    @contextlib.contextmanager
    def busy(path, wait=10.0, stale=30.0):
        raise TimeoutError(path)
        yield  # pragma: no cover

    seen = []
    monkeypatch.setattr(proc, 'file_lock', busy)
    monkeypatch.setattr(events, 'record', lambda src, msg, **kw: seen.append((src, msg)))
    omniroute.save_dead([{'id': 'a', 'ok': True, 'status': 'works'}])
    assert seen and seen[0][0] == 'omniroute'


def test_a_cache_that_vanishes_before_the_read_still_takes_the_fresh_verdicts(cache, monkeypatch):
    cache.write_text('{}', encoding='utf-8')
    real_open = builtins.open

    def vanished(path, *a, **kw):
        if os.fspath(path) == str(cache):
            raise FileNotFoundError(path)
        return real_open(path, *a, **kw)

    monkeypatch.setattr(builtins, 'open', vanished)
    omniroute.save_dead([{'id': 'a', 'ok': True, 'status': 'works'}])
    monkeypatch.setattr(builtins, 'open', real_open)
    assert 'a' in json.loads(cache.read_text(encoding='utf-8'))
