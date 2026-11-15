"""Gap probes for claude_sessions/config.py (card T-2119, phase P20), part b.

Every root sits under tmp_path; HOME, USERPROFILE and CLAUDE_CONFIG_DIR are
monkeypatched there, and config.settings_file / config.config_dir are pointed
at the temp home. No subprocess, no network, no real account directory.

Strict xfails are real defects. Each failing call is caught by _outcome() and
asserted on its own line, so --runxfail shows the defect at the assert.

Strict xfails (defect, FIXED = no):
  X1 config.py:1425  otel_env calls .strip() on a non-string otel_endpoint -> AttributeError
  X2 config.py:1502  provider_env int(port) on a hand-edited 'abc' port -> ValueError
  X3 config.py:1502  provider_env writes a negative failover port into ANTHROPIC_BASE_URL
  X4 config.py:728   hidden_projects({}) reads the global settings file instead of {}
  X5 config.py:728   hidden_projects() -> AttributeError on non-dict project_defaults
  X6 config.py:717   launch_defaults() -> AttributeError on non-dict project_defaults
  X7 config.py:696-699 launch_defaults returns a non-string permission to the argv builder
  X8 config.py:1024  find_editor -> TypeError when the editor setting is a list

Passing pins (FIXED/pass = yes):
  P1  config.py:428  load_settings reads a UTF-8 BOM file
  P2  config.py:428  load_settings: corrupt JSON -> defaults
  P3  config.py:428  load_settings: non-dict top-level JSON -> defaults
  P4  config.py:428  unknown keys survive a load/save round trip
  P5  config.py:860  save_settings writes with mode 0600
  P6  config.py:860  save_settings refuses to overwrite an unreadable settings path
  P7  config.py:791  write_atomic: failed replace keeps the old file, no temp left
  P8  config.py:791  write_atomic: PermissionError budget exhausted -> False, no temp left
  P9  config.py:791  write_atomic: non-string text -> False, old file kept, no temp left
  P10 config.py:758  write_atomic seeds the .archeus .gitignore marker
  P11 config.py:885  env CLAUDE_CONFIG_DIR beats the saved setting; blank env is ignored
  P12 config.py:985  resolve_config_dir expands ~ and None means the active dir
  P13 config.py:920  named_dirs dedupes by resolved path and drops junk entries
  P14 config.py:961  account_env points one account and drops ANTHROPIC_API_KEY
  P15 config.py:1472 provider_env: key only under ANTHROPIC_AUTH_TOKEN, empty values dropped
  P16 config.py:1502 provider_env uses a valid failover port
  P17 config.py:674  gateway_port_of rejects bool / out-of-range ports
  P18 config.py:660  _stored_port rejects inf, nan and non-numeric values
  P19 paths.py:16    encode_component maps dots, spaces and non-ASCII to '-'
  P20 config.py:681  effective_perm drops 'auto' only when routed or unsupported
"""

import json
import os

import pytest

from claude_sessions import config, paths

#: a fake key assembled at runtime so no secret-shaped literal sits on disk
FAKE = 'sk-' + 'ant-' + 'x' * 20


