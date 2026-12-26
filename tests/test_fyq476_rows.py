"""fyq476 rows (triage r59, G60 / H29): each test fails on the defect its row names."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import proc  # noqa: E402
from claude_sessions import proxy_base  # noqa: E402


# ── H29: a stop that issued a kill but left the daemon alive must keep the lock ──

def test_stop_keeps_the_lock_while_the_daemon_is_still_alive(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    d = proxy_base.Daemon('probe', '--probe')
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        f.write('{"pid": 4242, "port": 20137, "started": 1.0, "ctime": 1.0}')
    monkeypatch.setattr(proxy_base, 'pid_alive', lambda pid: True)
    monkeypatch.setattr(proxy_base, '_pid_reused', lambda data: False)
    monkeypatch.setattr(proc, 'kill_pid_tree', lambda pid, ctime: True)
    ok, msg = d.stop()
    assert ok is False, msg
    assert os.path.exists(d.lock_path())


def test_stop_clears_the_lock_once_the_killed_daemon_is_gone(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    d = proxy_base.Daemon('probe', '--probe')
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        f.write('{"pid": 4242, "port": 20137, "started": 1.0, "ctime": 1.0}')
    alive = iter([True, False])
    monkeypatch.setattr(proxy_base, 'pid_alive', lambda pid: next(alive))
    monkeypatch.setattr(proxy_base, '_pid_reused', lambda data: False)
    monkeypatch.setattr(proc, 'kill_pid_tree', lambda pid, ctime: True)
    ok, _msg = d.stop()
    assert ok is True
    assert not os.path.exists(d.lock_path())
