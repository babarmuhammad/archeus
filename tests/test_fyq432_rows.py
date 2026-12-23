"""FYQ-432 rows: triage r56 groups G4, G5, G8, G9, G10, G11, G14, G16 (2350, 2352,
2353, 2354, 2355, 2356, 2357, 2361). Every path is under tmp_path; no network.
"""

import json
import os
import sys
import time
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from archeus.infra.db import connection
from claude_sessions import automode, claude_md as cm, hooks, memdirty_hook, models
from claude_sessions import usage, versions, worklog, worktrees as w

BRANCH = 'feature/x'
MERGE = ['merge', '--no-ff', '--no-edit', '--', BRANCH]
REV = ['rev-parse', '--verify', '--quiet', BRANCH + '^{commit}']


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)


class _ThreadThatCannotStart:
    def __init__(self, *args, **kwargs):
        pass

    def start(self):
        raise RuntimeError("can't start new thread")


# ── G4 worktrees.merge_into_main ──

def test_failed_merge_does_not_abort_a_merge_another_process_started(monkeypatch, tmp_path):
    cwd = str(tmp_path)
    (tmp_path / '.git').mkdir()
    calls = []

    def run(args, cwd_, **kwargs):
        calls.append(list(args))
        if list(args) == MERGE:
            with open(os.path.join(cwd, '.git', 'MERGE_HEAD'), 'w', encoding='utf-8') as f:
                f.write('c' * 40 + '\n')
            return None
        if list(args) == REV:
            return 'b' * 40 + '\n'
        raise AssertionError(f'unexpected _git call: {args!r}')

    monkeypatch.setattr(w, '_git', run)
    ok, message = w.merge_into_main(cwd, BRANCH)
    assert ok is False and 'rolled back' not in message
    assert calls == [MERGE, REV]


def test_a_branch_name_longer_than_git_allows_is_refused_before_any_git_call(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kw: calls.append(args))
    assert w.merge_into_main(str(tmp_path), 'x' * 300) == (False, 'not a branch name')
    assert calls == []


# ── G5 latch reset when Thread.start raises ──

def test_models_latch_is_released_when_the_thread_cannot_start(monkeypatch):
    monkeypatch.setattr(models, '_bg_started', False)
    monkeypatch.setattr(models.threading, 'Thread', _ThreadThatCannotStart)
    with pytest.raises(RuntimeError):
        models.refresh_in_background()
    assert models._bg_started is False


def test_versions_latch_is_released_when_the_thread_cannot_start(monkeypatch):
    monkeypatch.setattr(versions, '_bg_started', False)
    monkeypatch.setattr(versions._c, 'load_settings', lambda: {})
    monkeypatch.setattr(versions.threading, 'Thread', _ThreadThatCannotStart)
    with pytest.raises(RuntimeError):
        versions.start_background_check()
    assert versions._bg_started is False


def test_usage_poller_latch_is_released_when_the_thread_cannot_start(monkeypatch):
    monkeypatch.setattr(usage, '_started', False)
    monkeypatch.setattr(usage.threading, 'Thread', _ThreadThatCannotStart)
    with pytest.raises(RuntimeError):
        usage._ensure_started()
    assert usage._started is False


# ── G8 connection.read_only_uri keeps '..' for the OS to resolve ──

