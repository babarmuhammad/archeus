"""fyq1661 rows (Qwen impl T-3504, T-3508, T-3509, T-3510), each pinned red on base.

T-3504 concise_hook: a lost rule in main() must leave a stderr trace; exit stays 0.
T-3508 models._pins: launch_fallback_models, headless_harness_model and provider
       failover_models are pinned too, not just the six keys.
T-3509 hooks.install_status_hook: a clobbered or deleted timeout on our entry is repaired.
T-3510 pi._dirs: a directory named exactly '--' is not a session directory.
"""

import json
import os
import subprocess
import sys

import pytest

from claude_sessions import config, hooks, models, pi

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_HOOK = os.path.join(_ROOT, 'claude_sessions', 'concise_hook.py')


# ── T-3504 ────────────────────────────────────────────────────────────

_WRAP_CODE = (
    'import runpy, sys\n'
    'import claude_sessions.hookrules as hookrules\n'
    '{poison}'
    'runpy.run_path(sys.argv[1], run_name="__main__")\n'
)


def _run_hook(poison):
    code = _WRAP_CODE.format(poison='hookrules.CONCISE = object()\n' if poison else '')
    return subprocess.run([sys.executable, '-c', code, _HOOK], cwd=_ROOT,
                          input=b'{}', capture_output=True, timeout=30)


def test_t3504_outer_guard_leaves_a_trace_when_main_dies():
    got = _run_hook(poison=True)
    assert got.returncode == 0
    assert got.stdout == b''
    assert b'concise_hook' in got.stderr, got.stderr


def test_t3504_healthy_run_prints_the_rule_and_stays_silent():
    from claude_sessions import hookrules
    got = _run_hook(poison=False)
    assert got.returncode == 0
    assert b'concise_hook' not in got.stderr
    assert json.loads(got.stdout.decode('utf-8')) == {'hookSpecificOutput': {
        'hookEventName': 'SessionStart', 'additionalContext': hookrules.CONCISE}}


# ── T-3508 ────────────────────────────────────────────────────────────

@pytest.fixture
def catalogue(monkeypatch, tmp_path):
    path = tmp_path / 'archeus-models.json'
    monkeypatch.setattr(models, '_cache_path', lambda: str(path))
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(models, '_token', lambda: '')
    return path


def _only_haiku(path, monkeypatch, settings):
    row = {'id': 'claude-haiku-4-5', 'family': 'haiku', 'created': '2026-01-01',
           'label': 'claude-haiku-4-5'}
    path.write_text(json.dumps({'models': [row], 'fetched': 0}), encoding='utf-8')
    monkeypatch.setattr(config, 'load_settings', lambda: settings)


def test_t3508_retired_fallback_model_is_pinned(catalogue, monkeypatch):
    _only_haiku(catalogue, monkeypatch,
                {'launch_fallback_models': ['claude-haiku-4-5', 'claude-opus-4-1']})
    assert models.retired_pins() == ['claude-opus-4-1']
    assert 'launch_fallback_models' in models.notices()[0]


def test_t3508_retired_headless_model_is_pinned(catalogue, monkeypatch):
    _only_haiku(catalogue, monkeypatch, {'headless_harness_model': 'claude-opus-4-1'})
    assert models.retired_pins() == ['claude-opus-4-1']
    assert 'headless_harness_model' in models.notices()[0]


def test_t3508_retired_failover_model_is_pinned_by_profile(catalogue, monkeypatch):
    _only_haiku(catalogue, monkeypatch, {'providers': [
        {'id': 'p1', 'name': 'free', 'failover_models': ['claude-opus-4-1']}]})
    assert models.retired_pins() == ['claude-opus-4-1']
    assert 'failover free[0]' in models.notices()[0]


def test_t3508_bare_string_fallback_is_one_model(catalogue, monkeypatch):
    _only_haiku(catalogue, monkeypatch, {'launch_fallback_models': 'claude-opus-4-1'})
    assert models.retired_pins() == ['claude-opus-4-1']


def test_t3508_junk_fallback_items_are_skipped_and_stripped(catalogue, monkeypatch):
    _only_haiku(catalogue, monkeypatch,
                {'launch_fallback_models': [42, None, {'m': 1}, '  claude-opus-4-1  ']})
    assert models.retired_pins() == ['claude-opus-4-1']
    assert '  claude' not in models.notices()[0]


def test_t3508_still_offered_model_is_not_pinned(catalogue, monkeypatch):
    _only_haiku(catalogue, monkeypatch, {'launch_fallback_models': ['claude-haiku-4-5']})
    assert models.retired_pins() == [] and models.notices() == []


def test_t3508_no_catalogue_means_unknown_not_retired(catalogue, monkeypatch):
    catalogue.write_text(json.dumps({'models': [], 'fetched': 0}), encoding='utf-8')
    monkeypatch.setattr(config, 'load_settings', lambda: {
        'launch_fallback_models': ['claude-opus-4-1'],
        'headless_harness_model': 'claude-opus-4-1',
        'providers': [{'id': 'p1', 'failover_models': ['claude-opus-4-1']}]})
    assert models.retired_pins() == [] and models.notices() == []


# ── T-3509 ────────────────────────────────────────────────────────────

@pytest.fixture
def settings_file(tmp_path, monkeypatch):
    sp = tmp_path / 'settings.json'
    monkeypatch.setattr(hooks, 'settings_path', str(sp))
    return sp


def _our_stop_hook(sp):
    d = json.loads(sp.read_text())
    return d['hooks']['Stop'][0]['hooks'][0]


def test_t3509_clobbered_timeout_is_repaired(settings_file):
    assert hooks.install_status_hook()
    d = json.loads(settings_file.read_text())
    d['hooks']['Stop'][0]['hooks'][0]['timeout'] = 1
    settings_file.write_text(json.dumps(d))
    assert hooks.install_status_hook()
    h = _our_stop_hook(settings_file)
    assert h['timeout'] == 5 and type(h['timeout']) is int


def test_t3509_deleted_timeout_is_repaired(settings_file):
    assert hooks.install_status_hook()
    d = json.loads(settings_file.read_text())
    del d['hooks']['Stop'][0]['hooks'][0]['timeout']
    settings_file.write_text(json.dumps(d))
    assert hooks.install_status_hook()
    assert _our_stop_hook(settings_file)['timeout'] == 5


def test_t3509_former_install_without_timeout_gets_timeout_5(settings_file):
    # Q393 (owner): the probe carries timeout 5; this pin changed with it.
    settings_file.write_text(json.dumps({'hooks': {'Stop': [{'hooks': [
        {'type': 'command', 'command': hooks._status_hook_command()}]}]}}))
    assert hooks.install_status_hook()
    assert _our_stop_hook(settings_file) == {
        'type': 'command', 'command': hooks._status_hook_command(), 'timeout': 5}


# ── T-3510 ────────────────────────────────────────────────────────────

def test_t3510_bare_wrap_directory_is_not_a_session_dir(tmp_path):
    root = tmp_path / 'sessions'
    for name in ('--', '-----', '--a-b--'):
        (root / name).mkdir(parents=True)
    got = {os.path.basename(p) for p in pi._dirs(str(tmp_path))}
    assert got == {'-----', '--a-b--'}
