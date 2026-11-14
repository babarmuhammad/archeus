"""T-1862: probes for claude_sessions/themes.py and the theme/hint branches that lean on it
(config.apply_theme, config.use_16color_fallback, render.hint_bar, render.hint_keys) and
that no existing test pins: wrong-typed or unknown theme names, malformed palette shapes
and colour values, a 16-colour fallback followed by a theme switch, control characters in
hint text, stale global colour state after switching, and the keys the UI reads against
what every theme defines.

Card premises that do not exist in this code: there is no user theme file reader (themes.py
and config.py only take palette names from the picker), no NO_COLOR, COLORTERM or TERM
handling anywhere in claude_sessions/, and no 16/256/truecolor detection from env vars. The
only capability switch is ui.py:23-24 (term.enable_vt() result), which is not env-driven and
importing ui.py has side effects, so it is not probed. The env probe below pins that the
palette ignores these variables.

Probes (file:line at the worktree tip pv20-fxw8):
1. config.py:1089-1093 apply_theme: unknown or wrongly typed names fall back to default.
2. config.py:1092 apply_theme with an unhashable setting raises TypeError. STRICT XFAIL.
3. config.py:1089-1093 + themes.py:106-115: every palette sets exactly its eight keys.
4. config.py:1057-1073, 1089-1093: switching themes leaves no stale colour state and leaves
   the non-theme constants (C_RESET, C_DIM, C_BOLD, C_GREEN, C_SEL, C_ERR, C_NAME) alone.
5. themes.py:106-115 ansi_palette emits only 256-colour SGR with cube or gray indices, never
   truecolor and never the system colours 0-15.
6. config.py:1097-1104 use_16color_fallback emits only classic 16-colour codes.
7. ui.py:24-25 + config.py:1097-1104 + config.py:1089-1093 + ui.py:563: a theme switch after
   the 16-colour fallback reinstates 256-colour codes. STRICT XFAIL.
8. ui/render/session_menu UI-read C_* names against the keys every theme defines: the
   state colours must all be defined. C_ERR is not. STRICT XFAIL.
9. themes.py:61-75 hex_to_x256 and themes.py:47-58 _rgb refuse escape sequences and
   non-hex values instead of emitting them.
10. themes.py:87-115 ansi_palette: malformed palette shapes and non-string colours raise.
11. render.py:21-25 hint_bar removes CSI and OSC sequences from hint text.
12. render.py:42-44 clean() removes every escape and control character; render.py:272-275
    hint_bar does not use it. STRICT XFAIL (ESC 7 and carriage return survive).
13. render.py:278-300 hint_keys writes key and label without any sanitising. STRICT XFAIL.
14. config.py:1078-1080 + env: the palette ignores NO_COLOR, TERM and COLORTERM. Pins current
    behaviour; update this probe if colour env support is added.
"""

import re
from pathlib import Path

import pytest

from claude_sessions import config, render, themes


_ROOT = Path(__file__).resolve().parents[3]
_SRC = _ROOT / 'claude_sessions'
_THEME_KEYS = {'C_ACCENT', 'C_TITLE', 'C_OK', 'C_WARN', 'C_SRCH', 'C_STAR',
               'C_SEL_BG', 'C_HEADER_BG'}
_NON_THEME_CONSTANTS = {'C_RESET', 'C_DIM', 'C_BOLD', 'C_SEL', 'C_GREEN', 'C_NAME'}
_EIGHT = sorted(_THEME_KEYS)
_16_CODES = {
    'C_ACCENT': '\033[96m', 'C_SEL_BG': '\033[7m', 'C_HEADER_BG': '\033[46;30m',
    'C_OK': '\033[92m', 'C_WARN': '\033[93m',
}


def _colour_globals():
    return {n: getattr(config, n) for n in dir(config) if n.startswith('C_')}


@pytest.fixture(autouse=True)
def _restore_colour_globals(monkeypatch):
    """apply_theme and use_16color_fallback rebind config's module globals; put every
    C_* back after the probe so no other test sees a switched palette."""
    for name, value in _colour_globals().items():
        monkeypatch.setattr(config, name, value)


def _default_snapshot():
    return {k: config.THEMES['default'][k] for k in _EIGHT}


# ── 1. theme name fallback ───────────────────────────────────

