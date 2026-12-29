"""T-1739: claude_sessions/themes.py ANSI key mapping, header colours, CSS alpha-hex
parsing, DEFAULT_SKIN and WORLDS cross-references, visibility consistency and the
full ANSI-256 round trip. Candidate probes, not measured coverage.

Probes (file:line at the worktree tip):
1. themes.py:104-113 ansi_palette sends each C_* key to the right palette colour,
   with exact SGR strings (C_SRCH bold, C_SEL_BG panel2 + txt, C_STAR = C_WARN).
2. themes.py:101-102,112 dark header: txt on a 30 % accent-to-bg mix, exact SGR.
3. themes.py:99-100,112 light header: white on a 12 % darkened accent, exact SGR.
4. themes.py:47-52 _rgb, STRICT XFAIL: '#rgba' and '#rrggbbaa' are valid CSS hex,
   but _rgb reads them as one integer and returns a wrong colour with no error.
5. themes.py:867-868 every palette has an explicit DEFAULT_SKIN entry; the
   .get(_n, 'hud') fallback would otherwise hide a missing one.
6. themes.py:840-866 DEFAULT_SKIN: classic palettes name classic skins, world
   palettes name a world skin.
7. themes.py:802-827 WORLDS: every world defines every WORLD_KEYS entry, its skin
   is a world skin, its palette is hidden and wears that skin.
8. themes.py:504-509 visible_palettes() agrees with the per-palette 'hidden' flag
   that tests/test_docs_numbers.py counts.
9. themes.py:59-73 hex_to_x256 is a fixed point for every ANSI index 16..255
   (exhaustive; tests/test_gaps21_themes_a.py samples palette colours only).

Not probed: header text (themes.py:101-102) is below 4.5:1 on many dark palettes
(solarized 1.59:1). No documented floor covers the header bar, so this is reported
to the owner rather than xfailed. Custom theme files and the saved choice are not
in this module (config.apply_theme owns them), and nothing here touches the
filesystem, so no tmp_path is needed.
"""

import pytest

from claude_sessions import themes


def _sgr_fg(h):
    return '\033[38;5;%dm' % themes.hex_to_x256(h)


def _sgr_bg(h):
    return '\033[48;5;%dm' % themes.hex_to_x256(h)


def _x256_hex(n):
    if n >= 232:
        v = 8 + (n - 232) * 10
        return '#%02x%02x%02x' % (v, v, v)
    m = n - 16
    r, g, b = themes._CUBE[m // 36], themes._CUBE[(m // 6) % 6], themes._CUBE[m % 6]
    return '#%02x%02x%02x' % (r, g, b)


def test_ansi_palette_maps_each_key_to_its_palette_colour():
    p = themes.PALETTES['mocha']
    out = themes.ansi_palette(p)
    assert out['C_ACCENT'] == _sgr_fg(p['accent'])
    assert out['C_TITLE'] == _sgr_fg(p['accent2'])
    assert out['C_OK'] == _sgr_fg(p['ok'])
    assert out['C_WARN'] == _sgr_fg(p['warn'])
    assert out['C_STAR'] == _sgr_fg(p['warn'])
    assert out['C_SRCH'] == '\033[38;5;%d;1m' % themes.hex_to_x256(p['accent2'])
    assert out['C_SEL_BG'] == _sgr_bg(p['panel2']) + _sgr_fg(p['txt'])


def test_dark_header_is_text_colour_on_a_thirty_percent_accent_mix():
    p = themes.PALETTES['default']
    assert themes.ansi_palette(p)['C_HEADER_BG'] == _sgr_bg('#5b96b9') + _sgr_fg(p['txt'])


def test_light_header_is_white_on_a_twelve_percent_darkened_accent():
    p = themes.PALETTES['catppuccin-latte']
    assert p['mode'] == 'light'
    assert themes.ansi_palette(p)['C_HEADER_BG'] == _sgr_bg('#7832d2') + _sgr_fg('#ffffff')


@pytest.mark.parametrize('hexc, want', [
    ('#abcd', (0xaa, 0xbb, 0xcc)),
    ('#12345678', (0x12, 0x34, 0x56)),
])
def test_rgb_css_hex_with_alpha_is_parsed_or_refused(hexc, want):
    try:
        got = themes._rgb(hexc)
    except ValueError:
        return
    assert got == want


def test_every_palette_has_an_explicit_default_skin():
    missing = [n for n in themes.PALETTES if n not in themes.DEFAULT_SKIN]
    assert not missing, missing


def test_default_skin_maps_classic_palettes_to_classic_skins_and_worlds_to_theirs():
    world_palettes = {w['palette'] for w in themes.WORLDS.values()}
    for name, skin in themes.DEFAULT_SKIN.items():
        assert skin in themes.SKINS, (name, skin)
        assert bool(themes.SKINS[skin].get('world')) == (name in world_palettes), (name, skin)


def test_every_world_defines_its_keys_and_wears_a_world_skin():
    for name, world in themes.WORLDS.items():
        missing = [k for k in themes.WORLD_KEYS if k not in world]
        assert not missing, (name, missing)
        assert themes.SKINS[world['skin']].get('world') is True, name
        assert themes.PALETTES[world['palette']].get('hidden') is True, name
        assert themes.PALETTES[world['palette']]['skin'] == world['skin'], name


def test_visible_palettes_agrees_with_the_hidden_flag():
    assert themes.visible_palettes() == [
        n for n, p in themes.PALETTES.items() if not p.get('hidden')]


def test_every_ansi_index_is_a_fixed_point_of_hex_to_x256():
    for n in range(16, 256):
        assert themes.hex_to_x256(_x256_hex(n)) == n, n
