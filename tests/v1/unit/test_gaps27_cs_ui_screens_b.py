"""T-2069: round-2 probes for the settings, account, theme, path and title screens of
`claude_sessions/ui.py` (gaps27 cs ui screens B), worktree pv20-fyi2.

Covered: settings_menu rows and writers (CLAUDE_CONFIG_DIR, budget cap, UI mode,
updates, editor and claude.exe paths), _budget_label, _update_label, _theme_picker,
_failover_menu, _automode_menu labels, paths_menu and the header titles they draw.

Not repeated here (already pinned): tests/test_gaps15_ui_a.py (paths_menu),
tests/test_gaps16_ui_a.py (automode menu and labels), tests/test_gaps25_ui_a.py
(wide-path row fit), tests/test_tui_widgets.py (theme picker navigation and ESC),
tests/v1/unit/test_gaps27_cs_accounts_rotate_b.py (account switch and unknown keys),
tests/v1/unit/test_gaps27_cs_ui_widgets_a.py (menu, confirm, text input, pager),
tests/v1/unit/test_gaps27_cs_session_menu_ui_b.py (path completions).

Each strict xfail names its source line. Seams: term.kbhit and term.key_event are
replaced by a scripted key list (as in the widget probes), the settings menu and
text prompts are scripted where the screen itself is not under test, flash is
recorded, and the model roster and editor/claude.exe lookups are stubbed. Every
settings path and every account dir lives under tmp_path; USERPROFILE, HOME and
CLAUDE_CONFIG_DIR are pointed at tmp_path. Nothing opens a terminal, spawns a
process or touches the network.
"""

import json
import math
import os
import re
import shutil
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import render, term, ui


class _ScriptEnd(Exception):
    pass


class _Keys:
    def __init__(self):
        self.events = []
        self.frames = []
        self.size = os.terminal_size((80, 24))

    def feed(self, *evs):
        self.events.extend(evs)

    def key_event(self):
        if not self.events:
            raise _ScriptEnd('key script exhausted')
        return self.events.pop(0)

    def sleep(self, secs):
        if secs > 0 and not self.events:
            raise _ScriptEnd('widget loop idles with the key script spent')


@pytest.fixture
def keys(monkeypatch, tmp_path):
    k = _Keys()
    monkeypatch.setattr(term, 'kbhit', lambda: bool(k.events))
    monkeypatch.setattr(term, 'key_event', k.key_event)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, '_size_changed', lambda: False)
    monkeypatch.setattr(ui, '_pushback', [])
    monkeypatch.setattr(time, 'sleep', k.sleep)
    monkeypatch.setattr(shutil, 'get_terminal_size', lambda *a, **kw: k.size)
    monkeypatch.setattr(render, 'render_frame', k.frames.append)
    monkeypatch.setattr(render, 'invalidate', lambda: None)
    monkeypatch.chdir(tmp_path)
    yield k
    _c.apply_theme('default')


@pytest.fixture
def home(monkeypatch, tmp_path, keys):
    """A throwaway account home: settings file, default ~/.claude and cwd all under tmp_path."""
    root = tmp_path / 'home'
    root.mkdir()
    monkeypatch.setenv('USERPROFILE', str(root))
    monkeypatch.setenv('HOME', str(root))
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    monkeypatch.setattr(_c, '_USERPROFILE', str(root))
    monkeypatch.setattr(_c, 'settings_file', str(root / '.claude' / 'archeus.json'))
    monkeypatch.setattr(ui, 'find_editor', lambda: None)
    monkeypatch.setattr(ui, 'get_claude_exe', lambda: None)
    monkeypatch.setattr(_c, 'models', lambda *a: (['claude-test-model'], ['Test model']))
    return root


@pytest.fixture
def flashes(monkeypatch):
    calls = []
    monkeypatch.setattr(ui, 'flash', lambda msg, ok=True, secs=0.8: calls.append((msg, ok)))
    return calls


def _seed(home, data):
    cfg = home / '.claude' / 'archeus.json'
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(data), encoding='utf-8')
    return cfg


def _script_menu(monkeypatch, *answers):
    seq = list(answers)

    def fake(items, title, *a, **k):
        if not seq:
            raise AssertionError(f'menu shown with no answer left: {title!r}')
        return seq.pop(0)

    monkeypatch.setattr(ui, 'menu', fake)


def _script_text(monkeypatch, *values):
    seq = list(values)
    monkeypatch.setattr(ui, 'text_input', lambda prompt, default='': seq.pop(0))


_NON_SGR_ESC = re.compile(r'\x1b\[(?![0-9;]*m)|\x1b(?!\[)')


def _bad_frame_lines(frames):
    return [line for frame in frames for line in frame
            if '\n' in line or '\r' in line or _NON_SGR_ESC.search(line)]


