"""T-1762 — round-29 gap probes for claude_sessions/config.py (settings load and save,
atomic writes, config dir resolution, provider profile port allocation).

Probes, source at worktree HEAD (pv20-fxk7):
 1. config.py:437 + jsonstore.py:39-40  an unreadable settings file reads as the
    defaults, is not moved and not quarantined (premise, passes)
 2. config.py:437, 835-843  fixed (was a strict xfail): saving the defaults that an unreadable
    read produced overwrites the user's settings file
 3. config.py:447 (_norm_model 419-423)  fixed (was a strict xfail): a non-string default_model
    makes load_settings raise, though it is documented as never raising
 4. config.py:452  fixed (was a strict xfail): a non-string project_defaults model raises in load
 5. config.py:864-866, 870  fixed (was a strict xfail): a non-string claude_config_dir raises from
    get_config_dir, which runs at import (config.py:870), so the module will not import
 6. config.py:896, 922  fixed (was a strict xfail): an accounts value that is not a list raises
    from all_config_dirs; provider_profiles (612-613) guards the same kind of value
 7. config.py:648  fixed (was a strict xfail): one profile with a non-numeric port makes every new
    profile allocation raise
 8. config.py:648  a numeric-string port is allocated around (boundary, passes)
 9. config.py:740-745, 773-830  write_json_atomic under a regular file returns False,
    leaves that file alone and leaves no temp file (passes)

Closest existing tests, not repeated here: tests/test_gaps6_claude_sessions_jsonstore.py
(an unreadable file moves nothing, at jsonstore level), tests/test_gaps6_claude_sessions_config_a.py
(provider containers and port allocation with int and None ports),
tests/test_gaps6_claude_sessions_config_b.py (get_config_dir whitespace and override,
save_settings 0600 and refused replace), tests/test_encoding_and_atomicity.py (a failed
write keeps the original).

Fakes only: every path is under tmp_path, settings_file is pointed at a tmp file,
builtins.open is wrapped for the one path under test. No subprocess, no network.
"""

import builtins
import errno
import json
import os

from claude_sessions import config


def _settings(monkeypatch, tmp_path, body):
    f = tmp_path / 'archeus.json'
    f.write_text(json.dumps(body), encoding='utf-8')
    monkeypatch.setattr(config, 'settings_file', str(f))
    return f


def _deny_reads_of(monkeypatch, path):
    real_open = builtins.open

    def deny(file, *a, **k):
        if os.fspath(file) == str(path):
            raise PermissionError(errno.EACCES, 'synthetic lock', str(path))
        return real_open(file, *a, **k)
    monkeypatch.setattr(builtins, 'open', deny)
    return real_open


def test_unreadable_settings_read_gives_defaults_and_moves_nothing(tmp_path, monkeypatch):
    f = _settings(monkeypatch, tmp_path, {'editor': 'kept-editor'})
    real_open = _deny_reads_of(monkeypatch, f)
    try:
        s = config.load_settings()
    finally:
        monkeypatch.setattr(builtins, 'open', real_open)
    assert s['editor'] != 'kept-editor'
    assert json.loads(f.read_text(encoding='utf-8')) == {'editor': 'kept-editor'}
    assert not list(tmp_path.glob('*.corrupt-*'))


def test_saving_after_an_unreadable_read_keeps_the_user_settings(tmp_path, monkeypatch):
    f = _settings(monkeypatch, tmp_path, {'editor': 'kept-editor'})
    real_open = _deny_reads_of(monkeypatch, f)
    try:
        s = config.load_settings()
    finally:
        monkeypatch.setattr(builtins, 'open', real_open)
    config.save_settings(s)
    assert json.loads(f.read_text(encoding='utf-8')).get('editor') == 'kept-editor'


def test_load_settings_survives_a_numeric_default_model(tmp_path, monkeypatch):
    _settings(monkeypatch, tmp_path, {'default_model': 5})
    assert isinstance(config.load_settings(), dict)


def test_load_settings_survives_a_numeric_project_model(tmp_path, monkeypatch):
    _settings(monkeypatch, tmp_path, {'project_defaults': {'C--proj': {'model': 5}}})
    assert isinstance(config.load_settings(), dict)


def test_get_config_dir_survives_a_numeric_override(tmp_path, monkeypatch):
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    _settings(monkeypatch, tmp_path, {'claude_config_dir': 5})
    assert isinstance(config.get_config_dir(), str)


def test_all_config_dirs_survives_a_non_list_accounts_value(tmp_path, monkeypatch):
    _settings(monkeypatch, tmp_path, {'accounts': 5})
    assert [name for name, _ in config.all_config_dirs()][0] == 'default'


def test_free_profile_port_survives_a_non_numeric_stored_port():
    port = config.free_profile_port({'providers': [{'id': 'a', 'port': 'abc'}]})
    assert isinstance(port, int)


def test_free_profile_port_steps_around_a_numeric_string_port():
    base = config.PROFILE_PORT_BASE
    assert config.free_profile_port({'providers': [{'id': 'a', 'port': str(base)}]}) == base + 2


def test_write_json_atomic_under_a_regular_file_fails_clean(tmp_path):
    blocker = tmp_path / 'blocker'
    blocker.write_text('x', encoding='utf-8')
    assert config.write_json_atomic(str(blocker / 'archeus.json'), {'a': 1}) is False
    assert blocker.read_text(encoding='utf-8') == 'x'
    assert [p.name for p in tmp_path.iterdir()] == ['blocker']