@pytest.mark.parametrize('name', ['no-such-theme', '', 'DRACULA', None, 0, 1.5, ('dracula',)])
def test_apply_theme_unknown_or_wrongly_typed_name_falls_back_to_default(name):
    """config.py:1092 falls back when THEMES.get(name) misses; a tuple or a number is a
    hashable miss, so it lands on default like an unknown name does."""
    config.apply_theme(name)
    for k, v in _default_snapshot().items():
        assert getattr(config, k) == v


# ── 2. unhashable setting ────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="defect: config.py:1092 THEMES.get(name) raises TypeError for an "
                          "unhashable setting (a list from a hand-edited settings.json), "
                          "against the config.py:1090 docstring 'Unknown name -> default'")
def test_apply_theme_list_setting_falls_back_instead_of_raising():
    config.apply_theme(['dracula'])
    for k, v in _default_snapshot().items():
        assert getattr(config, k) == v


# ── 3. every palette sets its own eight keys ─────────────────

@pytest.mark.parametrize('name', sorted(themes.PALETTES))
def test_apply_theme_sets_exactly_the_named_palette_keys(name):
    """config.py:1089-1093 copies THEMES[name] (built at config.py:1078 from
    themes.py:87-115) onto the eight theme-owned globals."""
    config.apply_theme(name)
    for k in _EIGHT:
        assert getattr(config, k) == config.THEMES[name][k], (name, k)


# ── 4. no stale state across switches ────────────────────────

def test_switching_themes_leaves_no_stale_state_and_keeps_fixed_constants():
    """config.py:1089-1093 overwrites all eight theme keys every time, so a path
    default -> dracula -> paper -> default must match a direct default apply, and the
    fixed constants at config.py:1057-1073 must not move."""
    fixed_before = {k: getattr(config, k) for k in _NON_THEME_CONSTANTS}
    config.apply_theme('dracula')
    config.apply_theme('paper')
    config.apply_theme('default')
    after_path = _colour_globals()
    config.apply_theme('default')
    assert _colour_globals() == after_path
    for k, v in fixed_before.items():
        assert getattr(config, k) == v


# ── 5. 256-colour output only ────────────────────────────────

def test_ansi_palette_emits_only_256_colour_codes_outside_system_range():
    """themes.py:93-96 and 107-115 build 38;5 / 48;5 codes from hex_to_x256, which
    excludes 0-15 (themes.py:61-65). No truecolor sequence may appear anywhere."""
    sgr = re.compile(r'\x1b\[([0-9;]*)m')
    for name, pal in config.THEMES.items():
        for key, value in pal.items():
            assert '38;2' not in value and '48;2' not in value, (name, key)
            for params in sgr.findall(value):
                parts = params.split(';')
                if parts[:2] in (['38', '5'], ['48', '5']):
                    assert 16 <= int(parts[2]) <= 255, (name, key, value)


# ── 6. 16-colour fallback ────────────────────────────────────

def test_16_colour_fallback_emits_classic_codes_only():
    """config.py:1097-1104 is what ui.py:24-25 runs on a console without VT."""
    config.use_16color_fallback()
    for k, v in _16_CODES.items():
        assert getattr(config, k) == v
        assert '38;5' not in v and '48;5' not in v


# ── 7. theme switch after the fallback ───────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason="defect: config.py:1089-1093 apply_theme rebinds 256-colour codes "
                      "after ui.py:24-25 chose the 16-colour fallback for a console without "
                      "VT; the picker at ui.py:563 has no guard, so a preview undoes it")
def test_theme_switch_after_16_colour_fallback_keeps_16_colour_codes():
    config.use_16color_fallback()
    config.apply_theme('dracula')
    assert '38;5' not in config.C_ACCENT
    assert '48;5' not in config.C_SEL_BG


# ── 8. UI-read keys defined by every theme ───────────────────

_UI_FILES = ('ui.py', 'render.py', 'session_menu.py')


def _ui_read_colour_names():
    names = set()
    for f in _UI_FILES:
        text = (_SRC / f).read_text(encoding='utf-8')
        names |= set(re.findall(r'\b(?:_c\.)?(C_[A-Z][A-Z0-9_]*)\b', text))
    return {n for n in names if hasattr(config, n)}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="defect: themes.py:106-115 ansi_palette never emits C_ERR, so the "
                          "palette 'err' colour (themes.py:29) never reaches the UI; "
                          "config.py:1072 fixed red is used by diffview, statusline, "
                          "accounts, events and ui.py:351 under every theme")
