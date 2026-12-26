import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_fyq544_latch_lock_closes_its_fd_when_the_write_fails(tmp_path, monkeypatch):
    # a failed write must close the lock fd and remove the lock: on Windows an open fd
    # blocks the remove, and an empty lock makes every later caller wait for it to go stale
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    opened = []
    real_open = os.open

    def spy_open(p, flags, *a, **k):
        fd = real_open(p, flags, *a, **k)
        opened.append(fd)
        return fd

    def no_write(*a, **k):
        raise OSError('disk full')

    monkeypatch.setattr(quota.os, 'open', spy_open)
    monkeypatch.setattr(quota.os, 'write', no_write)
    monkeypatch.setattr(quota.os, 'fdopen', no_write)
    with quota._latch_lock():
        pass

    assert opened
    try:
        os.fstat(opened[0])
        still_open = True
    except OSError:
        still_open = False
    assert not still_open
    assert not os.path.exists(lock)