# ── settings: CLAUDE_CONFIG_DIR ──────────────────────────────────

def test_config_dir_blank_clears_the_override(monkeypatch, home, flashes):
    cfg = _seed(home, {'claude_config_dir': str(home / 'old')})
    _script_menu(monkeypatch, 'claude_config_dir', 'back')
    _script_text(monkeypatch, '')
    ui.settings_menu()
    assert json.loads(cfg.read_text(encoding='utf-8'))['claude_config_dir'] == ''


def test_config_dir_missing_absolute_dir_is_refused(monkeypatch, home, flashes):
    cfg = _seed(home, {})
    missing = str(home / 'nope')
    _script_menu(monkeypatch, 'claude_config_dir', 'back')
    _script_text(monkeypatch, missing)
    ui.settings_menu()
    assert json.loads(cfg.read_text(encoding='utf-8')).get('claude_config_dir', '') == ''
    assert flashes and flashes[0][1] is False


def test_config_dir_nul_byte_is_refused_and_not_stored(monkeypatch, home, flashes):
    cfg = _seed(home, {})
    _script_menu(monkeypatch, 'claude_config_dir', 'back')
    _script_text(monkeypatch, 'acct\x00evil')
    ui.settings_menu()
    assert json.loads(cfg.read_text(encoding='utf-8')).get('claude_config_dir', '') == ''
    assert flashes and flashes[0][1] is False


def test_config_dir_existing_absolute_dir_is_saved_as_typed(monkeypatch, home, flashes):
    acct = home / 'acct'
    acct.mkdir()
    cfg = _seed(home, {})
    _script_menu(monkeypatch, 'claude_config_dir', 'back')
    _script_text(monkeypatch, str(acct))
    ui.settings_menu()
    assert json.loads(cfg.read_text(encoding='utf-8'))['claude_config_dir'] == str(acct)


def test_config_dir_tilde_is_checked_expanded_and_resolves_on_read(monkeypatch, home, flashes):
    (home / 'acct').mkdir()
    cfg = _seed(home, {})
    _script_menu(monkeypatch, 'claude_config_dir', 'back')
    _script_text(monkeypatch, '~/acct')
    ui.settings_menu()
    assert json.loads(cfg.read_text(encoding='utf-8'))['claude_config_dir'] == '~/acct'
    assert os.path.normcase(_c.get_config_dir()) == os.path.normcase(str(home / 'acct'))


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1148-1152 a relative CLAUDE_CONFIG_DIR passes os.path.isdir against the "
    "working directory and is stored as typed; config.get_config_dir then resolves it "
    "against whatever directory archeus is started from"))
def test_config_dir_relative_path_is_refused_or_stored_absolute(monkeypatch, home, flashes):
    (home / 'acct').mkdir()
    monkeypatch.chdir(home)
    cfg = _seed(home, {})
    _script_menu(monkeypatch, 'claude_config_dir', 'back')
    _script_text(monkeypatch, 'acct')
    ui.settings_menu()
    stored = json.loads(cfg.read_text(encoding='utf-8')).get('claude_config_dir', '')
    assert stored == '' or os.path.isabs(stored)


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1148-1152 a drive-relative CLAUDE_CONFIG_DIR ('D:acct') is accepted when the "
    "drive's working directory has it, and is stored without an absolute path"))
def test_config_dir_drive_relative_path_is_refused(monkeypatch, home, flashes):
    real_isdir = os.path.isdir
    monkeypatch.setattr(os.path, 'isdir', lambda p: True if p == 'D:acct' else real_isdir(p))
    cfg = _seed(home, {})
    _script_menu(monkeypatch, 'claude_config_dir', 'back')
    _script_text(monkeypatch, 'D:acct')
    ui.settings_menu()
    stored = json.loads(cfg.read_text(encoding='utf-8')).get('claude_config_dir', '')
    assert stored == '' or os.path.isabs(stored)


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1084 a non-string claude_config_dir in archeus.json crashes the settings screen: "
    "render.trunc calls str methods on an int"))
def test_settings_survives_a_non_string_config_dir(monkeypatch, home, flashes):
    _seed(home, {'claude_config_dir': 5})
    _script_menu(monkeypatch, 'back')
    ui.settings_menu()


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1082 a non-string editor path in archeus.json crashes the settings screen"))
def test_settings_survives_a_non_string_editor(monkeypatch, home, flashes):
    _seed(home, {'editor': 5})
    _script_menu(monkeypatch, 'back')
    ui.settings_menu()


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1083 a non-string claude_exe in archeus.json crashes the settings screen"))
def test_settings_survives_a_non_string_claude_exe(monkeypatch, home, flashes):
    _seed(home, {'claude_exe': ['C:/x/claude.exe']})
    _script_menu(monkeypatch, 'back')
    ui.settings_menu()


# ── settings: budget cap ─────────────────────────────────────────

