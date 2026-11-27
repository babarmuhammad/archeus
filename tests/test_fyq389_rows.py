"""Codex delta21 finding, fixed on fyq389: a group whose leader exited is escalated to
SIGKILL after the TERM grace. The POSIX group calls and the clock are faked, so this
runs on Windows too.
"""

import os
import subprocess
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import proc


class _Leader:
    """A direct child that already exited (wait returns at once)."""
    pid = 4242

    def wait(self, timeout=None):
        return 0


class _Clock:
    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now

    def sleep(self, s):
        self.now += s


def _rig(monkeypatch, dies_on_term):
    """A group whose members either die on TERM or ignore it until KILL."""
    state = {'alive': True, 'sent': []}

    def killpg(pgid, sig):
        state['sent'].append((pgid, sig))
        if sig == 9 or (sig == 15 and dies_on_term):
            state['alive'] = False
        elif sig == 0 and not state['alive']:
            raise ProcessLookupError(pgid)
    clock = _Clock()
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(os, 'killpg', killpg, raising=False)
    monkeypatch.setattr(os, 'getpgid', lambda pid: pid, raising=False)
    monkeypatch.setattr(proc, 'time', types.SimpleNamespace(
        monotonic=clock.monotonic, sleep=clock.sleep))
    return state, clock


def test_fyq389_1_group_ignoring_term_after_exited_leader_gets_sigkill(monkeypatch):
    state, clock = _rig(monkeypatch, dies_on_term=False)
    proc.terminate_tree(_Leader(), 4242)
    assert state['sent'][0] == (4242, 15)
    assert (4242, 9) in state['sent']
    assert clock.now - 100.0 <= 3


def test_fyq389_1_group_that_exits_on_term_gets_no_sigkill(monkeypatch):
    state, _ = _rig(monkeypatch, dies_on_term=True)
    proc.terminate_tree(_Leader(), 4242)
    assert state['sent'][0] == (4242, 15)
    assert (4242, 9) not in state['sent']
