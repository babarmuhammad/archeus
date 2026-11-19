"""R52 hunt O probes: hand-edited settings with the wrong JSON types reach the
harness registry, the launch picker and the GUI boot payload.

Each case asserts that a wrong-typed value is read as none instead of raising. Sandbox redirects the profile; settings are
plain dicts patched over the loaders.
"""

import pytest

from harness import Sandbox
from claude_sessions import config, gui, harnesses

def _settings(monkeypatch, tmp_path, **extra):
    Sandbox(monkeypatch, tmp_path)
    s = dict(config._DEFAULT_SETTINGS)
    s.update(extra)
    monkeypatch.setattr(config, 'load_settings', lambda: dict(s))
    monkeypatch.setattr(gui, 'load_settings', lambda: dict(s))
    return s


def test_r52_hunt_o_a_disabled_list_with_a_nested_item_is_read_as_no_id(monkeypatch, tmp_path):
    _settings(monkeypatch, tmp_path, harnesses_disabled=[['codex']])
    assert harnesses.disabled() == set()


def test_r52_hunt_o_b_a_provider_with_a_numeric_id_is_skipped_not_fatal(monkeypatch, tmp_path):
    _settings(monkeypatch, tmp_path, providers=[{'id': 5, 'name': 'odd'}, {'id': 'good', 'name': 'Good'}])
    keys = [r['key'] for r in harnesses.launch_targets() if r['kind'] == 'provider']
    assert keys == ['provider:good']


def test_r52_hunt_o_c_a_scalar_harnesses_disabled_does_not_fail_the_boot_payload(monkeypatch, tmp_path):
    _settings(monkeypatch, tmp_path, harnesses_disabled=5)
    assert gui.state_payload()['harnesses_disabled'] == []


def test_r52_hunt_o_c_a_list_as_the_world_does_not_fail_the_boot_payload(monkeypatch, tmp_path):
    _settings(monkeypatch, tmp_path, world=['cyber'])
    assert gui.state_payload()['world'] == ''
