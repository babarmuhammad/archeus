from types import SimpleNamespace

import pytest

from claude_sessions import config, harnesses, launch, omniroute, sessions


@pytest.fixture()
def seams(monkeypatch, tmp_path):
    s = SimpleNamespace(settings={'launch_fallback_models': [], 'launch_autocompact': ''},
                        acct=str(tmp_path / 'acct'))
    monkeypatch.setattr(config, 'provider_profile', lambda pid, st=None: None)
    monkeypatch.setattr(config, 'effective_perm', lambda perm, model='', routed='': perm)
    monkeypatch.setattr(config, 'otel_env', lambda st=None: {})
    monkeypatch.setattr(config, 'account_env', lambda cfgdir=None, harness=None: {})
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda p: [])
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda p: [])
    monkeypatch.setattr(launch, 'load_settings', lambda: s.settings)
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: harnesses.descriptor())
    return s


def _build(s, **kw):
    base = {'cfgdir': s.acct, 'model': '', 'effort': '', 'perm': '', 'name': '', 'worktree': '',
            'agent': '', 'prompt': '', 'provider': '', 'provider_model': ''}
    base.update(kw)
    return launch.build_launch_command('p-x', 'p-x', 'continue', base)


def test_option_shaped_fallback_model_is_refused(seams):
    seams.settings['launch_fallback_models'] = ['--output-format=json']
    with pytest.raises(RuntimeError):
        _build(seams)


def test_option_shaped_autocompact_is_refused(seams):
    seams.settings['launch_autocompact'] = '-x'
    with pytest.raises(RuntimeError):
        _build(seams)