def _outcome(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        return exc


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / 'home'
    (h / '.claude').mkdir(parents=True)
    monkeypatch.setenv('HOME', str(h))
    monkeypatch.setenv('USERPROFILE', str(h))
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    monkeypatch.setattr(config, '_USERPROFILE', str(h))
    monkeypatch.setattr(config, 'settings_file', str(h / '.claude' / 'archeus.json'))
    monkeypatch.setattr(config, 'config_dir', str(h / '.claude'))
    return h


def _write_settings(home, obj):
    p = home / '.claude' / 'archeus.json'
    p.write_text(json.dumps(obj), encoding='utf-8')
    return p


# ── defects (strict xfail) ───────────────────────────────────

@pytest.mark.xfail(strict=True, reason='claude_sessions/config.py:1425 otel_env calls .strip() on a '
                   'hand-edited non-string otel_endpoint, so AttributeError reaches the caller')
def test_otel_env_survives_a_non_string_endpoint(home):
    out = _outcome(config.otel_env, {'otel_enabled': True, 'otel_endpoint': 5})
    assert not isinstance(out, Exception), repr(out)
    assert out == {}


@pytest.mark.xfail(strict=True, reason='claude_sessions/config.py:1502 provider_env int()s a '
                   'hand-edited port with no guard; provider_env claims to be pure and not raising')
def test_provider_env_survives_a_non_numeric_failover_port(home):
    prof = {'model': 'm', 'base_url': 'https://p.invalid/v1', 'api_key': FAKE,
            'failover_models': ['m2'], 'port': 'abc'}
    out = _outcome(config.provider_env, prof)
    assert not isinstance(out, Exception), repr(out)


@pytest.mark.xfail(strict=True, reason='claude_sessions/config.py:1502 provider_env takes a negative '
                   'stored port as-is; gateway_port_of at config.py:674 rejects the same range')
def test_provider_env_failover_url_has_a_valid_port(home):
    prof = {'model': 'm', 'base_url': 'https://p.invalid/v1', 'api_key': FAKE,
            'failover_models': ['m2'], 'port': -5}
    out = _outcome(config.provider_env, prof)
    assert not isinstance(out, Exception), repr(out)
    port = int(out['ANTHROPIC_BASE_URL'].rsplit(':', 1)[1])
    assert 1 <= port <= 65535, out['ANTHROPIC_BASE_URL']


@pytest.mark.xfail(strict=True, reason='claude_sessions/config.py:728 hidden_projects(s) uses '
                   '`s or load_settings()`, so an explicit empty dict reads the global file')
def test_hidden_projects_empty_dict_does_not_read_the_disk(home):
    _write_settings(home, {'project_defaults': {'enc1': {'hidden': True}}})
    assert config.hidden_projects({}) == set()


@pytest.mark.xfail(strict=True, reason='claude_sessions/config.py:728 hidden_projects() calls .items() on '
                   'a hand-edited non-dict project_defaults list')
def test_hidden_projects_survives_a_non_dict_project_defaults(home):
    _write_settings(home, {'project_defaults': [1]})
    out = _outcome(config.hidden_projects)
    assert not isinstance(out, Exception), repr(out)


@pytest.mark.xfail(strict=True, reason='claude_sessions/config.py:717 launch_defaults calls .get() on a '
                   'hand-edited non-dict project_defaults list')
def test_launch_defaults_survives_a_non_dict_project_defaults(home):
    _write_settings(home, {'project_defaults': [1]})
    out = _outcome(config.launch_defaults, 'enc1')
    assert not isinstance(out, Exception), repr(out)


@pytest.mark.xfail(strict=True, reason='claude_sessions/config.py:696-699 effective_perm passes a '
                   'non-string default_permission through, and launch_defaults returns it to argv')
def test_launch_defaults_permission_is_a_string(home):
    _write_settings(home, {'default_permission': 5})
    out = _outcome(config.launch_defaults, '')
    assert not isinstance(out, Exception), repr(out)
    assert isinstance(out[1], str), repr(out[1])


@pytest.mark.xfail(strict=True, reason='claude_sessions/config.py:1024 find_editor passes a non-string '
                   'editor setting to os.path.exists, which raises TypeError')
def test_find_editor_survives_a_non_string_override(home):
    _write_settings(home, {'editor': ['x']})
    out = _outcome(config.find_editor)
    assert not isinstance(out, Exception), repr(out)
    assert out is None or isinstance(out, str)


# ── passing pins ─────────────────────────────────────────────

def test_load_settings_reads_a_utf8_bom_file(home):
    p = home / '.claude' / 'archeus.json'
    p.write_bytes(b'\xef\xbb\xbf' + json.dumps({'default_model': 'claude-sonnet-4-6'}).encode('utf-8'))
    assert config.load_settings()['default_model'] == 'claude-sonnet-4-6'


def test_load_settings_corrupt_json_gives_defaults(home):
    p = home / '.claude' / 'archeus.json'
    p.write_text('{"default_model": ', encoding='utf-8')
    s = config.load_settings()
    assert s['default_model'] == config._norm_model(config._DEFAULT_SETTINGS['default_model'])


def test_load_settings_non_dict_json_gives_defaults(home):
    p = home / '.claude' / 'archeus.json'
    p.write_text('[1, 2]', encoding='utf-8')
    s = config.load_settings()
    assert s['default_model'] == config._norm_model(config._DEFAULT_SETTINGS['default_model'])


def test_unknown_settings_keys_survive_a_round_trip(home):
    p = _write_settings(home, {'future_knob': {'a': 1}})
    assert config.save_settings(config.load_settings()) is True
    assert json.loads(p.read_text(encoding='utf-8'))['future_knob'] == {'a': 1}


def test_save_settings_writes_with_owner_only_mode(home, monkeypatch):
    seen = {}

    def fake(path, obj, indent=2, mode=None):
        seen['mode'] = mode
        return True

    monkeypatch.setattr(config, 'write_json_atomic', fake)
    assert config.save_settings({'default_model': ''}) is True
    assert seen['mode'] == 0o600


def test_save_settings_refuses_to_overwrite_an_unreadable_path(home):
    p = home / '.claude' / 'archeus.json'
    p.mkdir()
    config.load_settings()          # OSError on open marks the path unreadable
    assert config.save_settings({'default_model': 'x'}) is False
    assert p.is_dir()


def test_write_atomic_failed_replace_keeps_old_file_and_leaves_no_temp(tmp_path, monkeypatch):
    target = tmp_path / 'CLAUDE.md'
    target.write_text('old', encoding='utf-8')

    def boom(src, dst):
        raise OSError('disk full')

    monkeypatch.setattr(os, 'replace', boom)
    assert config.write_atomic(str(target), 'new') is False
    assert target.read_text(encoding='utf-8') == 'old'
    assert [p.name for p in tmp_path.iterdir()] == ['CLAUDE.md']


def test_write_atomic_permission_budget_exhausted_gives_false_and_no_temp(tmp_path, monkeypatch):
    target = tmp_path / 'settings.json'
    target.write_text('old', encoding='utf-8')

    def locked(src, dst):
        raise PermissionError('reader holds the target')

    monkeypatch.setattr(os, 'replace', locked)
    monkeypatch.setattr(config, '_REPLACE_BUDGET', 0.02)
    assert config.write_atomic(str(target), 'new') is False
    assert target.read_text(encoding='utf-8') == 'old'
    assert [p.name for p in tmp_path.iterdir()] == ['settings.json']


def test_write_atomic_non_string_text_keeps_old_file(tmp_path):
    target = tmp_path / 'settings.json'
    target.write_text('old', encoding='utf-8')
    assert config.write_atomic(str(target), 123) is False
    assert target.read_text(encoding='utf-8') == 'old'
    assert [p.name for p in tmp_path.iterdir()] == ['settings.json']


def test_write_atomic_seeds_gitignore_in_an_archeus_workdir(tmp_path):
    d = tmp_path / 'proj' / '.archeus'
    assert config.write_atomic(str(d / 'injected-context.md'), 'x') is True
    lines = (d / '.gitignore').read_text(encoding='ascii').splitlines()
    assert lines[-1] == '*'


def test_env_config_dir_beats_saved_setting_and_blank_env_is_ignored(home, monkeypatch, tmp_path):
    _write_settings(home, {'claude_config_dir': str(tmp_path / 'saved')})
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'env acct'))
    assert config.get_config_dir() == str(tmp_path / 'env acct')
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', '   ')
    assert config.get_config_dir() == str(tmp_path / 'saved')


