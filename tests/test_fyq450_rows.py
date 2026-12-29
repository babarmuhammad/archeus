# Triage r56 T-2346..2367 OPEN-FREE rows built in fyq450: one red test per row.
import os
import threading
import time
from contextlib import contextmanager

import pytest


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    home = str(tmp_path / 'archeus-home')
    cdir = str(tmp_path / 'claude-config')
    os.makedirs(cdir)
    monkeypatch.setenv('ARCHEUS_HOME', home)
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', cdir)
    return tmp_path


def test_2349_f1_nan_in_sibling_field_does_not_break_cache_save(cfg, monkeypatch):
    from claude_sessions import repos
    monkeypatch.setattr(repos._c, 'config_dir', str(cfg / 'claude-config'))
    path = repos._cache_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    now = time.time()
    with open(path, 'w', encoding='utf-8') as f:
        f.write('{"repos": {"/x": {"at": %r, "idx": null, "dirty": Infinity}}}' % now)
    repos._save_cache({'repos': {}})   # must not raise ValueError from allow_nan=False


def test_2348_f1_undecodable_lock_token_does_not_escape_release(cfg, monkeypatch):
    from claude_sessions import quota
    monkeypatch.setattr(quota, 'latch_file', lambda: str(cfg / 'archeus-limits.json'))
    lock = str(cfg / 'archeus-limits.json') + '.lock'
    with quota._latch_lock():
        with open(lock, 'wb') as f:
            f.write(b'\x81\x8d')   # another writer left bytes that no text codec reads
    assert os.path.exists(lock)            # foreign lock is left alone, not a crash


def test_2346_f4_failed_lock_write_removes_the_created_lock(cfg, monkeypatch):
    from claude_sessions import quota
    monkeypatch.setattr(quota, 'latch_file', lambda: str(cfg / 'archeus-limits.json'))
    lock = str(cfg / 'archeus-limits.json') + '.lock'
    real_fdopen = os.fdopen

    class _Full:
        def __init__(self, f):
            self._f = f

        def __enter__(self):
            return self

        def __exit__(self, *a):
            self._f.close()

        def write(self, _s):
            raise OSError(28, 'disk full')

    monkeypatch.setattr(os, 'fdopen', lambda fd, mode='r', **kw: _Full(real_fdopen(fd, mode, **kw)))
    with quota._latch_lock():
        pass
    monkeypatch.setattr(os, 'fdopen', real_fdopen)
    assert not os.path.exists(lock)        # an empty lock would stall every later caller


def test_2352_f5_ledger_append_takes_the_cross_process_record_lock(cfg, monkeypatch):
    from archeus.node import isolation
    seen = []

    @contextmanager
    def spy(path):
        seen.append(path)
        yield

    monkeypatch.setattr(isolation, '_record_lock', spy)
    monkeypatch.setattr(isolation, 'quarantine_log', lambda: str(cfg / 'quarantine.jsonl'))
    monkeypatch.setattr(isolation, 'isolation_dir', lambda: str(cfg))
    isolation._append_ledger('{"op": "quarantine"}')
    assert seen == [str(cfg / 'quarantine.jsonl')]


def test_2363_f3_refused_connection_is_logged(monkeypatch):
    from claude_sessions import proxy_base
    warned = []

    class _Log:
        def warning(self, msg, *args):
            warned.append(msg % args)

    monkeypatch.setattr(proxy_base._c, 'log', _Log())
    srv = proxy_base.Server.__new__(proxy_base.Server)
    srv.label = 'proxy'
    srv._slots = threading.BoundedSemaphore(1)
    srv._slots.acquire()                  # every slot busy: the next connection is refused
    closed = []
    srv.shutdown_request = lambda req: closed.append(req)
    srv.process_request('sock', ('127.0.0.1', 1))
    assert closed == ['sock']
    assert warned and 'refused' in warned[0]
