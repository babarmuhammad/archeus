"""R52 T-2227 probes for Qwen findings F7-F12 (loops, plan_execute, quota, rotate, pi).

Each strict xfail fails for the reason in its marker. When its fix lands the
marker is removed and the probe becomes a plain pin. Nothing here touches a real
crontab, a real network or a real account home.
"""

import json
import os
import shlex
import time
from types import SimpleNamespace

import pytest

from claude_sessions import (config, harnesses, loops, memory, pi, plan_execute, proc,
                             quota, rotate, sessions, store, system_prompt)


def _ok(stdout=''):
    return SimpleNamespace(stdout=stdout, stderr='', returncode=0)


def _run_loop_claude(monkeypatch, tmp_path, row_extra=None):
    calls = []
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/bin/claude.exe')
    monkeypatch.setattr(config, 'account_env', lambda cfgdir: {})
    monkeypatch.setattr(memory, '_budget_args', lambda: [])
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, ''))

    def fake_run(argv, **kw):
        calls.append((list(argv), kw))
        return _ok('out')
    monkeypatch.setattr(proc, 'run', fake_run)
    row = {'prompt': 'check CI', 'perm': 'dontAsk', 'path': str(tmp_path)}
    row.update(row_extra or {})
    loops._run_claude(row)
    return calls[0]


@pytest.mark.xfail(strict=True, reason="F7: scheduled loop argv has no --max-turns or --disallowedTools")
def test_scheduled_loop_argv_carries_turn_cap_and_tool_fence(monkeypatch, tmp_path):
    argv, _kw = _run_loop_claude(monkeypatch, tmp_path)
    assert '--max-turns' in argv
    assert '--disallowedTools' in argv


@pytest.mark.xfail(strict=True, reason="F7: scheduled loop stdin lacks sessions.HEADLESS_MARK")
def test_scheduled_loop_prompt_carries_headless_mark(monkeypatch, tmp_path):
    _argv, kw = _run_loop_claude(monkeypatch, tmp_path)
    assert sessions.HEADLESS_MARK in kw['stdin']


@pytest.mark.xfail(strict=True, reason="F8: build_exec_launch joins extra PATH dirs with ';' on every platform")
def test_extra_path_dirs_join_with_the_platform_separator(monkeypatch, tmp_path):
    monkeypatch.setattr(os, 'pathsep', ':')
    monkeypatch.setenv('PATH', '/usr/bin')
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda folder: ['/a', '/b'])
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda folder: [])
    monkeypatch.setattr(system_prompt, 'merged_system_prompt', lambda *a: None)
    proj = tmp_path / 'proj'
    proj.mkdir()
    folder = tmp_path / 'folder'
    folder.mkdir()
    _args, env = plan_execute.build_exec_launch(str(proj), str(folder), 'task', '')
    assert env['PATH'] == '/a:/b:/usr/bin'


@pytest.mark.xfail(strict=True, reason="F9: POSIX cron line joins argv without shell quoting, so spaced paths split")
def test_cron_line_quotes_argv_elements_that_contain_spaces(monkeypatch):
    argv = ['/home/me/my venv/bin/python', '-m', 'claude_sessions', '--loop-run',
            'abc123', '--cfgdir', '/home/me/my acct']
    written = {}

    def fake_run(args, **kw):
        if args == ['crontab', '-l']:
            return _ok('')
        written['text'] = kw.get('stdin')
        return _ok()
    monkeypatch.setattr(proc, 'run', fake_run)
    loops._cron_write('abc123', 15, argv)
    line = written['text'].strip()
    body = line[:line.rindex('# ')].rstrip()
    assert shlex.split(body)[5:] == argv


@pytest.fixture
def latch_sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(quota, '_latch', (0.0, {}))
    monkeypatch.setattr(store, 'temp_root', lambda: str(tmp_path))
    return tmp_path


@pytest.mark.xfail(strict=True, reason="F10: note_limit writes the latch file from a stale read cache and drops another account's entry")
def test_note_limit_keeps_an_entry_written_after_the_cache_was_read(latch_sandbox):
    a = str(latch_sandbox / 'acct-a')
    b = str(latch_sandbox / 'acct-b')
    quota.note_limit(a, window=False, ttl=300)
    quota._latch = (time.time(), {})
    quota.note_limit(b, window=False, ttl=300)
    with open(quota.latch_file(), encoding='utf-8') as f:
        d = json.load(f)
    assert quota._key(a) in d
    assert quota._key(b) in d


@pytest.mark.xfail(strict=True, reason="F11: offer proceeds to notify and hand off when mark_offered cannot stamp")
def test_offer_is_refused_when_the_stamp_cannot_be_written(monkeypatch):
    calls = []
    monkeypatch.setattr(rotate, 'enabled', lambda: True)
    monkeypatch.setattr(rotate, 'next_account', lambda: 'acct-b')
    monkeypatch.setattr(rotate, 'name_of', lambda cfg: 'acct-a' if cfg is None else 'acct-b')
    monkeypatch.setattr(rotate, 'hands_off', lambda: False)
    monkeypatch.setattr(rotate, '_log', lambda *a, **k: None)
    monkeypatch.setattr(rotate, '_notify', lambda *a, **k: calls.append('notify'))
    monkeypatch.setattr(rotate, 'continue_session', lambda *a, **k: calls.append('continue') or True)
    monkeypatch.setattr(quota, 'offered_recently', lambda sid: False)
    monkeypatch.setattr(quota, 'mark_offered', lambda sid: False)
    acted, _msg = rotate.offer('/s/t', '', 'S1')
    assert acted is False
    assert calls == []


def test_auth_state_with_an_empty_home_never_reads_the_working_directory(monkeypatch, tmp_path):
    home = tmp_path / 'pi-home'
    home.mkdir()
    cwd = tmp_path / 'cwd'
    cwd.mkdir()
    (cwd / 'auth.json').write_text('{"x": 1}', encoding='utf-8')
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid=None: str(home))
    monkeypatch.chdir(cwd)
    assert pi.auth_state('') == 'missing'
