import os
import time

from claude_sessions import config, proc


def test_write_atomic_removes_stale_temp_siblings_of_a_killed_writer(tmp_path, monkeypatch):
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)   # the number may be in use here
    target = tmp_path / 'worklog.json'
    stale = tmp_path / 'worklog.json.4242.7.0a1b2c3d.tmp'
    fresh = tmp_path / 'worklog.json.4243.8.0a1b2c3e.tmp'
    unrelated = tmp_path / 'other.json.4242.7.0a1b2c3d.tmp'
    for p in (stale, fresh, unrelated):
        p.write_text('partial', encoding='utf-8')
    hour_ago = time.time() - 7200
    os.utime(stale, (hour_ago, hour_ago))
    os.utime(unrelated, (hour_ago, hour_ago))

    assert config.write_atomic(str(target), '[]') is True

    assert target.read_text(encoding='utf-8') == '[]'
    assert not stale.exists()
    assert fresh.exists()
    assert unrelated.exists()
