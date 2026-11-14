"""T-1893 (P20 probe): claude/codex argv sites that take a settings- or
request-supplied value without launch.py's leading-'-' guard (_value).

Passing probes pin the edge behaviour that is correct today. Strict xfails mark
a value starting with '-' landing in argv right after its flag.

add-dir sites (gui_api.py:3325, codex.py:354) are not xfailed: launch.py:212
has no guard for add-dirs and tests/test_gaps6_claude_sessions_launch_b.py:147
pins '-evil' passing through, so the premise does not hold there.
"""

import os
import subprocess
from types import SimpleNamespace

import pytest

from claude_sessions import config as config_mod
from claude_sessions import context_inject as ci
from claude_sessions import gui_api, harnesses, llmcall, proc, stats, store, transcript, ui
from claude_sessions import sessions as sessions_mod
from claude_sessions.paths import encode_component

SID = 'aaaa0000-0000-0000-0000-000000000000'
EXE = 'claude-test-bin'
DASH = '--dangerously-skip-permissions'


@pytest.fixture
def world(monkeypatch, tmp_path):
    cfg = tmp_path / 'acct-cfg'
    project = tmp_path / 'proj'
    project.mkdir()
    enc = encode_component(str(project))
    proj_folder = cfg / 'projects' / enc
    proj_folder.mkdir(parents=True)
    ctx_file = tmp_path / 'injected-context.md'

    settings = {'default_model': '', 'default_permission': '', 'project_defaults': {}}
    add_dirs = []
    calls = []
    spawned = []

    monkeypatch.setattr(ci, 'CTX_FILE', str(ctx_file))
    monkeypatch.setattr(config_mod, 'load_settings', lambda: dict(settings))
    monkeypatch.setattr(config_mod, 'get_claude_exe', lambda: EXE)
    monkeypatch.setattr(config_mod, 'account_env', lambda d: {})
    monkeypatch.setattr(harnesses, 'instances',
                        lambda: [('acct', str(cfg), harnesses.DEFAULT)])
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: {'id': harnesses.DEFAULT})
    monkeypatch.setattr(sessions_mod, 'read_extra_paths', lambda folder: [])
    monkeypatch.setattr(sessions_mod, 'load_add_dirs', lambda folder: list(add_dirs))
    monkeypatch.setattr(sessions_mod, 'load_name', lambda folder, sid: 'Alpha')
    monkeypatch.setattr(transcript, 'iter_transcript', lambda p, **k: [])
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(store, 'workfile',
                        lambda p, *parts: os.path.join(str(tmp_path), 'wf', *parts))
    monkeypatch.setattr(ci, 'find_sessions_across_accounts',
                        lambda p: [('acct', str(proj_folder), SID, 1, 'p', 'Alpha')])
    monkeypatch.setattr(ui, 'menu', lambda items, title, *a, **k: 0)
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(subprocess, 'call',
                        lambda args, **kw: calls.append((args, kw)) or 0)
    monkeypatch.setattr(proc, 'spawn_terminal',
                        lambda args, **kw: spawned.append((args, kw)) or (object(), ''))
    return SimpleNamespace(cfg=cfg, project=project, enc=enc, proj_folder=proj_folder,
                           settings=settings, add_dirs=add_dirs, calls=calls,
                           spawned=spawned, tmp=tmp_path, ctx_file=ctx_file)


def _run_inject(w):
    return ci.run(str(w.project), str(w.proj_folder), 'proj')


def _gui_inject(w):
    return gui_api.api_inject_launch({}, {
        'path': str(w.project), 'enc': w.enc, 'cfgdir': str(w.cfg),
        'sid': SID, 'account': 'acct', 'target_cfgdir': str(w.cfg)})


def _values_after(args, flag):
    return [args[i + 1] for i, a in enumerate(args[:-1]) if a == flag]


def test_default_settings_add_no_model_or_permission_flag(world):
    assert _run_inject(world) is True
    args = world.calls[0][0]
    assert args[0] == EXE
    assert '--model' not in args
    assert '--permission-mode' not in args


def test_dash_led_relative_add_dir_is_made_absolute(world, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    os.makedirs('-x-dir')
    world.add_dirs.append('-x-dir')
    _run_inject(world)
    args = world.calls[0][0]
    assert _values_after(args, '--add-dir') == [os.path.abspath('-x-dir')]


def test_non_utf8_base_prompt_is_read_leniently_and_never_written_back(world):
    base = world.proj_folder / 'system-prompt.txt'
    raw = b'\xef\xbb\xbfBase \xff\xfe rules\n'
    base.write_bytes(raw)
    assert _run_inject(world) is True
    assert base.read_bytes() == raw
    with open(os.path.join(str(world.tmp), 'wf', 'context-system-prompt.txt'),
              encoding='utf-8') as f:
        merged = f.read()
    assert merged.startswith('Base')
    assert 'Prior conversation context' in merged


def test_numeric_session_name_renders_as_header_text(world, monkeypatch):
    monkeypatch.setattr(sessions_mod, 'load_name', lambda folder, sid: 12345)
    ctx_path, title = ci._write_context_file(str(world.project), str(world.proj_folder),
                                             SID, 'acct')
    assert title == '12345'
    with open(ctx_path, encoding='utf-8') as f:
        assert f.readline() == '# Prior session context — 12345\n'


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/context_inject.py:188 a settings model starting with '-' is "
    "appended as the element after --model; launch.py:152 _value() refuses it"))
def test_inject_model_from_settings_never_starts_with_dash(world):
    world.settings['default_model'] = DASH
    _run_inject(world)
    args = world.calls[0][0] if world.calls else []
    assert not [v for v in _values_after(args, '--model') if v.startswith('-')]


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/context_inject.py:190 a settings permission starting with '-' "
    "is appended after --permission-mode; config.effective_perm passes it through "
    "and launch.py:186 _value() refuses it"))
def test_inject_permission_from_settings_never_starts_with_dash(world):
    world.settings['default_permission'] = DASH
    _run_inject(world)
    args = world.calls[0][0] if world.calls else []
    assert not [v for v in _values_after(args, '--permission-mode') if v.startswith('-')]


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui_api.py:3317 a settings model starting with '-' is appended "
    "after --model in api_inject_launch; launch.py:152 _value() refuses it"))
def test_gui_inject_model_from_settings_never_starts_with_dash(world):
    world.settings['default_model'] = DASH
    _gui_inject(world)
    args = world.spawned[0][0] if world.spawned else []
    assert not [v for v in _values_after(args, '--model') if v.startswith('-')]


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/gui_api.py:3319 a settings permission starting with '-' is "
    "appended after --permission-mode in api_inject_launch; launch.py:186 _value() "
    "refuses it"))
def test_gui_inject_permission_from_settings_never_starts_with_dash(world):
    world.settings['default_permission'] = DASH
    _gui_inject(world)
    args = world.spawned[0][0] if world.spawned else []
    assert not [v for v in _values_after(args, '--permission-mode') if v.startswith('-')]


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/llmcall.py:56 a model starting with '-' is appended after --model "
    "in build_headless_args; launch.py:152 _value() refuses the same value"))
def test_headless_model_never_starts_with_dash():
    argv, _stdin = llmcall.build_headless_args(EXE, 'prompt', model=DASH)
    assert not [v for v in _values_after(argv, '--model') if v.startswith('-')]
