"""fyq1739 (Q453): a headless call to a `.cmd`/`.bat` Claude refuses a model or effort value
that holds a cmd.exe sign, with a message. Nothing else in the argument list is checked."""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base
from archeus.harnesses.claude_code import adapter as cc
from claude_sessions import config, gui_api, llmcall, memory, ui

SCHEMA = {'type': 'object', 'properties': {'a': {'type': 'string'}}}


@pytest.fixture(autouse=True)
def _own_homes(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))


@pytest.fixture
def spawned(monkeypatch):
    """Every argv that reaches Popen; each child answers `ok` and exits 0."""
    seen = []

    class Child:
        returncode = 0
        pid = 1

        def __init__(self, argv, **kw):
            seen.append(argv)

        def communicate(self, input=None, timeout=None):
            return '{"result": "ok", "structured_output": {"a": "b"}}', None

        def poll(self):
            return 0

    monkeypatch.setattr(llmcall.subprocess, 'Popen', Child)
    return seen


@pytest.fixture
def silent(monkeypatch, tmp_path):
    """A memory build on a background thread, Claude installed as a `.cmd`."""
    exe = str(tmp_path / 'claude.cmd')
    monkeypatch.setattr(config, 'get_claude_exe', lambda: exe)
    monkeypatch.setattr(memory._tls, 'silent', True, raising=False)
    return exe


@pytest.mark.parametrize('flag', ['--model', '--effort'])
@pytest.mark.parametrize('shim', ['claude.cmd', 'CLAUDE.BAT'])
def test_a_shim_refuses_a_cmd_sign_in_a_model_or_effort(spawned, flag, shim):
    r = llmcall.run_headless([shim, '-p', flag, 'x&calc'], 'p')
    assert spawned == [] and r.returncode is None
    assert flag[2:] in r.error and 'metacharacter' in r.error


def test_an_exe_install_takes_the_same_value(spawned):
    assert llmcall.run_headless(['claude.exe', '-p', '--model', 'x&y'], 'p').returncode == 0
    assert len(spawned) == 1


def test_a_memory_build_with_a_json_schema_runs_on_a_cmd_install(spawned, silent, tmp_path):
    got = memory._claude_json('p', str(tmp_path), SCHEMA, model='claude-haiku-4-5')
    assert got == {'a': 'b'}
    (argv,) = spawned
    assert argv[0] == silent and json.loads(argv[argv.index('--json-schema') + 1]) == SCHEMA


def test_a_memory_build_says_why_the_model_was_refused(spawned, silent, tmp_path):
    assert memory._claude_json('p', str(tmp_path), SCHEMA, model='x&calc') is None
    assert spawned == []
    assert 'model' in memory.why_failed() and 'metacharacter' in memory.why_failed()


def test_a_job_that_fails_on_it_says_why(spawned, monkeypatch):
    import threading
    monkeypatch.setattr(gui_api._JOBCTX, 'job', {'cancel_event': threading.Event()}, raising=False)
    assert gui_api._run_cancellable(['claude.cmd', '-p', '--effort', 'a|b']) == ''
    assert 'effort' in gui_api._subprocess_error_detail()


def test_the_terminal_progress_call_flashes_the_refusal(monkeypatch):
    import subprocess
    said, ran = [], []
    monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: ran.append(a))
    monkeypatch.setattr(ui, 'flash', lambda msg, ok=True, secs=0: said.append((msg, ok)))
    out = ui.run_with_progress_stdin(['claude.cmd', '-p', '--model', 'a^b'], 'p', (), 'x')
    assert out == (None, False) and ran == []
    ((msg, ok),) = said
    assert ok is False and 'model' in msg and 'metacharacter' in msg


@pytest.mark.parametrize('field', ['model', 'effort'])
def test_the_v1_adapter_refuses_it_too(tmp_path, field):
    spec = base.ExecutionSpec(execution_id=ids.new_id('execution'), prompt='p',
                              workdir=str(tmp_path), **{field: 'a&b'})
    with pytest.raises(base.SpawnFailed, match='metacharacter'):
        cc.ClaudeCodeAdapter(exe='claude.cmd').argv(spec, 'sess')
