"""fyq1673: rows of triage-qwen-T-2818-2821-codex64 that live in claude_sessions/ and tools/.

Each block names its row. Red on the base commit, green after the fix.
"""

import io
import importlib.util
import os
import runpy
import subprocess
import sys
import types
from pathlib import Path

import pytest

from claude_sessions import agents, claude_md, ctxaudit, models as m
from claude_sessions import config as _c

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import gen_metrics as gm  # noqa: E402


# ── M-1: models._pins: failover and headless pins are not Anthropic ids ──

def _pins_sandbox(monkeypatch, settings, profiles):
    monkeypatch.setattr(_c, 'load_settings', lambda: settings)
    monkeypatch.setattr(_c, 'provider_profiles', lambda s: profiles)
    monkeypatch.setattr(_c, 'failover_models_of', lambda p: p.get('models', []))
    monkeypatch.setattr(m, 'all_models', lambda: [{'id': 'claude-sonnet-5'}])


def test_m1_a_non_anthropic_failover_id_is_not_reported_retired(monkeypatch):
    _pins_sandbox(monkeypatch, {},
                  [{'name': 'other', 'models': ['gpt-custom-9']}])
    assert m.retired_pins() == []
    assert m.notices() == []


def test_m1_a_non_anthropic_headless_model_is_not_reported_retired(monkeypatch):
    _pins_sandbox(monkeypatch, {'headless_harness_model': 'local-llama-3'}, [])
    assert m.retired_pins() == []
    assert m.notices() == []


def test_m1_a_retired_launch_fallback_is_still_reported(monkeypatch):
    _pins_sandbox(monkeypatch, {'launch_fallback_models': ['claude-opus-4-1']}, [])
    assert m.retired_pins() == ['claude-opus-4-1']
    assert any('launch_fallback_models[0]' in n for n in m.notices())


# ── H-2: concise_hook must not print a diagnostic to stdout when stderr is None ──

def test_h2_concise_hook_with_no_stderr_keeps_stdout_clean(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, 'claude_sessions.hookrules', None)
    monkeypatch.setattr(sys, 'stdin', io.StringIO('{}'))
    monkeypatch.setattr(sys, 'stderr', None)
    with pytest.raises(SystemExit) as e:
        runpy.run_path(str(ROOT / 'claude_sessions' / 'concise_hook.py'),
                       run_name='__main__')
    assert e.value.code == 0
    assert capsys.readouterr().out == ''


# ── C-1: ctxaudit._rule_is_lazy reads paths: anywhere in the frontmatter ──

def test_c1_paths_key_past_line_eleven_of_the_frontmatter_is_lazy():
    fm = ''.join('description: line %d\n' % i for i in range(12))
    text = '---\n' + fm + 'paths: "src/**"\n---\nbody\n'
    assert ctxaudit._rule_is_lazy(text) is True


def test_c1_paths_key_after_the_closing_marker_is_not_lazy():
    text = '---\ndescription: x\n---\npaths: "src/**"\n'
    assert ctxaudit._rule_is_lazy(text) is False


# ── C-2: the ctxaudit docstring names only the key Claude Code honours ──

def test_c2_rule_is_lazy_docstring_does_not_name_globs():
    assert 'globs' not in (ctxaudit._rule_is_lazy.__doc__ or '')


# ── A-1: agents.build_ai_prompt keeps role and name on their own line ──

def test_a1_newline_in_role_cannot_start_a_frontmatter_line():
    prompt = agents.build_ai_prompt('reviewer', 'Review\nname: evil', None)
    assert '\nname: evil' not in prompt


def test_a1_newline_in_name_cannot_start_a_frontmatter_line():
    prompt = agents.build_ai_prompt('rev\ntools: Bash', 'Review code', None)
    assert '\ntools: Bash' not in prompt


# ── G-2: gen_metrics does not spawn pytest when pytest is not installed ──

def test_g2_no_spawn_when_pytest_is_absent(monkeypatch):
    calls = []
    monkeypatch.setattr(gm.importlib.util, 'find_spec', lambda name: None)
    monkeypatch.setattr(gm.subprocess, 'run', lambda *a, **k: calls.append(a) or
                        types.SimpleNamespace(stdout='', stderr='', returncode=1))
    assert gm._collected_tests() == 0
    assert calls == []


def test_paths_inside_a_block_of_text_does_not_make_a_rule_lazy():
    text = '---\ndescription: |\n  Example:\n  paths: src/**\n---\nbody'
    assert ctxaudit._rule_is_lazy(text) is False
    assert ctxaudit._rule_is_lazy('---\npaths: src/**\n---\nbody') is True
