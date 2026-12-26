"""fyq1541: memory scan-lock ownership in clear_scan_lock (Qwen review T-2748, rows 4 and 6).

Row 4: a lock file that exists but holds partial JSON (no readable pid) was removable by
any thread, so a second thread deleted a lock another thread was still writing.
Row 6: a clear after the lock file vanished was allowed to drop the owner's in-memory record.
"""
import json
import os
import threading
import time

import pytest

from claude_sessions import memory


@pytest.fixture
def lock_state():
    roots, owner = set(memory._scan_lock_roots), dict(memory._scan_lock_owner)
    yield
    memory._scan_lock_roots.clear()
    memory._scan_lock_roots.update(roots)
    memory._scan_lock_owner.clear()
    memory._scan_lock_owner.update(owner)


def _partial_lock(proj, age=0.0):
    p = memory._scan_lock_path(proj)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('{"pid": 12')                        # a torn write: no readable pid
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def test_partial_json_lock_kept_by_a_non_owner(tmp_path, lock_state):
    # row 4: no thread of this process holds the lock; the torn file is someone else's write in progress
    proj = str(tmp_path)
    p = _partial_lock(proj)
    memory.clear_scan_lock(proj)
    assert os.path.exists(p)


def test_partial_json_lock_kept_by_a_second_thread(tmp_path, lock_state):
    # row 4 as the review states it: thread B clears while thread A owns the lock
    proj = str(tmp_path)
    assert memory.acquire_scan_lock(proj) is True
    p = memory._scan_lock_path(proj)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('{"pid": 12')
    t = threading.Thread(target=memory.clear_scan_lock, args=(proj,))
    t.start()
    t.join()
    assert os.path.exists(p)
    memory.clear_scan_lock(proj)


def test_old_partial_json_lock_is_stale_and_removed(tmp_path, lock_state):
    # the existing stale age decides when an unreadable lock nobody owns is dead
    proj = str(tmp_path)
    p = _partial_lock(proj, age=memory.SCAN_LOCK_STALE_SEC + 60)
    memory.clear_scan_lock(proj)
    assert not os.path.exists(p)


def test_owner_thread_clears_its_own_partial_lock(tmp_path, lock_state):
    # the owner keeps the right to clear its own lock even when the JSON is unreadable
    proj = str(tmp_path)
    assert memory.acquire_scan_lock(proj) is True
    p = memory._scan_lock_path(proj)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('{"pid": 12')
    memory.clear_scan_lock(proj)
    assert not os.path.exists(p)
    assert memory._lock_root(proj) not in memory._scan_lock_roots


def test_owner_record_survives_clear_after_file_vanished(tmp_path, lock_state):
    # row 6: thread A owns the claim; the file disappears; thread B's clear must not drop A's record
    proj = str(tmp_path)
    box = {}

    def owner():
        box['ok'] = memory.acquire_scan_lock(proj)
        box['ident'] = threading.get_ident()
        ev_go.wait(5)

    ev_go = threading.Event()
    t = threading.Thread(target=owner)
    t.start()
    while 'ident' not in box:
        time.sleep(0.01)
    os.remove(memory._scan_lock_path(proj))
    memory.clear_scan_lock(proj)                     # a non-owner, file absent
    root = memory._lock_root(proj)
    assert memory._scan_lock_owner.get(root) == box['ident']
    assert root in memory._scan_lock_roots
    ev_go.set()
    t.join()
    memory._scan_lock_owner.pop(root, None)
    memory._scan_lock_roots.discard(root)
