"""R52 hunt O probes: hand-edited settings with the wrong JSON types reach the
harness registry, the launch picker and the GUI boot payload.

Every case is a strict xfail: it asserts the behaviour the code should have, and
the reason names what it does today. Sandbox redirects the profile; settings are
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


@pytest.mark.xfail(strict=True, reason="_name_list passes a list through unfiltered, so one "
                   "nested item makes disabled() build a set from an unhashable value and raise "
                   "TypeError; instances() and launch_targets() raise the same way")
def test_r52_hunt_o_a_disabled_list_with_a_nested_item_is_read_as_no_id(monkeypatch, tmp_path):
    _settings(monkeypatch, tmp_path, harnesses_disabled=[['codex']])
    assert harnesses.disabled() == set()


@pytest.mark.xfail(strict=True, reason="launch_targets concatenates 'provider:' + the raw id, so a "
                   "profile whose id is a number raises TypeError and the whole picker is lost")
def test_r52_hunt_o_b_a_provider_with_a_numeric_id_is_skipped_not_fatal(monkeypatch, tmp_path):
    _settings(monkeypatch, tmp_path, providers=[{'id': 5, 'name': 'odd'}, {'id': 'good', 'name': 'Good'}])
    keys = [r['key'] for r in harnesses.launch_targets() if r['kind'] == 'provider']
    assert keys == ['provider:good']


@pytest.mark.xfail(strict=True, reason="state_payload calls list() on the raw harnesses_disabled "
                   "value, so a bare number or boolean from a hand-edited settings file raises "
                   "TypeError and the GUI boot payload fails")
def test_r52_hunt_o_c_a_scalar_harnesses_disabled_does_not_fail_the_boot_payload(monkeypatch, tmp_path):
    _settings(monkeypatch, tmp_path, harnesses_disabled=5)
    assert gui.state_payload()['harnesses_disabled'] == []


@pytest.mark.xfail(strict=True, reason="state_payload tests the raw world value for membership in "
                   "themes.WORLDS, so a list or dict there raises TypeError: unhashable type")
def test_r52_hunt_o_c_a_list_as_the_world_does_not_fail_the_boot_payload(monkeypatch, tmp_path):
    _settings(monkeypatch, tmp_path, world=['cyber'])
    assert gui.state_payload()['world'] == ''
