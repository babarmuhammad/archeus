"""Codex delta19 findings fixed on fyq382, one section per finding. Seams: the child
process, the group kill and the lock file are replaced or pointed at tmp_path.
"""

import os
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import proc, proxy_base, quota, repos, ui


# ── 1: cleanup of a child that already exited must still signal its group ──

class _Pipe:
    def __init__(self, gate=None):
        self._gate = gate

    def read(self, *_a):
        if self._gate is not None:
            self._gate.wait(10)
        return ''

    def write(self, *_a):
        pass

    def close(self):
        pass


class _ExitedLeader:
    """A direct child that exited while a grandchild still holds its stdout."""
    pid = 4242
    returncode = 0

    def __init__(self, gate):
        self.stdout = _Pipe(gate)
        self.stderr = _Pipe()
        self.stdin = _Pipe()

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


def _exited_rig(monkeypatch):
    gate = threading.Event()
    signalled = []

    def kill_group(p, sig=15, group=None):
        signalled.append((p.pid, sig, group))
        gate.set()
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: _ExitedLeader(gate))
    monkeypatch.setattr(proc, 'kill_group', kill_group)
    monkeypatch.setattr(quota, 'preflight', lambda args, env=None: (env, None))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'poll_event', lambda: None)
    monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
    monkeypatch.setattr(ui, '_note_failure', lambda *a, **k: None)
    return signalled


def test_fyq382_1_progress_cleanup_signals_the_group_of_an_exited_leader(monkeypatch):
    signalled = _exited_rig(monkeypatch)
    assert ui.run_with_progress(['x'], [], 'label', timeout=5) == (None, False)
    assert signalled and signalled[0][:2] == (4242, 15)


def test_fyq382_1_stdin_progress_cleanup_signals_the_group_of_an_exited_leader(monkeypatch):
    signalled = _exited_rig(monkeypatch)
    assert ui.run_with_progress_stdin(['x'], 'prompt', [], 'label', timeout=5) == (None, False)
    assert signalled and signalled[0][:2] == (4242, 15)


def test_fyq382_1_terminate_tree_uses_the_retained_group_after_the_leader_is_reaped(monkeypatch):
    killed = []

    def getpgid(pid):
        raise ProcessLookupError(pid)
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(os, 'getpgid', getpgid, raising=False)
    monkeypatch.setattr(os, 'killpg', lambda pgid, sig: killed.append((pgid, sig)), raising=False)
    proc.terminate_tree(_ExitedLeader(threading.Event()), 4242)
    assert killed[0] == (4242, 15)
    assert killed[-1] == (4242, 9)


# ── 2: an unreadable stale claim grants one spawn, not one per caller ──

def test_fyq382_2_two_callers_meeting_a_stale_corrupt_lock_get_one_claim(tmp_path, monkeypatch):
    from claude_sessions import config
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'settings.json'))
    daemon = proxy_base.Daemon('fyq382probe', '--serve')
    lock = tmp_path / 'fyq382probe.lock'
    lock.write_bytes(b'\xff\xfe not json')
    old = time.time() - 3 * proxy_base.READY_TIMEOUT
    os.utime(lock, (old, old))
    assert daemon.claim_spawn(40124) is True
    assert daemon.claim_spawn(40124) is False


# ── 3: a section header may carry a trailing comment, as git allows ──

@pytest.mark.parametrize('header', ['[core] # comment', '[core] ; comment', '[CORE]  # c'])
def test_fyq382_3_core_header_with_trailing_comment_links_the_tree(tmp_path, header):
    root = tmp_path / 'tree'
    (root / '.git').mkdir(parents=True)
    gd = tmp_path / 'store'
    gd.mkdir()
    (gd / 'config').write_text('%s\n\tworktree = %s\n' % (header, str(root).replace('\\', '/')),
                               encoding='utf-8')
    assert repos._linked_back(str(root), str(gd)) is True


def test_fyq382_3_alias_header_with_trailing_comment_is_not_a_link(tmp_path):
    root = tmp_path / 'tree'
    (root / '.git').mkdir(parents=True)
    gd = tmp_path / 'store'
    gd.mkdir()
    (gd / 'config').write_text('[alias] # c\n\tworktree = %s\n' % str(root).replace('\\', '/'),
                               encoding='utf-8')
    assert repos._linked_back(str(root), str(gd)) is False
