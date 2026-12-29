import json
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import proxy_base


@pytest.fixture(autouse=True)
def _pin_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))


def _daemon():
    return proxy_base.Daemon('probe', '--probe-serve')


def _prewrite(d, record):
    p = d.lock_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(record, f)
    return p


def _old_record():
    return {'pid': 1111, 'port': 8123, 'started': time.time() - 60.0, 'ctime': 12345}


def test_a_failed_publish_leaves_the_previous_lock_intact(monkeypatch):
    d = _daemon()
    _prewrite(d, _old_record())

    def no_space(src, dst, *a, **k):
        raise OSError(28, 'No space left on device')

    monkeypatch.setattr(os, 'replace', no_space)
    d.write_lock(9000)

    data = d.read_lock()
    assert data is not None, 'a failed publish destroyed the lock it guards'
    assert data['pid'] == 1111
    assert data['port'] == 8123
    with open(d.lock_path(), encoding='utf-8') as f:
        assert isinstance(json.load(f), dict)
    leftovers = [n for n in os.listdir(os.path.dirname(d.lock_path()))
                 if n.endswith('.tmp')]
    assert leftovers == [], 'the shared writer must clean its own temp'


def test_the_publish_is_fsynced_before_it_is_named(monkeypatch):
    d = _daemon()
    _prewrite(d, _old_record())

    events = []
    opened = {}
    real_open = os.open
    real_fsync = os.fsync
    real_replace = os.replace

    def spy_open(path, flags, *a, **k):
        fd = real_open(path, flags, *a, **k)
        opened[fd] = str(path)
        events.append(('open', fd, str(path)))
        return fd

    def spy_fsync(fd):
        events.append(('fsync', fd, None))
        return real_fsync(fd)

    def spy_replace(src, dst, *a, **k):
        events.append(('replace', src, dst))
        return real_replace(src, dst, *a, **k)

    monkeypatch.setattr(os, 'open', spy_open)
    monkeypatch.setattr(os, 'fsync', spy_fsync)
    monkeypatch.setattr(os, 'replace', spy_replace)
    d.write_lock(9000)

    kinds = [e[0] for e in events]
    assert 'fsync' in kinds, 'the lock was published without an fsync'
    assert 'replace' in kinds, 'the lock was never published by rename'
    fsync_at = kinds.index('fsync')
    replace_at = kinds.index('replace')
    assert fsync_at < replace_at, 'the rename must not outlive the data it names'
    fsynced_fd = events[fsync_at][1]
    replace_src = events[replace_at][1]
    assert opened.get(fsynced_fd) == replace_src
    assert d.read_lock()['port'] == 9000


def test_the_record_still_round_trips_pid_port_and_ctime():
    d = _daemon()
    d.write_lock('4321')
    data = d.read_lock()
    assert data is not None
    assert data['port'] == 4321 and type(data['port']) is int
    assert data['pid'] == os.getpid()
    assert 'ctime' in data
    assert 'claim' not in data


def test_a_failed_write_is_still_swallowed(monkeypatch):
    d = _daemon()

    def refuse(*a, **k):
        raise OSError('denied')

    monkeypatch.setattr(os, 'makedirs', refuse)
    assert d.write_lock(9000) is None
    assert not os.path.exists(d.lock_path())
