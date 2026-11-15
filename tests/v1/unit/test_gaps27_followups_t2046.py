"""T-2046 follow-ups (P20): two defects found after the gaps27 round.

1  claude_sessions/plan_execute.py per-step loop (~:613) numbers and rejoins with
   str.splitlines(), while _step_lines/edit_plan split with _plan_lines (only \\n
   after \\r\\n is normalised). A lone \\r is a break to splitlines and not to the
   editor, so the approval prompts and the editor disagree, and the rejoin turns
   a lone \\r into \\n.
2  archeus/core/application/conversation.py post_message (:84) drops only category
   Cf before its empty check, so a message of blank fillers (U+3164, U+2800, ...)
   is accepted as text. It must be refused with the empty-message error.

No existing test pins the opposite behaviour (grep of tests/ for the lone-\\r plan
and for the filler characters found none), so no xfail is needed here.

No model, no process, no network. Plans and files live under tmp_path.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))

from archeus.core.application import conversation as X  # noqa: E402
from claude_sessions import config, diffview, plan_execute, render, sessions, ui  # noqa: E402


BLANK_FILLERS = ['\u3164', '\u2800', '\u115f', '\u1160', '\uffa0', '\u3164 \u2800', '\u200b\u3164']


@pytest.fixture
def launch(monkeypatch, tmp_path):
    rec = {'launched': [], 'flash': [], 'prompts': [], 'confirm': True}
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'active_provider', lambda s=None: {})
    monkeypatch.setattr(config, 'provider_env', lambda prof, model=None: {})
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [('default', str(tmp_path / 'acct'))])
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda folder: [])
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda folder: [])
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(ui, 'menu', lambda items, title, **k: None)
    monkeypatch.setattr(ui, 'text_input', lambda prompt, default='': 'build it')
    monkeypatch.setattr(ui, 'confirm', lambda q, **k: rec['prompts'].append(q) or rec['confirm'])
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: rec['flash'].append(msg))
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: True)
    monkeypatch.setattr(render, 'screen_restore', lambda: None)
    monkeypatch.setattr(render, 'screen_init', lambda: None)
    monkeypatch.setattr('subprocess.call', lambda args, **k: rec['launched'].append(args) or 0)
    monkeypatch.setattr(plan_execute, '_plan', lambda task, model, cwd, effort='', cfgdir='': '')
    monkeypatch.setattr(plan_execute, 'PLAN_FILE', os.path.join('.archeus', 'plan-latest.md'))
    return rec


def _project(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    return str(proj)


def test_per_step_prompts_number_the_same_steps_the_editor_sees(launch, tmp_path):
    plan = '1. add auth\r2. add tests\n3. verify'
    plan_execute.run(_project(tmp_path), str(tmp_path / 'pf'), 'p', plan=plan, per_step=True)
    _, editor_steps = plan_execute._step_lines(plan)
    assert [p for p in launch['prompts'] if p.startswith('Step ')] == [
        f'Step {n}: {ln.strip()}' for n, ln in enumerate(editor_steps, 1)]


def test_per_step_approved_plan_keeps_a_lone_carriage_return(launch, tmp_path):
    plan = '1. add auth\r2. add tests\n3. verify'
    proj = _project(tmp_path)
    plan_execute.run(proj, str(tmp_path / 'pf'), 'p', plan=plan, per_step=True)
    with open(os.path.join(proj, '.archeus', 'plan-latest.md'), encoding='utf-8', newline='') as f:
        saved = f.read().replace('\r\n', '\n')
    assert saved.endswith('1. add auth\r2. add tests\n3. verify\n')


@pytest.mark.parametrize('bad', BLANK_FILLERS)
def test_post_message_refuses_a_blank_filler_text_as_empty(bad):
    class Untouchable:
        def __getattr__(self, name):
            raise AssertionError('a refused message must not reach the store')
    with pytest.raises(ValueError, match='a message has text'):
        X.post_message(Untouchable(), actor='u', text=bad)


def test_post_message_keeps_text_that_has_visible_characters():
    class Reached(Exception):
        pass

    class Probe:
        def __getattr__(self, name):
            raise Reached(name)
    for ok in ('a real turn', 'ok\u3164'):
        with pytest.raises(Reached):
            X.post_message(Probe(), actor='u', text=ok)
