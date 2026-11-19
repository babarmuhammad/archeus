"""R52 hunt S: terminal UI probes for claude_sessions (ui, sessions, settings).

Each test is a strict xfail for one defect from the second TUI hunt. Settings
files and project folders live in the Sandbox tmp tree; nothing reads a real
profile.
"""

import json
from pathlib import Path

import pytest

from harness import ENTER, ESC, Sandbox, run_flow, typed
from claude_sessions import config, sessions, ui

BOM = b'\xef\xbb\xbf'


def _write_settings(sb, **kw):
    s = dict(config._DEFAULT_SETTINGS)
    s.update(kw)
    sb.settings.write_text(json.dumps(s), encoding='utf-8')


@pytest.mark.xfail(strict=True, reason="settings screen crashes: config.models() calls .strip() on a non-string extract_model")
def test_settings_screen_opens_with_a_numeric_economy_model(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _write_settings(sb, extract_model=5)
    run_flow(monkeypatch, ESC, ui.settings_menu)


@pytest.mark.xfail(strict=True, reason="launch screen crashes: config.models() calls .strip() on a non-string subagent model from defaults")
def test_launch_screen_opens_with_a_listed_subagent_model(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    run_flow(monkeypatch, ESC, ui.launch_options_menu, 'proj',
             defaults={'subagent_model': ['claude-x']})


@pytest.mark.xfail(strict=True, reason="text_input does list(default): a null headless_harness_model raises TypeError when its settings row opens")
def test_settings_headless_model_row_opens_on_a_null_value(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _write_settings(sb, headless_harness_model=None)
    picks = iter(['headless_harness_model', 'back'])
    monkeypatch.setattr(ui, 'menu', lambda *a, **k: next(picks))
    run_flow(monkeypatch, [ESC], ui.settings_menu)


@pytest.mark.xfail(strict=True, reason="paths_menu reads extra-paths.txt as UTF-8, gets [] from a cp1252 line, and its add then overwrites the file")
def test_paths_menu_add_keeps_a_line_it_could_not_read(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _actual, _enc, folder, _sids = sb.add_project()
    target = Path(folder) / 'extra-paths.txt'
    raw = b'C:\\caf\xe9\\tools\n'
    target.write_bytes(raw)
    run_flow(monkeypatch, ENTER + typed('C:\\new') + ENTER + ESC,
             ui.paths_menu, folder, 'proj')
    assert raw in target.read_bytes()


@pytest.mark.xfail(strict=True, reason="read_extra_paths opens extra-paths.txt as plain UTF-8, so a BOM stays on the first path and isdir() drops it")
def test_extra_paths_keeps_the_first_line_of_a_bom_file(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _actual, _enc, folder, _sids = sb.add_project()
    tools = tmp_path / 'tools'
    tools.mkdir()
    (Path(folder) / 'extra-paths.txt').write_bytes(BOM + str(tools).encode('utf-8') + b'\n')
    assert sessions.read_extra_paths(folder) == [str(tools)]


@pytest.mark.xfail(strict=True, reason="load_add_dirs opens add-dirs.txt as plain UTF-8, so the first --add-dir entry starts with U+FEFF")
def test_add_dirs_keeps_the_first_line_of_a_bom_file(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _actual, _enc, folder, _sids = sb.add_project()
    tools = tmp_path / 'tools'
    tools.mkdir()
    (Path(folder) / 'add-dirs.txt').write_bytes(BOM + str(tools).encode('utf-8') + b'\n')
    assert sessions.load_add_dirs(folder) == [str(tools)]


@pytest.mark.xfail(strict=True, reason="the Windows key decoder returns None for Ctrl+C (b'\\x03'), so Ctrl+C is dropped and the next key is read")
def test_ctrl_c_on_a_menu_is_not_dropped(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    result, _cap, _exhausted = run_flow(monkeypatch, [b'\x03'] + ENTER,
                                        ui.menu, [('one', 'ONE')], 'PROBE')
    assert result is None
