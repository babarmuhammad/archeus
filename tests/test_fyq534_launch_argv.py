"""T-2406 rows F1, F2, F6: the launch argv guard and add-dir resolution.

F1: the `_value` guard sat below the harness dispatch, so codex and pi got raw
add-dir and system-prompt values. F2: plan_execute and gui_api's inject built
--add-dir argv without the guard. F6: add-dirs.txt entries were not made
absolute, so a relative '-x' line read as an option and failed the launch.
"""
import os

import pytest

from claude_sessions import config, harnesses, launch, plan_execute, sessions


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    monkeypatch.chdir(tmp_path)
    (tmp_path / '-x').mkdir()
    seen = {}

    def impl(key, hid=None):
        def launch_argv(exe, choice, opts, path):
            seen['opts'] = opts
            return [exe]
        return launch_argv

    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(launch, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'otel_env', lambda st=None: {})
    monkeypatch.setattr(config, 'account_env', lambda cfgdir=None, harness=None: {})
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda p: [])
    monkeypatch.setattr(sessions, 'save_session_provider', lambda *a: True)
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: 'C:/fake/codex.exe')
    monkeypatch.setattr(harnesses, 'impl', impl)
    return seen


def opts(**kw):
    base = {'cfgdir': '', 'effort': '', 'model': '', 'perm': '', 'name': '',
            'worktree': '', 'agent': '', 'prompt': '', 'provider': '',
            'provider_model': '', 'sandbox': '', 'add_dirs': None}
    base.update(kw)
    if base['add_dirs'] is None:
        del base['add_dirs']
    return base


CODEX = lambda cfgdir=None: {'id': 'codex', 'label': 'Codex', 'efforts': []}


def test_codex_gets_absolute_add_dir_not_relative_dash_name(env, monkeypatch, tmp_path):
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda p: ['-x'])
    monkeypatch.setattr(harnesses, 'of', CODEX)
    launch.build_launch_command(str(tmp_path), None, 'new',
                                opts(cfgdir=str(tmp_path / 'acct')))
    assert env['opts']['add_dirs'] == [str(tmp_path / '-x')]


def test_claude_add_dir_dash_name_is_absolute_and_launches(env, monkeypatch, tmp_path):
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda p: ['-x'])
    args, _env, _ = launch.build_launch_command(str(tmp_path), None, 'new',
                                                opts(cfgdir=str(tmp_path / 'acct')))
    assert args[args.index('--add-dir') + 1] == str(tmp_path / '-x')


def test_alt_harness_rejects_nul_system_prompt_before_dispatch(env, monkeypatch, tmp_path):
    monkeypatch.setattr(harnesses, 'of', CODEX)
    with pytest.raises(RuntimeError):
        launch.build_launch_command(str(tmp_path), None, 'new',
                                    opts(cfgdir=str(tmp_path / 'acct'), system_prompt_file='a\x00b'))
    assert 'opts' not in env


def test_plan_execute_add_dirs_are_absolute(env, monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'config_dir', str(tmp_path / 'cfg'))
    proj = tmp_path / 'proj'
    proj.mkdir()
    (proj / 'add-dirs.txt').write_text('-x\n', encoding='utf-8')
    args, _env = plan_execute.build_exec_launch(str(tmp_path), str(proj), 'task', '',
                                                cfgdir=str(tmp_path / 'acct'))
    assert args[args.index('--add-dir') + 1] == str(tmp_path / '-x')


@pytest.mark.parametrize('field,value', [('effort', 'bogus'), ('perm', 'bogus')])
def test_claude_rejects_unknown_effort_or_perm_before_launch(env, tmp_path, field, value):
    with pytest.raises(RuntimeError):
        launch.build_launch_command(str(tmp_path), None, 'new',
                                    opts(cfgdir=str(tmp_path / 'acct'), **{field: value}))
