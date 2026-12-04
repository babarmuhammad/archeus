import os

from claude_sessions import memory


def test_scan_guard_clears_the_lock_it_took_after_the_working_directory_changes(tmp_path, monkeypatch):
    first, second = tmp_path / 'first', tmp_path / 'second'
    (first / 'proj').mkdir(parents=True)
    second.mkdir()
    monkeypatch.chdir(first)
    with memory.scan_guard('proj'):
        monkeypatch.chdir(second)
    lock = os.path.join(str(first / 'proj'), memory.MEM_SUBDIR, memory.SCAN_LOCK)
    assert not os.path.exists(lock)
