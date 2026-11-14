"""T-1699: claude_sessions/themes.py colour parsing, nearest-colour quantization,
palette visibility and ANSI SGR output. Candidate probes, not measured coverage.

Not covered by the existing theme tests (tests/test_themes.py,
tests/test_gaps10_themes_a.py): _rgb rejection of non-hex input, the nearest
ANSI-256 choice checked against brute force over every index, the gray-ramp
boundaries near the clamp, visible_palettes and the hidden set, the exact SGR
shape of ansi_palette output for every palette, and ansi_palette leaving its
input untouched.

Strict xfail: themes.py:47-49 _rgb reads '#fff' as the integer 0xfff, so a
3-digit CSS hex colour parses to (0, 15, 255) without an error. Premise: the
module docstring and hex_to_x256 accept "a hex colour".

Custom theme files and unknown theme names are not handled in themes.py (no
loader here; config.apply_theme owns the fallback), so they are out of scope.
"""

import copy
import random
import re

import pytest

from claude_sessions import themes


_STEPS = (0, 95, 135, 175, 215, 255)


def _index_rgb(n):
    if n < 232:
        m = n - 16
        return _STEPS[m // 36], _STEPS[(m // 6) % 6], _STEPS[m % 6]
    v = 8 + (n - 232) * 10
    return v, v, v


def _dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))


@pytest.mark.xfail(strict=True, reason=(
    'themes.py:47-49 _rgb: a 3-digit hex is read as the integer 0xfff, so '
    "'#fff' parses to (0, 15, 255) instead of (255, 255, 255), with no error"))
def test_rgb_three_digit_hex_expands_each_digit():
    assert themes._rgb('#fff') == (255, 255, 255)


def test_rgb_rejects_non_hex_input():
    with pytest.raises(ValueError):
        themes._rgb('#zzzzzz')


def test_hex_to_x256_is_the_true_nearest_index_over_every_candidate():
    rng = random.Random(21)
    candidates = range(16, 256)
    for _ in range(300):
        rgb = tuple(rng.randrange(256) for _ in range(3))
        hexc = '#%02x%02x%02x' % rgb
        best = min(_dist(rgb, _index_rgb(n)) for n in candidates)
        chosen = themes.hex_to_x256(hexc)
        assert _dist(rgb, _index_rgb(chosen)) == best, hexc


def test_hex_to_x256_gray_ramp_boundaries():
    assert themes.hex_to_x256('#080808') == 232
    assert themes.hex_to_x256('#eeeeee') == 255
    assert themes.hex_to_x256('#f8f8f8') == 231


def test_visible_palettes_is_the_palette_set_minus_the_hidden_ones():
    visible = themes.visible_palettes()
    hidden = set(themes.HIDDEN_PALETTES)
    assert visible == [n for n in themes.PALETTES if n not in hidden]
    assert set(visible).isdisjoint(hidden)
    assert len(visible) == len(themes.PALETTES) - len(hidden)
    for name in hidden:
        assert themes.PALETTES[name].get('hidden') is True
    assert themes.PALETTE_NAMES == list(themes.PALETTES)


_SGR = re.compile(r'\x1b\[([0-9;]+)m')


def test_ansi_palette_sgr_codes_are_well_formed_for_every_palette():
    for name, pal in themes.PALETTES.items():
        for key, seq in themes.ansi_palette(pal).items():
            codes = _SGR.findall(seq)
            assert codes, (name, key)
            assert ''.join(f'\x1b[{c}m' for c in codes) == seq, (name, key)
            for code in codes:
                parts = code.split(';')
                assert parts[0] in ('38', '48'), (name, key, code)
                assert parts[1] == '5', (name, key, code)
                assert 16 <= int(parts[2]) <= 255, (name, key, code)


def test_ansi_palette_does_not_mutate_its_input():
    for name, pal in themes.PALETTES.items():
        before = copy.deepcopy(pal)
        themes.ansi_palette(pal)
        assert pal == before, name


def test_mix_quarter_point_rounds_to_nearest():
    assert themes._mix('#000000', '#ffffff', 0.25) == '#404040'
