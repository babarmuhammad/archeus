"""fyq478: launch argv values that Claude Code reads as options are refused."""

from types import SimpleNamespace

import pytest

from claude_sessions import config, harnesses, launch, rotate, sessions


@pytest.fixture
def seams(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-cfg'))
    monkeypatch.setattr(rotate, 'elect', lambda current=None: str(tmp_path / 'elected'))
    monkeypatch.setattr(launch, 'load_settings', lambda: {'launch_fallback_models': []})
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'otel_env', lambda st=None: {})
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda p: [])
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda p: [])
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: harnesses.descriptor())
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: 'C:/fake/claude.exe')
    return SimpleNamespace()


def opts(**kw):
    base = {'cfgdir': '', 'model': '', 'effort': '', 'perm': '', 'name': '', 'worktree': '',
            'agent': '', 'prompt': '', 'provider': '', 'provider_model': ''}
    base.update(kw)
    return base


def test_add_dir_value_starting_with_dash_is_refused(seams, tmp_path):
    o = opts(cfgdir=str(tmp_path / 'acct'), add_dirs=['--dangerously-skip-permissions'])
    with pytest.raises(RuntimeError):
        launch.build_launch_command('p-x', 'p-x', 'new', o)


def test_system_prompt_file_starting_with_dash_is_refused(seams, tmp_path):
    o = opts(cfgdir=str(tmp_path / 'acct'), system_prompt_file='--bypass')
    with pytest.raises(RuntimeError):
        launch.build_launch_command('p-x', 'p-x', 'new', o)


def test_quoted_long_flag_value_with_space_is_masked():
    from archeus.core.redact import redact
    for text, secret in [('docker login --password "x y" reg', 'x y'),
                         ('mytool --token "abc def" run', 'abc def'),
                         ('docker login -u a --password "hunter2"', 'hunter2'),
                         ("mytool --token 'abc def' run", 'abc def')]:
        out = redact(text)
        assert secret not in out, out
        assert '[redacted]' in out


def test_failed_token_write_reports_the_replace_error_not_the_cleanup(monkeypatch, tmp_path):
    import os
    from archeus.infra import discovery
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))

    def replace(src, dst):
        raise OSError('replace failed')

    def remove(path):
        raise PermissionError('locked')

    monkeypatch.setattr(os, 'replace', replace)
    monkeypatch.setattr(os, 'remove', remove)
    with pytest.raises(OSError, match='replace failed'):
        discovery.write_local_token('tok')
