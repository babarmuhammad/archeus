"""T-1798 · probes for claude_sessions/proc.py branches no other test pins.

Source lines are at the pv20-fxp7 worktree tip:
 1. 150-151  remote_url_ok: 2048-character limit, whitespace trimmed, None refused.
 2. 164-165  pid_alive: zero, negative and non-numeric pids refused before any os.kill.
 3. 170-181  pid_alive (Windows): active process is True; exited process still holding
             a handle is False, and the handle is closed.
 4. 182-183  pid_alive (Windows): a ctypes failure answers None, so age decides.
 5. 255-259  process_started_at (Windows): 100 ns ticks since 1601 become epoch seconds.
 6. 336-352  kill_pid_tree: no create time or a different one kills nothing; a match on
             POSIX signals only the pid when it does not lead its own group.
 7. 674-685  _spawn_windows: a .cmd shim whose own path carries a cmd metacharacter is
             refused; a plain exe with % in its path starts directly.
 8. 626-640  which: a prefix-sharing sibling of an avoided directory is still searched.
 9. 618-619, 634  which: a name with a directory part, and a relative PATH entry, are
             never searched.
10. 380-386  spawn_detached: a bare log file name keeps the output. Strict xfail: the
             makedirs('') failure is swallowed and the log goes to DEVNULL.

Seams: subprocess.Popen, os.kill, os.getpgid, os.killpg, ctypes.windll and ctypes.byref
are replaced; proc.WINDOWS, proc.process_create_time and the working directory are set
per test. No process is spawned or killed, and nothing reads the real home.
"""

import ctypes
import os
import subprocess
from types import SimpleNamespace

import pytest

from claude_sessions import proc


def _exe(name):
    return name + '.exe' if os.name == 'nt' else name


def _windows(monkeypatch, kernel32):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(kernel32=kernel32), raising=False)
    monkeypatch.setattr(ctypes, 'byref', lambda obj: obj)


class _Kernel32:
    def __init__(self, exit_codes):
        self.exit_codes = list(exit_codes)
        self.closed = []

    def OpenProcess(self, access, inherit, pid):
        return 1234

    def GetExitCodeProcess(self, handle, ref):
        ref.value = self.exit_codes.pop(0)
        return 1

    def WaitForSingleObject(self, handle, ms):
        return 0x102                       # WAIT_TIMEOUT: the process still runs

    def CloseHandle(self, handle):
        self.closed.append(handle)
        return 1


@pytest.mark.parametrize('url', [
    'http://h/r', 'http://x.example/r.git', 'git://h/r', 'git://h/r.git',
])
def test_cleartext_and_unauthenticated_remotes_are_refused(url):
    """T-9019.F10 / T-9021.F8: marketplace and skill installs take https and
    ssh only; http:// and git:// are refused before any clone."""
    assert not proc.remote_url_ok(url)


def test_remote_url_limit_is_2048_characters_and_whitespace_is_trimmed():
    prefix = 'https://h/'
    assert proc.remote_url_ok(prefix + 'a' * (2047 - len(prefix)))
    assert not proc.remote_url_ok(prefix + 'a' * (2048 - len(prefix)))
    assert proc.remote_url_ok('  https://h/r  ')
    assert not proc.remote_url_ok(None)
    assert not proc.remote_url_ok('   ')


@pytest.mark.parametrize('pid', [0, -7, '-3'])
def test_pid_alive_refuses_non_positive_pids_before_any_signal(monkeypatch, pid):
    def no_signal(*args):
        raise AssertionError('os.kill reached for pid %r' % (pid,))
    monkeypatch.setattr(os, 'kill', no_signal)
    assert proc.pid_alive(pid) is False


def test_pid_alive_on_windows_reads_the_exit_code_and_closes_the_handle(monkeypatch):
    k32 = _Kernel32([259, 0])
    _windows(monkeypatch, k32)
    assert proc.pid_alive(1234) is True
    assert proc.pid_alive(1234) is False
    assert k32.closed == [1234, 1234]


def test_pid_alive_on_windows_answers_none_when_the_api_call_fails(monkeypatch):
    class Broken:
        def OpenProcess(self, access, inherit, pid):
            raise OSError('kernel32 unavailable')
    _windows(monkeypatch, Broken())
    assert proc.pid_alive(1234) is None


def test_process_started_at_converts_windows_ticks_to_epoch_seconds(monkeypatch):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    epoch_1601 = 116444736000000000
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: epoch_1601 + 15_000_000)
    assert proc.process_started_at(5) == pytest.approx(1.5)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: None)
    assert proc.process_started_at(5) is None


def test_kill_pid_tree_signals_only_a_matching_non_leader_on_posix(monkeypatch):
    sent = []
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 77)
    monkeypatch.setattr(os, 'getpgid', lambda pid: 99, raising=False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: sent.append((pid, sig)))
    monkeypatch.setattr(os, 'killpg', lambda pgid, sig: sent.append(('pgid', pgid, sig)),
                        raising=False)
    assert proc.kill_pid_tree(4242, None) is False
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 78)
    assert proc.kill_pid_tree(4242, 77) is False
    assert sent == []
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 77)
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)     # TERM took effect
    assert proc.kill_pid_tree(4242, 77) is True
    assert sent == [(4242, 15)]


def test_windows_spawn_refuses_a_shim_whose_own_path_has_a_metacharacter(monkeypatch):
    seen = []

    class FakePopen:
        def __init__(self, cmd, **kw):
            seen.append(cmd)

    monkeypatch.setattr(proc.subprocess, 'Popen', FakePopen)
    p, err = proc._spawn_windows([r'C:\tools\a^b\pi.cmd', 'ok'], None, None, '', False)
    assert p is None and 'metacharacter' in err and seen == []
    p, err = proc._spawn_windows([r'C:\50%\claude.exe', 'update'], None, None, '', False)
    assert err == '' and seen == [[r'C:\50%\claude.exe', 'update']]


def test_which_skips_an_avoided_directory_but_not_a_sibling_sharing_its_prefix(tmp_path):
    ws, sibling = tmp_path / 'ws', tmp_path / 'ws2'
    for d in (ws, sibling):
        d.mkdir()
        (d / _exe('claude')).write_text('')
        (d / _exe('claude')).chmod(0o755)
    path = os.pathsep.join([str(ws), str(sibling)])
    hit = proc.which('claude', path=path, avoid=[str(ws)])
    assert hit and os.path.dirname(hit) == str(sibling)


def test_which_never_searches_a_relative_path_entry_or_a_name_with_a_directory(monkeypatch, tmp_path):
    (tmp_path / 'relbin').mkdir()
    (tmp_path / 'relbin' / _exe('claude')).write_text('')
    (tmp_path / 'relbin' / _exe('claude')).chmod(0o755)
    monkeypatch.chdir(tmp_path)
    assert proc.which('claude', path='relbin') is None
    assert proc.which(os.path.join('relbin', 'claude'), path=str(tmp_path / 'relbin')) is None


def test_spawn_detached_keeps_the_log_when_it_is_a_bare_file_name(monkeypatch, tmp_path):
    seen = {}

    class FakePopen:
        def __init__(self, argv, **kw):
            seen.update(kw)

    monkeypatch.setattr(proc.subprocess, 'Popen', FakePopen)
    monkeypatch.chdir(tmp_path)
    p, err = proc.spawn_detached(['tool'], log='upgrade.log')
    assert err == '' and seen['stdout'] is not subprocess.DEVNULL
