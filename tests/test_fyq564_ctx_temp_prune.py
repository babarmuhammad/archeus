"""fyq564: an orphan write_atomic temp of an injected-context file is swept by the next injection."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import context_inject, proc


def test_orphan_temp_of_a_killed_injection_is_removed_and_a_live_one_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)   # the number may be in use here
    keep = tmp_path / 'injected-context-0a1b2c3d.md'
    keep.write_text('new', encoding='utf-8')
    orphan = tmp_path / 'injected-context-1f2e3d4c.md.4242.7.0a1b2c3d.tmp'
    fresh = tmp_path / 'injected-context-1f2e3d4c.md.4243.8.0a1b2c3e.tmp'
    for p in (orphan, fresh):
        p.write_text('partial transcript', encoding='utf-8')
    hour_ago = time.time() - 7200
    os.utime(orphan, (hour_ago, hour_ago))

    context_inject._prune(str(tmp_path), str(keep))

    assert not orphan.exists()
    assert fresh.exists()
    assert keep.exists()
