"""fyq1668: infra rows of the Qwen triage group 4 (db writer and read pool, backup
orphans, artifact store, discovery secret). Each test fails on the base commit."""

import hashlib
import os
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timezone

from archeus.infra import discovery, paths
from archeus.infra.artifacts import store
from archeus.infra.db import backup, connection, migrate
from archeus.infra.db import Database
from archeus.infra.db.writer import Writer


def _writer(path, **kw):
    def open_conn():
        c = connection.connect(path)
        migrate.migrate(c)
        return c
    return Writer(open_conn, **kw)


# T-9651 #1 / T-9851 F1: close() put the stop marker with the timeout, then joined with the
# full timeout again, so one close could take twice its budget.
def test_close_joins_with_what_is_left_of_the_budget(tmp_path, monkeypatch):
    w = _writer(str(tmp_path / 'w.db'), max_pending=1)
    gate, started = threading.Event(), threading.Event()
    running = w.submit(lambda tx: (started.set(), gate.wait(30)))
    assert started.wait(5)
    queued = w.submit(lambda tx: None)
    joins = []
    real_join = w._thread.join
    monkeypatch.setattr(w._thread, 'join', lambda timeout=None: joins.append(timeout))
    try:
        w.close(timeout=0.3)
        assert joins and joins[-1] is not None and joins[-1] < 0.1
    finally:
        gate.set()
        running.result(5)
        queued.result(5)
        real_join(5)


# T-9851 F4: every read connection returned to the pool stayed there for good.
def test_the_idle_read_pool_has_a_cap(tmp_path):
    db = Database.open(str(tmp_path / 'archeus.db'))
    try:
        cms = [db.read() for _ in range(12)]
        for cm in cms:
            cm.__enter__()
        for cm in reversed(cms):
            cm.__exit__(None, None, None)
        assert 0 < db._idle.maxsize < 12
        assert db._idle.qsize() <= db._idle.maxsize
    finally:
        db.close()


# T-9731 F4 / T-9851 F6: an orphan temp left by a day other than today stayed forever.
def test_daily_sweeps_an_old_orphan_temp_of_another_day(tmp_path):
    folder = tmp_path / 'backups'
    folder.mkdir()
    orphan = folder / 'archeus-20200101.db.123.0123456789abcdef.tmp'
    orphan.write_bytes(b'torn')
    old = time.time() - 7200
    os.utime(orphan, (old, old))
    src = sqlite3.connect(str(tmp_path / 'src.db'))
    try:
        src.execute('CREATE TABLE t (x)')
        backup.daily(src, str(folder), today=datetime(2026, 12, 21, tzinfo=timezone.utc))
    finally:
        src.close()
    assert not orphan.exists()


# T-9691 2: os.remove(tmp) in the rename-lost handler raised out of put() although the same
# bytes were already published.
def test_a_put_whose_rename_lost_to_an_identical_copy_still_returns(tmp_path, monkeypatch):
    data = b'an artifact body'
    sha = hashlib.sha256(data).hexdigest()
    real_remove = os.remove

    def replace(src, dst):
        shutil.copyfile(src, dst)
        raise PermissionError('held open by a reader')

    def remove(path, *a, **k):
        if str(path).endswith('.tmp'):
            raise PermissionError('locked')
        return real_remove(path, *a, **k)

    monkeypatch.setattr(store.os, 'replace', replace)
    monkeypatch.setattr(store.os, 'remove', remove)
    assert store.put(data, home=str(tmp_path)) == sha
    assert store.get(sha, home=str(tmp_path)) == data


# T-9851 F7: the blob temp was created with the default mode, so the umask decided who could
# read it. It is created 0600 first, as the backup snapshot already is.
def test_a_blob_temp_is_created_private(tmp_path, monkeypatch):
    modes = []
    real_open = os.open

    def record(path, flags, mode=0o777, *a, **k):
        if str(path).endswith('.tmp'):
            modes.append(mode)
        return real_open(path, flags, mode, *a, **k)

    monkeypatch.setattr(store.os, 'open', record)
    store.put(b'x' * 10, home=str(tmp_path))
    assert modes == [0o600]


# T-9691 6: a single os.read may return fewer bytes than the secret; the file is not short.
def test_the_public_secret_is_read_whole_even_when_reads_are_short(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    secret = b'k' * 32
    path = os.path.join(paths.run_dir(), 'public-account-secret')
    os.makedirs(paths.run_dir(), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(secret)
    real_read = os.read
    monkeypatch.setattr(discovery.os, 'read',
                        lambda fd, n: real_read(fd, min(n, 1)))
    assert discovery.public_account_secret() == secret


# T-9731 F3: os.write may write fewer bytes than asked; the return value was ignored, so the
# secret handed out was not the secret on disk.
def test_the_public_secret_written_is_the_one_returned_when_writes_are_short(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    real_write = os.write
    monkeypatch.setattr(discovery.os, 'write',
                        lambda fd, data: real_write(fd, bytes(data)[:1]))
    got = discovery.public_account_secret()
    path = os.path.join(paths.run_dir(), 'public-account-secret')
    with open(path, 'rb') as f:
        assert f.read() == got