def test_every_theme_defines_each_colour_the_ui_reads_for_state():
    """ui.py, render.py and session_menu.py read C_* names through config (ui.py:11,
    render.py:16, session_menu.py:5, and _c.* references). Every such name not in the
    fixed set of non-theme constants must be defined by every palette."""
    lacking = _ui_read_colour_names() - _NON_THEME_CONSTANTS - set(config.THEMES['default'])
    assert lacking == set()


# ── 9. hex parsing refuses injected sequences ────────────────

@pytest.mark.parametrize('bad', ['\x1b[31m', '#\x1b[31m', '\x1b]52;c;QQ==\x07', 'zz0000', ''])
def test_hex_to_x256_refuses_escape_and_non_hex_values(bad):
    """themes.py:47-58 _rgb reads the value as hex integer; an escape sequence or a
    non-hex string raises instead of becoming SGR text (no path takes user colour input,
    so this pins that the palette cannot carry one into the output)."""
    with pytest.raises(ValueError):
        themes.hex_to_x256(bad)


# ── 10. malformed palette shapes ─────────────────────────────

def _good_palette():
    return dict(themes.PALETTES['dracula'])


@pytest.mark.parametrize('shape', [
    lambda: ['not', 'a', 'dict'],
    lambda: None,
    lambda: {k: v for k, v in _good_palette().items() if k != 'accent'},
    lambda: {**_good_palette(), 'accent': None},
    lambda: {**_good_palette(), 'accent': 123},
    lambda: {**_good_palette(), 'accent': '\x1b[31m'},
])
def test_ansi_palette_refuses_malformed_palette(shape):
    """themes.py:87-115 indexes the palette with subscripts and passes colours to
    _rgb (themes.py:47-52); a non-dict, a missing key, a non-str or an escape string
    raises rather than producing a partial palette."""
    with pytest.raises((TypeError, KeyError, AttributeError, ValueError)):
        themes.ansi_palette(shape())


# ── 11. hint_bar strips CSI and OSC ──────────────────────────

def test_hint_bar_removes_csi_and_osc_sequences_from_hint_text(monkeypatch):
    """render.py:272-275 cleans hint text with strip_ansi (render.py:21), which handles
    CSI and OSC sequences; the surrounding dim SGR is the only escape left."""
    monkeypatch.setattr(render, 'content_width', lambda: 80)
    out = render.hint_bar('\x1b[31mred\x1b[0m \x1b]0;title\x07ok')
    assert 'red' in out and 'ok' in out
    assert '\x1b[31m' not in out
    assert 'title' not in out


# ── 12. hint_bar vs clean() ──────────────────────────────────

def test_clean_helper_removes_escape_and_control_characters():
    """Fixture check for the xfail below: render.py:42-44 clean() is the sanitiser the
    module already has, and it does remove a bare ESC 7 and a carriage return."""
    assert render.clean('\x1b7a\rb') == 'a b'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="defect: render.py:275 hint_bar uses strip_ansi (render.py:21, "
                          "CSI and OSC only) instead of clean() (render.py:42); a bare ESC 7 "
                          "and a carriage return reach the terminal")
def test_hint_bar_drops_bare_escape_and_carriage_return(monkeypatch):
    monkeypatch.setattr(render, 'content_width', lambda: 80)
    out = render.hint_bar('save\x1b7 here\rover')
    assert '\x1b7' not in out
    assert '\r' not in out


# ── 13. hint_keys sanitising ─────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="defect: render.py:300 hint_keys writes key and label without "
                          "clean() (render.py:42); a bare ESC c in a label reaches the output")
def test_hint_keys_does_not_pass_a_reset_sequence_through(monkeypatch):
    monkeypatch.setattr(render, 'content_width', lambda: 80)
    out = render.hint_keys([('\x1bc', 'reset')])
    assert '\x1bc' not in out


# ── 14. env does not change the palette ──────────────────────

def test_palette_ignores_no_color_term_and_colorterm(monkeypatch):
    """config.py:1078-1080 builds the palettes once at import from themes.py alone; no
    env var is read. Pins that; add an env probe here if NO_COLOR support lands."""
    baseline = themes.ansi_palette(themes.PALETTES['dracula'])
    monkeypatch.setenv('NO_COLOR', '1')
    monkeypatch.setenv('TERM', 'dumb')
    monkeypatch.setenv('COLORTERM', 'truecolor')
    assert themes.ansi_palette(themes.PALETTES['dracula']) == baseline
