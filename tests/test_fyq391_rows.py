import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_a_stale_latch_lock_restore_never_overwrites_a_lock_taken_meanwhile(tmp_path, monkeypatch):
    from claude_sessions import quota
    latch = str(tmp_path / 'archeus-limits.json')
    lock = latch + '.lock'
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    monkeypatch.setattr(quota, '_LATCH_LOCK_WAIT', 0.2)
    with open(lock, 'w') as f:
        f.write('stale holder')
    os.utime(lock, (0, 0))

    real_replace, real_link = os.replace, os.link

    def c_takes_lock_during_restore(src, dst):
        if str(src).startswith(lock + '.') and os.path.abspath(dst) == os.path.abspath(lock):
            with open(lock, 'w') as f:
                f.write('C holder')

    def replace(src, dst, *a, **kw):
        if os.path.abspath(src) == os.path.abspath(lock):
            # B re-takes the lock after our stale check, so the move catches a fresh file
            with open(lock, 'w') as f:
                f.write('B holder')
        c_takes_lock_during_restore(src, dst)
        return real_replace(src, dst, *a, **kw)

    def link(src, dst, *a, **kw):
        c_takes_lock_during_restore(src, dst)
        return real_link(src, dst, *a, **kw)

    monkeypatch.setattr(os, 'replace', replace)
    monkeypatch.setattr(os, 'link', link)
    with quota._latch_lock():
        pass
    with open(lock) as f:
        assert f.read() == 'C holder'
    assert [p for p in os.listdir(tmp_path) if p.startswith(os.path.basename(lock) + '.')] == []