def test_budget_typed_text_is_refused_and_file_unchanged(monkeypatch, home, flashes):
    cfg = _seed(home, {'headless_budget_usd': 2})
    before = cfg.read_text(encoding='utf-8')
    _script_menu(monkeypatch, 'headless_budget_usd', 'back')
    _script_text(monkeypatch, 'lots')
    ui.settings_menu()
    assert cfg.read_text(encoding='utf-8') == before
    assert flashes and flashes[0] == ('Not a number', False)


@pytest.mark.parametrize('typed', ['nan', '-5'])
def test_budget_typed_nan_or_negative_is_stored_as_zero(monkeypatch, home, flashes, typed):
    cfg = _seed(home, {})
    _script_menu(monkeypatch, 'headless_budget_usd', 'back')
    _script_text(monkeypatch, typed)
    ui.settings_menu()
    assert json.loads(cfg.read_text(encoding='utf-8'))['headless_budget_usd'] == 0.0


def test_budget_label_of_a_plain_cap(home):
    assert ui._budget_label({'headless_budget_usd': 2.5}) == '$2.5 per call'
    assert ui._budget_label({'headless_budget_usd': 0}) == 'off'


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:969 a non-numeric headless_budget_usd in archeus.json raises ValueError in "
    "the budget label, so the whole settings screen cannot open"))
def test_budget_label_of_a_text_value_does_not_raise(home):
    assert isinstance(ui._budget_label({'headless_budget_usd': 'abc'}), str)


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1162 'inf' is typed into the budget prompt and stored as float('inf'): "
    "json writes it as Infinity, which is not JSON, and llmcall passes "
    "--max-budget-usd inf"))
def test_budget_typed_inf_is_refused(monkeypatch, home, flashes):
    cfg = _seed(home, {})
    _script_menu(monkeypatch, 'headless_budget_usd', 'back')
    _script_text(monkeypatch, 'inf')
    ui.settings_menu()
    assert math.isfinite(json.loads(cfg.read_text(encoding='utf-8'))['headless_budget_usd'])


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:968-969 a stored NaN or negative cap is labelled '$nan per call' / '$-5 per call' "
    "although llmcall.py:243 applies no cap for it (NaN > 0 is False, -5 is not > 0)"))
@pytest.mark.parametrize('stored', [float('nan'), -5])
def test_budget_label_of_an_unusable_stored_cap_says_off(home, stored):
    assert ui._budget_label({'headless_budget_usd': stored}) == 'off'


# ── settings: enumerations and lists ─────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "ui.py:981 a list-valued auto_update raises TypeError in _UPDATE_LABELS.get, "
    "so the settings screen cannot open"))
def test_settings_survives_a_list_auto_update(monkeypatch, home, flashes):
    _seed(home, {'auto_update': ['notify']})
    _script_menu(monkeypatch, 'back')
    ui.settings_menu()


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1106 a list-valued default_permission raises TypeError in PERM_PROFILES.get, "
    "so the settings screen cannot open"))
def test_settings_survives_a_list_default_permission(monkeypatch, home, flashes):
    _seed(home, {'default_permission': ['auto']})
    _script_menu(monkeypatch, 'back')
    ui.settings_menu()


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1115 a non-string ui_mode in archeus.json raises AttributeError on .upper()"))
def test_settings_survives_a_non_string_ui_mode(monkeypatch, home, flashes):
    _seed(home, {'ui_mode': 7})
    _script_menu(monkeypatch, 'back')
    ui.settings_menu()


def test_settings_accounts_as_a_string_does_not_crash(monkeypatch, home, flashes):
    _seed(home, {'accounts': 'abc'})
    _script_menu(monkeypatch, 'back')
    ui.settings_menu()


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1010 a non-string account name in settings 'accounts' raises TypeError in the "
    "'{name:<12}' format, so the auto-mode screen cannot open"))
def test_automode_survives_a_non_string_account_name(monkeypatch, home, flashes):
    acct = home / 'acct'
    acct.mkdir()
    _seed(home, {'accounts': [{'name': ['x'], 'dir': str(acct)}]})
    _script_menu(monkeypatch, 'back')
    ui._automode_menu()


# ── settings: writes that report success ─────────────────────────

def test_theme_save_keeps_the_old_file_when_the_replace_fails(monkeypatch, home, keys, flashes):
    cfg = _seed(home, {'theme': 'default'})
    before = cfg.read_text(encoding='utf-8')
    real_replace = os.replace

    def failing_replace(src, dst, *a, **k):
        if os.path.abspath(dst) == os.path.abspath(str(cfg)):
            raise OSError('simulated full disk')
        return real_replace(src, dst, *a, **k)

    monkeypatch.setattr(os, 'replace', failing_replace)
    keys.feed(('enter',), ('esc',))
    ui._theme_picker(_c.load_settings())
    assert cfg.read_text(encoding='utf-8') == before


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:589-590 _theme_picker ignores save_settings' False return and flashes "
    "'Theme ... saved' as a success"))
