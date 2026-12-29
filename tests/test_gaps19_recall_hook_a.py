"""Gap tests for claude_sessions/recall_hook.py: the per-project gate, the prompt path and the stand-down guard."""

import io
import json
import os
import runpy
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import config, recall, recall_hook
from claude_sessions.paths import encode_component

HOOK = recall_hook.__file__


@pytest.fixture(autouse=True)
def _no_real_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)


@pytest.fixture(autouse=True)
def _settings_and_retrieve(monkeypatch):
    monkeypatch.setattr(config, 'load_settings', lambda: {'memory_prompt_hook': True})

    def no_retrieve(*_a):
        raise AssertionError('recall.retrieve must not run here')
    monkeypatch.setattr(recall, 'retrieve', no_retrieve)


def _graph(tmp_path):
    p = tmp_path / '.archeus' / 'memory'
    p.mkdir(parents=True)
    (p / 'graph.json').write_text('{}', encoding='utf-8')
    return str(tmp_path)


def _stdin(monkeypatch, payload):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr(sys, 'stdin', io.StringIO(text))


def _prompt(cwd, prompt='alpha bravo'):
    return {'hook_event_name': 'UserPromptSubmit', 'cwd': cwd, 'prompt': prompt}


def test_project_override_beats_global_default(tmp_path):
    cwd = str(tmp_path)
    enc = encode_component(os.path.abspath(cwd))
    off_over_on = {'memory_prompt_hook': True, 'project_defaults': {enc: {'memory_hook': False}}}
    on_over_off = {'memory_prompt_hook': False, 'project_defaults': {enc: {'memory_hook': True}}}
    assert recall_hook._enabled_for(cwd, off_over_on) is False
    assert recall_hook._enabled_for(cwd, on_over_off) is True
    assert recall_hook._enabled_for(cwd, {'memory_prompt_hook': True}) is True


def test_bad_project_defaults_fall_back_to_global(tmp_path):
    cwd = str(tmp_path)
    assert recall_hook._enabled_for(cwd, {'memory_prompt_hook': True, 'project_defaults': ['junk']}) is True
    assert recall_hook._enabled_for(cwd, {'memory_prompt_hook': False, 'project_defaults': ['junk']}) is False


def test_no_graph_or_blank_prompt_never_loads_settings(tmp_path, monkeypatch):
    def boom():
        raise AssertionError('settings loaded')
    monkeypatch.setattr(config, 'load_settings', boom)
    assert recall_hook._prompt_submit(str(tmp_path), 'alpha bravo') == 0
    cwd = _graph(tmp_path)
    assert recall_hook._prompt_submit(cwd, '   \n') == 0


def test_settings_failure_is_silent_exit_zero(tmp_path, monkeypatch, capsys):
    cwd = _graph(tmp_path)

    def broken():
        raise RuntimeError('settings unreadable')
    monkeypatch.setattr(config, 'load_settings', broken)
    _stdin(monkeypatch, _prompt(cwd))
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(HOOK, run_name='__main__')
    assert exc.value.code == 0
    assert capsys.readouterr().out == ''


def test_injection_payload_shape(tmp_path, monkeypatch, capsys):
    cwd = _graph(tmp_path)
    seen = []
    monkeypatch.setattr(recall, 'retrieve',
                        lambda *a: seen.append(a) or {'empty': False, 'text': 'context text'})
    _stdin(monkeypatch, _prompt(cwd))
    assert recall_hook.main() == 0
    assert seen == [(cwd, None, 'alpha bravo', 600)]
    out = json.loads(capsys.readouterr().out)['hookSpecificOutput']
    assert out == {'hookEventName': 'UserPromptSubmit', 'additionalContext': 'context text'}


def test_empty_retrieval_prints_nothing(tmp_path, monkeypatch, capsys):
    cwd = _graph(tmp_path)
    monkeypatch.setattr(recall, 'retrieve', lambda *a: {'empty': True, 'text': ''})
    _stdin(monkeypatch, _prompt(cwd))
    assert recall_hook.main() == 0
    assert capsys.readouterr().out == ''


def test_execution_env_stands_down(tmp_path, monkeypatch, capsys):
    cwd = _graph(tmp_path)

    def must_not_run(*_a):
        raise AssertionError('retrieve reached inside an execution')
    monkeypatch.setattr(recall, 'retrieve', must_not_run)
    monkeypatch.setenv('ARCHEUS_EXECUTION_ID', 'exe_TEST')
    stdin = io.StringIO(json.dumps(_prompt(cwd)))
    monkeypatch.setattr(sys, 'stdin', stdin)
    assert recall_hook.main() == 0
    assert stdin.tell() == 0
    assert capsys.readouterr().out == ''


@pytest.mark.parametrize('text', ['[1, 2]', '"prompt"', 'not json'])
def test_non_dict_payload_is_ignored(monkeypatch, capsys, text):
    _stdin(monkeypatch, text)
    assert recall_hook.main() == 0
    assert capsys.readouterr().out == ''


@pytest.mark.parametrize('event', ['Stop', 'SessionStart', 'PreToolUse', ''])
def test_other_events_do_not_retrieve(tmp_path, monkeypatch, capsys, event):
    cwd = _graph(tmp_path)
    _stdin(monkeypatch, {'hook_event_name': event, 'cwd': cwd, 'prompt': 'alpha bravo'})
    assert recall_hook.main() == 0
    assert capsys.readouterr().out == ''


def test_cwd_defaults_to_process_cwd(tmp_path, monkeypatch, capsys):
    _graph(tmp_path)
    monkeypatch.chdir(tmp_path)
    seen = []
    monkeypatch.setattr(recall, 'retrieve',
                        lambda *a: seen.append(a) or {'empty': True, 'text': ''})
    _stdin(monkeypatch, {'hook_event_name': 'UserPromptSubmit', 'prompt': 'alpha bravo'})
    assert recall_hook.main() == 0
    assert os.path.samefile(seen[0][0], str(tmp_path))
