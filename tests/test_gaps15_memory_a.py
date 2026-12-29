"""T-1493 · Close the test gaps in claude_sessions/memory.py scan lock read,
stale reclaim, acquire and clear (167-256: _scan_lock_path, _pid_alive,
_read_scan_lock, scan_lock_status, acquire_scan_lock, clear_scan_lock).

Source range: ``claude_sessions/memory.py`` lines 167-256 inclusive at tip
d90db18a. Highest-risk uncovered branches, acquire path first, then stale
reclaim, then clear:

 1. memory.py:209-241  fresh acquire writes pid, progress '' and registers the root
                       -> test_acquire_fresh_writes_lock
 2. memory.py:221-225  a live fresh holder refuses a second acquire, file untouched
                       -> test_acquire_refused_while_live_holder
 3. memory.py:194-198  a dead holder is reclaimed and acquire then succeeds
                       -> test_dead_holder_reclaimed
 4. memory.py:192-193  an alive holder past SCAN_LOCK_STALE_SEC is reclaimed
                       -> test_aged_holder_reclaimed
 5. memory.py:187-199  garbage JSON is stale: removed, read returns None
                       -> test_garbage_lock_removed
 6. memory.py:190-193  missing pid and updated: _pid_alive(None), lock is stale
                       -> test_lock_missing_fields_is_stale
 7. memory.py:203-206  scan_lock_status: None, progress, '' and str() of non-str
                       -> test_scan_lock_status_values
 8. memory.py:217-222  no project path returns False; missing .archeus dir is created
                       -> test_acquire_no_path_and_creates_dir
 9. memory.py:244-255  clear removes the file and re-points the root alias
                       -> test_clear_resets_root_alias
10. memory.py:226-237  json.dump failing after O_EXCL removes the lock, returns False
                       -> test_acquire_write_failure_removes_lock

Single-process contract only; the cross-process race is out of scope. Every
lock lives under tmp_path. _pid_alive is faked, and the module globals touched
here are restored by monkeypatch.
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest                                      # noqa: E402

from claude_sessions import memory                 # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_lock_state(monkeypatch):
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_root', None)
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)


def _proj(tmp_path, name='proj'):
    p = tmp_path / name
    p.mkdir()
    return str(p)


def _write_lock(proj, obj):
    p = memory._scan_lock_path(proj)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj))
    return p


def _fresh(**extra):
    d = {'pid': 1, 'updated': time.time(), 'progress': ''}
    d.update(extra)
    return d


def test_acquire_fresh_writes_lock(tmp_path):
    proj = _proj(tmp_path)
    assert memory.acquire_scan_lock(proj) is True
    with open(memory._scan_lock_path(proj), encoding='utf-8') as f:
        data = json.load(f)
    assert data['pid'] == os.getpid()
    assert data['progress'] == ''
    assert isinstance(data['started'], str) and data['started']
    assert abs(data['updated'] - time.time()) < 60
    root = memory._lock_root(proj)
    assert memory._scan_lock_roots == {root}
    assert memory._scan_lock_root == root


def test_acquire_refused_while_live_holder(tmp_path):
    proj = _proj(tmp_path)
    assert memory.acquire_scan_lock(proj) is True
    p = memory._scan_lock_path(proj)
    with open(p, 'rb') as f:
        before = f.read()
    assert memory.acquire_scan_lock(proj) is False
    with open(p, 'rb') as f:
        assert f.read() == before
    assert memory.scan_lock_status(proj) == ''


def test_dead_holder_reclaimed(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    _write_lock(proj, _fresh(pid=4242, progress='old run'))
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: pid != 4242)
    assert memory.acquire_scan_lock(proj) is True
    with open(memory._scan_lock_path(proj), encoding='utf-8') as f:
        data = json.load(f)
    assert data['pid'] == os.getpid()
    assert data['progress'] == ''


def test_aged_holder_reclaimed(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    monkeypatch.setattr(memory, 'SCAN_LOCK_STALE_SEC', 60)
    # a dead holder is reclaimed once its lock is older than the stale window;
    # a LIVE holder is kept until the much longer hung bound (fyq473 / H28)
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: False)
    p = _write_lock(proj, _fresh(pid=999999, updated=time.time() - 61))
    assert memory.scan_lock_status(proj) is None
    assert not os.path.exists(p)

    _write_lock(proj, _fresh(updated=time.time() - 61, progress='still going'))
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)
    assert memory.scan_lock_status(proj) == 'still going'

    _write_lock(proj, _fresh(updated=time.time() - 10, progress='still going'))
    assert memory.scan_lock_status(proj) == 'still going'


def test_garbage_lock_removed(tmp_path):
    # owner Q282 (fyq1589): only an unreadable lock past SCAN_LOCK_STALE_SEC is removed
    proj = _proj(tmp_path)
    p = _write_lock(proj, 'not json {')
    old = time.time() - memory.SCAN_LOCK_STALE_SEC - 60
    os.utime(p, (old, old))
    assert memory._read_scan_lock(proj) is None
    assert not os.path.exists(p)


def test_lock_missing_fields_is_stale(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    calls = []
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: calls.append(pid) or True)
    p = _write_lock(proj, {})
    assert memory._read_scan_lock(proj) is None
    assert calls == [None]
    assert not os.path.exists(p)


def test_scan_lock_status_values(tmp_path):
    proj = _proj(tmp_path)
    assert memory.scan_lock_status(proj) is None

    _write_lock(proj, _fresh(progress='lessons 2/5'))
    assert memory.scan_lock_status(proj) == 'lessons 2/5'

    _write_lock(proj, _fresh(progress=''))
    assert memory.scan_lock_status(proj) == ''

    _write_lock(proj, {'pid': 1, 'updated': time.time()})
    assert memory.scan_lock_status(proj) == ''

    _write_lock(proj, _fresh(progress=5))
    assert memory.scan_lock_status(proj) == '5'


def test_acquire_no_path_and_creates_dir(tmp_path):
    assert memory.acquire_scan_lock(None) is False
    assert memory.acquire_scan_lock('') is False

    proj = str(tmp_path / 'missing' / 'proj')
    assert not os.path.exists(proj)
    assert memory.acquire_scan_lock(proj) is True
    assert os.path.isfile(memory._scan_lock_path(proj))


def test_clear_resets_root_alias(tmp_path):
    a = _proj(tmp_path, 'a')
    b = _proj(tmp_path, 'b')
    assert memory.acquire_scan_lock(a) is True
    assert memory.acquire_scan_lock(b) is True
    assert memory._scan_lock_root == memory._lock_root(b)

    memory.clear_scan_lock(b)
    assert memory.scan_lock_status(b) is None
    assert memory._scan_lock_roots == {memory._lock_root(a)}
    assert memory._scan_lock_root == memory._lock_root(a)

    memory.clear_scan_lock(a)
    assert memory._scan_lock_roots == set()
    assert memory._scan_lock_root is None


def test_acquire_write_failure_removes_lock(tmp_path, monkeypatch):
    proj = _proj(tmp_path)

    def boom(*a, **kw):
        raise OSError('disk full')

    monkeypatch.setattr(memory.json, 'dump', boom)
    assert memory.acquire_scan_lock(proj) is False
    assert not os.path.exists(memory._scan_lock_path(proj))
    assert memory._scan_lock_roots == set()
