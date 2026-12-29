"""fyq751: claude_sessions/loops.py stop() on POSIX for a legacy session row (no
create_time). The kill goes through proc.kill_tree -> kill_group, which for a child
that is not a process-group leader calls proc.kill(); the shim _P.kill is `pass`, so
nothing is signalled. The fix makes the shim send SIGTERM to the recorded pid.

POSIX-only: the process-group arm does not exist on Windows (taskkill is used there),
so the module is skipped on Windows.
"""
import os
import time

import pytest

pytestmark = pytest.mark.skipif(
    os.name == 'nt',
    reason='POSIX process-group arm of loops.stop (killpg/getpgid); Windows uses taskkill')

from claude_sessions import loops, proc  # noqa: E402


@pytest.fixture
def session(tmp_path, monkeypatch):
    state = {'killed': [], 'killpg': [], 'kill': []}
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(time, 'sleep', lambda s: None)
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: not state['killed'])
    cfg = str(tmp_path)
    loops.record(cfg, 'enc', cfg, '', 'x', 4242)
    rows = loops._load(cfg)
    rows[0].pop('create_time', None)
    loops._save(rows, cfg)
    state['cfg'] = cfg
    state['id'] = rows[0]['id']
    return state


def _pgid(answer):
    return lambda pid: answer(pid)


def test_a_non_leader_session_is_sent_sigterm_and_stopped(session, monkeypatch):
    """loops.py _P.kill is `pass`: kill_tree reaches proc.kill() and sends nothing."""
    monkeypatch.setattr(os, 'getpgid', _pgid(lambda pid: pid + 1), raising=False)
    monkeypatch.setattr(os, 'killpg', lambda pid, sig: session['killpg'].append((pid, sig)),
                        raising=False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: session['killed'].append((pid, sig)),
                        raising=False)
    ok, msg = loops.stop(session['id'], session['cfg'])
    assert session['killed'] == [(4242, 15)]
    assert session['killpg'] == []
    assert (ok, msg) == (True, 'Session ended')
    assert loops.listing(session['cfg'], with_activity=False)[0]['running'] is False


def test_a_group_leader_session_is_killed_by_its_group(session, monkeypatch):
    monkeypatch.setattr(os, 'getpgid', _pgid(lambda pid: pid), raising=False)

    def killpg(pid, sig):
        session['killpg'].append((pid, sig))
        session['killed'].append((pid, sig))

    monkeypatch.setattr(os, 'killpg', killpg, raising=False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: session['kill'].append((pid, sig)),
                        raising=False)
    assert loops.stop(session['id'], session['cfg']) == (True, 'Session ended')
    assert session['killpg'] == [(4242, 15)]
    assert session['kill'] == []


def test_an_already_ended_session_is_not_signalled(session, monkeypatch):
    session['killed'].append('gone')
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: session['kill'].append((pid, sig)),
                        raising=False)
    monkeypatch.setattr(os, 'killpg', lambda pid, sig: session['killpg'].append((pid, sig)),
                        raising=False)
    assert loops.stop(session['id'], session['cfg']) == (True, 'That session had already ended')
    assert session['kill'] == [] and session['killpg'] == []


def test_a_row_without_a_handle_is_refused_and_not_signalled(session, monkeypatch):
    rows = loops._load(session['cfg'])
    rows[0]['pid'] = 0
    loops._save(rows, session['cfg'])
    monkeypatch.setattr(os, 'kill', lambda pid, sig: session['kill'].append((pid, sig)),
                        raising=False)
    monkeypatch.setattr(os, 'killpg', lambda pid, sig: session['killpg'].append((pid, sig)),
                        raising=False)
    ok, msg = loops.stop(session['id'], session['cfg'])
    assert ok is False and 'handle' in msg
    assert session['kill'] == [] and session['killpg'] == []


def test_a_pid_that_dies_before_the_signal_still_counts_as_stopped(session, monkeypatch):
    monkeypatch.setattr(os, 'getpgid', _pgid(lambda pid: pid + 1), raising=False)

    def gone(pid, sig):
        session['killed'].append((pid, sig))
        raise ProcessLookupError(pid)

    monkeypatch.setattr(os, 'kill', gone, raising=False)
    assert loops.stop(session['id'], session['cfg']) == (True, 'Session ended')
    assert loops.listing(session['cfg'], with_activity=False)[0]['running'] is False
