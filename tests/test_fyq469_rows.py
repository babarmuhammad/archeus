"""fyq469 rows: each test fails on the defect its row names.

Nothing here opens the real Archeus home or a real Claude config dir: state lives
under tmp_path, and the Windows / POSIX process calls are replaced by fakes."""

import ctypes
import io
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from claude_sessions import jsonstore, proc  # noqa: E402


@pytest.fixture(autouse=True)
def _isolate(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})


# ── G59 jsonstore: save must not overwrite a file it could not read or move ──

def test_save_refuses_a_file_whose_quarantine_failed(monkeypatch, tmp_path):
    path = tmp_path / 'state.json'
    path.write_text('{truncated', encoding='utf-8')

    real_replace = os.replace

    def locked(src, dst):
        if '.corrupt' in dst:
            raise PermissionError('locked')
        return real_replace(src, dst)

    monkeypatch.setattr(jsonstore.os, 'replace', locked)
    assert jsonstore.load(str(path)) == {}
    assert jsonstore.save(str(path), {'a': 1}) is False
    assert path.read_text(encoding='utf-8') == '{truncated'


def test_a_quarantine_that_finds_the_file_gone_does_not_block_later_saves(monkeypatch, tmp_path):
    path = tmp_path / 'state.json'
    path.write_text('{truncated', encoding='utf-8')
    real_replace = os.replace

    def gone(src, dst):
        if '.corrupt' in dst:
            raise FileNotFoundError(src)
        return real_replace(src, dst)

    monkeypatch.setattr(jsonstore.os, 'replace', gone)
    assert jsonstore.load(str(path)) == {}
    path.unlink()
    assert jsonstore.save(str(path), {'a': 1}) is True
    assert jsonstore.load(str(path), expect=dict) == {'a': 1}


# ── G53 proc: a capped git output is a cut read, never a whole one ──

def test_git_marks_a_capped_output_as_cut(monkeypatch, tmp_path):
    def capped(args, **kw):
        r = subprocess.CompletedProcess(args, 0, b'abc', b'')
        r.cut = True
        return r

    monkeypatch.setattr(proc, 'run_capped', capped)
    out = proc.git(['status'], str(tmp_path), max_bytes=2)
    assert out == 'abc' and out.cut


# ── G53 proc: Windows exit code 259 is also a real exit code ──

class _Ref:
    def __init__(self, obj):
        self.obj = obj


class _FakeK32:
    def __init__(self, wait_result):
        self.wait_result = wait_result

    def OpenProcess(self, access, inherit, pid):
        return 1

    def GetExitCodeProcess(self, h, code_ref):
        code_ref._obj.value = 259          # the process exited with code 259
        return 1

    def WaitForSingleObject(self, h, ms):
        return self.wait_result            # 0 = signalled (exited), 0x102 = still running

    def CloseHandle(self, h):
        return 1


class _FakeWindll:
    def __init__(self, k32):
        self.kernel32 = k32


def test_pid_alive_reads_an_exited_process_with_code_259_as_dead(monkeypatch):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(ctypes, 'windll', _FakeWindll(_FakeK32(wait_result=0)), raising=False)
    assert proc.pid_alive(4242) is False


def test_pid_alive_still_reads_a_running_process_as_alive(monkeypatch):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(ctypes, 'windll', _FakeWindll(_FakeK32(wait_result=0x102)), raising=False)
    assert proc.pid_alive(4242) is True


# ── G53 proc: a stop that the child survives must escalate, not report success ──

def test_kill_pid_tree_escalates_to_sigkill_when_sigterm_is_ignored(monkeypatch):
    sent = []
    alive = {'v': True}

    def fake_kill(pid, sig):
        sent.append(sig)
        if sig == 9:
            alive['v'] = False

    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc.os, 'getpgid', lambda pid: -1, raising=False)
    monkeypatch.setattr(proc.os, 'kill', fake_kill)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 'T')
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: alive['v'])
    monkeypatch.setattr(proc, '_TERM_GRACE', 0.01, raising=False)

    assert proc.kill_pid_tree(4242, 'T') is True
    assert sent == [15, 9]
    assert alive['v'] is False


# ── G57 main: a launch keeps the flags other writers keep in project_defaults ──

def test_remembering_a_launch_keeps_the_flags_other_writers_own():
    from claude_sessions import main
    settings = {'project_defaults': {'enc': {
        'memory_hook': True, 'worklog': True, 'auto_memory': True, 'hidden': True,
        'effort': 'low'}}}
    main._remember_project_launch(settings, 'enc',
                                  {'effort': 'high', 'model': 'm', 'perm': 'default'})
    pd = settings['project_defaults']['enc']
    assert pd['effort'] == 'high' and pd['permission'] == 'default'
    assert pd['memory_hook'] is True and pd['worklog'] is True
    assert pd['auto_memory'] is True and pd['hidden'] is True


# ── G57 main: the scriptable CLIs survive a cp1252 console ──

def test_recall_output_with_non_cp1252_text_does_not_raise_on_a_cp1252_console(monkeypatch):
    from claude_sessions import main
    stdout = io.TextIOWrapper(io.BytesIO(), encoding='cp1252', errors='strict')
    monkeypatch.setattr(sys, 'stdout', stdout)
    monkeypatch.setattr(sys, 'argv', ['archeus', 'recall', 'x'])
    monkeypatch.setattr(main, '_recall_cli', lambda q: print('memo \u2713 \u20ac'))
    main.run()


# ── G57 main: a .cmd shim never gets a metacharacter argument through cmd.exe ──

def test_direct_launch_refuses_a_cmd_shim_whose_argument_has_a_metacharacter(monkeypatch, tmp_path):
    from claude_sessions import main, workspace
    calls = []
    monkeypatch.setattr(main.render, 'screen_restore', lambda: None)
    monkeypatch.setattr(main, 'build_launch_command',
                        lambda *a: (['C:\\bin\\claude.cmd', '--append-system-prompt', 'a & calc'],
                                    {}, 'folder'))
    monkeypatch.setattr(main, '_cls', lambda: None)
    monkeypatch.setattr(main, 'pause', lambda *a, **k: None)
    monkeypatch.setattr(workspace, 'update_manifest', lambda *a, **k: None)
    monkeypatch.setattr(main.subprocess, 'call', lambda args, **kw: calls.append(args) or 0)
    main._direct_launch(str(tmp_path), 'enc', 'new', {})
    assert calls == []