def test_resolve_config_dir_expands_tilde_and_none_means_active(home):
    assert os.path.normpath(config.resolve_config_dir('~/acct')) == \
        os.path.normpath(os.path.join(str(home), 'acct'))
    assert config.resolve_config_dir(None) == config.config_dir


def test_named_dirs_dedupes_by_resolved_path_and_drops_junk(tmp_path):
    dflt = str(tmp_path / 'home' / '.claude')
    a = str(tmp_path / 'a')
    out = config.named_dirs('default', dflt, [
        {'dir': a},
        {'name': 'dup', 'dir': a},
        {'dir': ''},
        'junk',
        {'name': 5, 'dir': str(tmp_path / 'b')},
    ])
    assert out == [('default', dflt), (a, a)]


def test_account_env_points_one_account_and_drops_the_api_key(home, monkeypatch, tmp_path):
    monkeypatch.setenv('ANTHROPIC_API_KEY', FAKE)
    acct = str(tmp_path / 'acct')
    env = config.account_env(acct)
    assert env['CLAUDE_CONFIG_DIR'] == acct
    assert 'ANTHROPIC_API_KEY' not in env
    assert os.environ['ANTHROPIC_API_KEY'] == FAKE


def test_provider_env_key_only_under_auth_token_and_empty_values_dropped(home):
    prof = {'model': 'm', 'base_url': 'https://p.invalid/v1', 'api_key': FAKE}
    env = config.provider_env(prof)
    assert env == {
        'ANTHROPIC_BASE_URL': 'https://p.invalid/v1',
        'ANTHROPIC_AUTH_TOKEN': FAKE,
        'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
        'CLAUDE_CODE_DISABLE_ADAPTIVE_THINKING': '1',
    }
    assert [k for k, v in env.items() if FAKE in v] == ['ANTHROPIC_AUTH_TOKEN']
    assert 'ANTHROPIC_AUTH_TOKEN' not in config.provider_env({**prof, 'api_key': ''})
    assert config.provider_env(None) == {}


def test_provider_env_failover_uses_a_valid_stored_port(home):
    prof = {'model': 'm', 'base_url': 'https://p.invalid/v1', 'api_key': FAKE,
            'failover_models': ['m2'], 'port': 20131}
    assert config.provider_env(prof)['ANTHROPIC_BASE_URL'] == 'http://127.0.0.1:20131'


def test_gateway_port_of_rejects_bool_and_out_of_range(home):
    base = config.PROFILE_PORT_BASE
    assert config.gateway_port_of({'port': True}) == base + 1
    assert config.gateway_port_of({'port': 70000}) == base + 1
    assert config.gateway_port_of({'port': 20131}) == 20132
    assert config.gateway_port_of({'port': '20131'}) == 20132


def test_stored_port_rejects_inf_nan_and_text(home):
    assert config._stored_port(json.loads('1e400')) is None
    assert config._stored_port(json.loads('NaN')) is None
    assert config._stored_port('abc') is None
    assert config._stored_port('20130') == 20130


def test_encode_component_maps_dots_spaces_and_non_ascii_to_dashes():
    assert paths.encode_component('C:\\my.proj \u00e9') == 'C--my-proj--'


def test_effective_perm_drops_auto_only_when_routed_or_unsupported():
    assert config.effective_perm('auto', 'claude-sonnet-4-6') == 'auto'
    assert config.effective_perm('auto', 'claude-sonnet-4-6', routed='https://p') == ''
    assert config.effective_perm('auto', 'claude-haiku-4-5') == ''
    assert config.effective_perm('plan', 'claude-haiku-4-5', routed='x') == 'plan'
