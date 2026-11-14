"""Uncovered branches of claude_sessions/harnesses.py: exe() resolution order (723-750),
launch_targets() provider rows (613-634), managed_dir_names() (679-689), auth_state()
delegation (650-668), homes() dedupe (530-549), is_inference() verb position (819-837).
Every home, settings read and binary lookup is faked; nothing touches the real profile
or spawns a process.
"""
import os

import pytest

from claude_sessions import codex as _codex
from claude_sessions import config as _c
from claude_sessions import harnesses as h
from claude_sessions import proc as _proc


@pytest.fixture(autouse=True)
def _sandbox(tmp_path, monkeypatch):
    profile = tmp_path / 'profile'
    profile.mkdir()
    monkeypatch.setattr(_c, '_USERPROFILE', str(profile))
    monkeypatch.setattr(_c, 'load_settings', lambda: {})
    monkeypatch.setattr(_proc, 'which', lambda name: None)
    monkeypatch.setattr(h, '_homes', lambda: [])
    return profile


def test_exe_settings_override_wins_when_the_file_exists(tmp_path, monkeypatch):
    fake = tmp_path / 'custom' / 'codex.exe'
    fake.parent.mkdir()
    fake.write_bytes(b'')
    monkeypatch.setattr(_c, 'load_settings', lambda: {'codex_exe': str(fake)})
    assert h.exe('codex') == str(fake)


def test_exe_missing_override_falls_through_to_install_glob(_sandbox, monkeypatch):
    install = _sandbox / '.local' / 'bin' / 'codex.exe'
    install.parent.mkdir(parents=True)
    install.write_bytes(b'')
    monkeypatch.setattr(_c, 'load_settings', lambda: {'codex_exe': str(_sandbox / 'gone.exe')})
    assert h.exe('codex') == os.path.normpath(str(install))


def test_exe_path_lookup_tries_exe_names_in_declared_order(monkeypatch):
    asked = []

    def which(name):
        asked.append(name)
        return '/usr/bin/pi' if name == 'pi' else None

    monkeypatch.setattr(_proc, 'which', which)
    assert h.exe('pi') == '/usr/bin/pi'
    assert asked == ['pi.cmd', 'pi.exe', 'pi']


def test_launch_targets_unnamed_provider_is_labelled_and_idless_one_dropped(monkeypatch):
    monkeypatch.setattr(h, 'exe', lambda hid=None: None)
    monkeypatch.setattr(_c, 'load_settings', lambda: {'providers': [
        {'id': '', 'name': 'no id'},
        {'id': 'p1', 'name': ''},
    ]})
    rows = {r['key']: r for r in h.launch_targets()}
    assert list(rows) == ['claude', 'provider:p1']
    assert rows['provider:p1']['label'] == '(unnamed)'
    assert rows['provider:p1']['provider'] == 'p1'


def test_launch_targets_disabled_provider_leaves_the_picker(monkeypatch):
    monkeypatch.setattr(h, 'exe', lambda hid=None: None)
    monkeypatch.setattr(_c, 'load_settings', lambda: {
        'providers': [{'id': 'p1', 'name': 'A'}, {'id': 'p2', 'name': 'B'}],
        'providers_disabled': ['p1'],
    })
    assert [r['key'] for r in h.launch_targets()] == ['claude', 'provider:p2']


def test_managed_dir_names_are_each_harness_project_root_plus_workdir():
    assert h.managed_dir_names() == {'.claude', '.agents', _c.WORKDIR}
    assert _c.WORKDIR == '.archeus'


def test_auth_state_codex_is_answered_by_codex_for_the_resolved_home(tmp_path, monkeypatch):
    home = tmp_path / 'codex-home'
    monkeypatch.setattr(h, '_homes', lambda: [('codex', str(home))])
    seen = []
    monkeypatch.setattr(_codex, 'auth_state', lambda d: seen.append(d) or 'ok')
    assert h.auth_state(str(home)) == 'ok'
    assert seen == [str(home)]


def test_homes_extra_equal_to_built_in_home_is_deduped_by_resolved_path(_sandbox, monkeypatch):
    builtin = _sandbox / '.codex'
    work = _sandbox / 'work-codex'
    monkeypatch.setattr(_c, 'load_settings', lambda: {'homes': {'codex': [
        {'name': 'Dup', 'dir': str(builtin) + os.sep},
        {'name': 'Work', 'dir': str(work)},
    ]}})
    assert h.homes('codex') == [('Codex', str(builtin)), ('Work', str(work))]


@pytest.mark.parametrize('verb', ['exec', 'e', 'review'])
def test_codex_headless_verbs_are_inference_including_alias_and_review(verb):
    assert h.is_inference(['codex.exe', verb, 'go'])


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/harnesses.py:837 is_inference reads the '
                          'Codex verb only from rest[0], so global flags before the subcommand '
                          '(codex -m MODEL exec ...) answer False; the Claude flag branch at '
                          ':835 scans every argument. Latent: no archeus caller builds that argv today.')
def test_codex_global_flag_before_exec_is_still_inference():
    assert h.is_inference(['codex.exe', '-m', 'gpt-5.5', 'exec', 'go'])
