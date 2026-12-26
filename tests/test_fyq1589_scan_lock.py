"""fyq1589 (owner Q282): an unreadable scan lock is kept busy while young and removed only
once it is past SCAN_LOCK_STALE_SEC."""
import os
import time

from claude_sessions import memory


def _proj(tmp_path, name='proj'):
    p = tmp_path / name
    p.mkdir()
    return str(p)


def _write_bad_lock(proj, age_sec):
    p = memory._scan_lock_path(proj)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('not json {')
    t = time.time() - age_sec
    os.utime(p, (t, t))
    return p


def test_young_unreadable_lock_is_kept_and_blocks_the_scan(tmp_path):
    proj = _proj(tmp_path)
    p = _write_bad_lock(proj, age_sec=60)
    assert memory._read_scan_lock(proj) is not None
    assert os.path.exists(p)
    assert memory.acquire_scan_lock(proj) is False
    assert os.path.exists(p)


def test_old_unreadable_lock_is_removed(tmp_path):
    proj = _proj(tmp_path)
    p = _write_bad_lock(proj, age_sec=memory.SCAN_LOCK_STALE_SEC + 60)
    assert memory._read_scan_lock(proj) is None
    assert not os.path.exists(p)
