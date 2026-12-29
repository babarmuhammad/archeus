"""fyq666 F3: loops.stop takes the verified kill for a row with a create time, red first."""

import time

import pytest

from claude_sessions import loops, proc


@pytest.mark.xfail(strict=True, reason=(
    'OWNER Q-10: stop(anyway=True) on an unknown pid takes the unverified tree kill even when the row '
    'has a create time. Pinned by test_fyq516_rows::test_stop_anyway_kills_an_unverifiable_pid_only_when_asked '
    '(the documented second action, loops.py:258-259). Recommendation: keep the pin; prefer the verified '
    'kill first only if the pin is rewritten.'))
def test_stop_with_an_unknown_probe_uses_the_verified_kill_first(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 111)
    row = loops.record(str(tmp_path), 'enc', str(tmp_path), '', 'x', 4242)
    calls = []
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: None)
    monkeypatch.setattr(proc, 'kill_pid_tree', lambda pid, ct: calls.append(('verified', pid, ct)) or True)
    monkeypatch.setattr(proc, 'kill_tree', lambda popen: calls.append(('unverified', popen.pid)))
    monkeypatch.setattr(time, 'sleep', lambda s: None)
    loops.stop(row['id'], str(tmp_path), anyway=True)
    # the row carries a create time, so the reused-pid-safe kill is the one to try
    assert calls == [('verified', 4242, 111)]