def test_theme_save_that_is_refused_is_not_reported_as_saved(monkeypatch, home, keys, flashes):
    _seed(home, {'theme': 'default'})
    monkeypatch.setattr(_c, 'write_atomic', lambda *a, **k: False)
    keys.feed(('enter',), ('esc',))
    ui._theme_picker(_c.load_settings())
    assert not any(ok and 'saved' in msg.lower() for msg, ok in flashes)


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1133-1134 the editor path ignores save_settings' False return and flashes 'Saved'"))
def test_editor_save_that_is_refused_is_not_reported_as_saved(monkeypatch, home, flashes):
    _seed(home, {})
    monkeypatch.setattr(_c, 'write_atomic', lambda *a, **k: False)
    _script_menu(monkeypatch, 'editor', 'back')
    _script_text(monkeypatch, '')
    ui.settings_menu()
    assert not any(ok and msg == 'Saved' for msg, ok in flashes)


def test_theme_save_keeps_unknown_settings_keys(monkeypatch, home, keys, flashes):
    cfg = _seed(home, {'theme': 'default', 'future_key': {'a': [1, 2]}})
    keys.feed(('down',), ('enter',), ('esc',))
    ui._theme_picker(_c.load_settings())
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['future_key'] == {'a': [1, 2]}
    assert saved['theme'] == _c.THEME_NAMES[1]


# ── theme picker ─────────────────────────────────────────────────

def test_theme_picker_up_from_the_top_wraps_to_the_last_theme(monkeypatch, home, keys, flashes):
    cfg = _seed(home, {'theme': 'default'})
    keys.feed(('up',), ('enter',), ('esc',))
    ui._theme_picker(_c.load_settings())
    assert json.loads(cfg.read_text(encoding='utf-8'))['theme'] == _c.THEME_NAMES[-1]


def test_theme_picker_unknown_stored_theme_starts_on_the_first_entry(monkeypatch, home, keys, flashes):
    cfg = _seed(home, {'theme': 'no-such-theme'})
    keys.feed(('enter',), ('esc',))
    ui._theme_picker(_c.load_settings())
    assert json.loads(cfg.read_text(encoding='utf-8'))['theme'] == _c.THEME_NAMES[0]


def test_theme_picker_non_string_theme_does_not_crash(monkeypatch, home, keys, flashes):
    cfg = _seed(home, {'theme': ['x']})
    keys.feed(('esc',))
    ui._theme_picker(_c.load_settings())
    assert json.loads(cfg.read_text(encoding='utf-8'))['theme'] == _c.THEME_NAMES[0]


# ── failover screen ──────────────────────────────────────────────

def test_failover_menu_without_a_provider_flashes_and_writes_nothing(monkeypatch, home, flashes):
    cfg = _seed(home, {'providers': []})
    before = cfg.read_text(encoding='utf-8')
    ui._failover_menu()
    assert cfg.read_text(encoding='utf-8') == before
    assert flashes and flashes[0][1] is False


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:944 a provider profile name with a newline or escape is put in the menu title, "
    "and render.header (render.py:270) does not clean its crumbs: the title breaks the frame"))
def test_failover_title_with_a_hostile_profile_name_stays_inert(monkeypatch, home, keys, flashes):
    from claude_sessions import failover
    prof = {'id': 'p1', 'name': 'evil\n\x1b[2Jpwn', 'port': 20130,
            'failover_models': ['m1'], 'failover_quiet': False}
    _seed(home, {'providers': [prof], 'provider_active': 'p1'})
    monkeypatch.setattr(failover, 'is_ready', lambda p: False)
    monkeypatch.setattr(failover, 'port_of', lambda p: 20130)
    keys.feed(('esc',))
    ui._failover_menu()
    assert not _bad_frame_lines(keys.frames)


# ── path list screen and titles ──────────────────────────────────

def test_paths_menu_wide_project_name_fits_the_frame(monkeypatch, tmp_path, keys):
    keys.feed(('esc',))
    ui.paths_menu(str(tmp_path / 'p'), '界' * 60)
    header = keys.frames[0][0]
    assert render.disp_width(header) <= render.content_width()


@pytest.mark.xfail(strict=True, reason=(
    "ui.py:1372 a project name with a newline or escape is drawn into the path-list header "
    "unchanged (render.header, render.py:270, does not clean): the header breaks the frame"))
def test_paths_menu_project_name_with_control_characters_stays_one_row(monkeypatch, tmp_path, keys):
    keys.feed(('esc',))
    ui.paths_menu(str(tmp_path / 'p'), 'proj\n\x1b[2J\rgone')
    assert not _bad_frame_lines(keys.frames)