def test_read_only_uri_keeps_dotdot_so_a_symlinked_parent_resolves_on_the_os(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    uri = connection.read_only_uri('link/../x.db')
    assert '/link/../x.db' in uri


# ── G9 automode.record logs the OSError redacted ──

def test_denial_warning_logs_the_error_text_redacted(monkeypatch, tmp_path):
    from archeus.core import redact as redact_mod
    from claude_sessions import store
    logged = []
    monkeypatch.setattr(automode._c, 'log', types.SimpleNamespace(
        warning=lambda fmt, *args: logged.append(fmt % args)))
    monkeypatch.setattr(redact_mod, 'redact', lambda text: text.replace('SECRET', '***'))

    def boom(project_path):
        raise OSError('cannot write SECRET-denied.jsonl')
    monkeypatch.setattr(store, 'workdir', boom)

    assert automode.record(str(tmp_path), 'Bash', 'ls', 'why') is False
    assert logged and 'SECRET' not in logged[0] and '***' in logged[0]


# ── G10 uninstall removes our disabled copies too ──

def _our_command(script):
    return f'"{sys.executable}" "{os.path.join(hooks._PKG, script)}"'


def test_uninstall_memory_hook_removes_a_disabled_copy(tmp_path):
    settings = {'hooks_disabled': {'UserPromptSubmit': [{'matcher': '', 'hooks': [
        {'type': 'command', 'command': _our_command('recall_hook.py'), 'timeout': 5}]}]}}
    path = tmp_path / 'settings.json'
    path.write_text(json.dumps(settings), encoding='utf-8')
    hooks.uninstall_memory_hook(str(tmp_path))
    assert 'recall_hook.py' not in path.read_text(encoding='utf-8')


def test_worklog_install_refuses_a_non_dict_hooks_block_without_writing(tmp_path):
    settings = {'hooks': [], 'hooks_disabled': {'Stop': [{'hooks': [
        {'type': 'command', 'command': _our_command('worklog_hook.py'), 'timeout': 5}]}]}}
    path = tmp_path / 'settings.json'
    path.write_text(json.dumps(settings), encoding='utf-8')
    before = path.read_text(encoding='utf-8')
    assert hooks.install_worklog_hook(str(tmp_path)) is False
    assert path.read_text(encoding='utf-8') == before


# ── G11 memdirty takes the notebook path when file_path is not a string ──

def test_memdirty_records_notebook_path_when_file_path_is_not_text(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(memdirty_hook, 'read_stdin_json', lambda stream: {
        'hook_event_name': 'PostToolUse', 'cwd': str(tmp_path),
        'tool_input': {'file_path': {'x': 1}, 'notebook_path': 'nb.ipynb'}})
    monkeypatch.setattr(memdirty_hook, 'record', lambda cwd, path: seen.append(path) or 1)
    memdirty_hook.main()
    assert seen == ['nb.ipynb']


# ── G14 worklog caps each recorded path length ──

def test_worklog_truncates_an_overlong_edited_path(tmp_path):
    transcript = tmp_path / 't.jsonl'
    line = {'type': 'assistant', 'message': {'content': [
        {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': 'a' * 5000}}]}}
    transcript.write_text(json.dumps(line) + '\n', encoding='utf-8')
    _summary, files, _marks = worklog.summarize_transcript(str(transcript), str(tmp_path))
    assert files and max(len(f) for f in files) <= 300


# ── G16 an is_error result is an API failure even with no text ──

def test_ai_scaffold_falls_back_when_the_result_is_an_error_without_text(monkeypatch, tmp_path):
    model_out = '# P\n\n## Project context\n' + 'x' * 400 + '\n'
    fell_back = []

    class _Stream:
        def __init__(self, lines):
            self._lines = list(lines)

        def readline(self):
            return self._lines.pop(0) if self._lines else ''

    class _Proc:
        def __init__(self, argv, **kwargs):
            self.stdin = types.SimpleNamespace(write=lambda s: None, close=lambda: None)
            self.stdout = _Stream([
                json.dumps({'type': 'assistant', 'message': {'content': [
                    {'type': 'text', 'text': model_out}]}}) + '\n',
                json.dumps({'type': 'result', 'is_error': True, 'result': ''}) + '\n'])
            self.stderr = _Stream([])
            self.returncode = 0

        def wait(self):
            return 0

        def poll(self):
            return 0

        def terminate(self):
            pass

    from claude_sessions import diffview, quota, memory, render
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: False)
    monkeypatch.setattr(cm, 'subprocess', types.SimpleNamespace(
        Popen=_Proc, PIPE=-1, TimeoutExpired=Exception))
    monkeypatch.setattr(cm, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(quota, 'preflight', lambda argv, env: (None, None))
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(cm, '_on_job_thread', lambda: True)
    monkeypatch.setattr(cm, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(render, 'render_frame', lambda frame: None)
    monkeypatch.setattr(cm, 'time', types.SimpleNamespace(time=time.time,
                                                          monotonic=time.monotonic,
                                                          sleep=lambda s: None))
    monkeypatch.setattr(cm, 'scaffold_claude_md', lambda *a, **k: fell_back.append(True))
    d = tmp_path / 'p'
    d.mkdir()
    (d / 'CLAUDE.md').write_text('# P\n', encoding='utf-8')
    cm.ai_scaffold_claude_md(str(d), None)
    assert fell_back == [True]
