"""T-1773 · eight probes for claude_sessions/render.py width and text helpers,
lines 21-104 (_ANSI_RE, strip_ansi, _SEQ, _BREAK, _CTRL, clean, _char_width,
disp_width, trunc, pad, fit). Not covered by tests/test_render.py or
tests/test_gaps11_render_a.py: CRLF and tab handling in clean (render.py:46-47),
8-bit and OSC escapes in clean (render.py:28-36), empty input (render.py:45,
62-67, 104), a wide glyph at the cut point of fit (render.py:83-104), a combining
mark kept with its base at the cut (render.py:52, 83-88), a Thai vowel mark whose
canonical combining class is 0 (render.py:52), and an OSC 8 hyperlink in width
math (render.py:21, 59).

Probes 1-6 pass and pin current behaviour. Probes 7 and 8 are strict xfails:
  render.py:52  _char_width tests unicodedata.combining (canonical class), not the
                general category, so Mn marks with class 0 (U+0E34) count 1 col.
  render.py:21  _ANSI_RE covers CSI only, so disp_width (render.py:59) counts the
                OSC 8 payload that clean (render.py:28-36) treats as an escape.
"""

from claude_sessions.render import clean, disp_width, fit, trunc

import pytest


def test_clean_crlf_becomes_one_space():
    assert clean('a\r\nb') == 'a b'
    assert clean('a\nb\rc') == 'a b c'


def test_clean_tab_expands_to_four_spaces():
    assert clean('a\tb') == 'a    b'


def test_clean_strips_8bit_csi_and_osc():
    assert clean('\x9b31mred') == 'red'
    assert clean('\x1b]0;title\x07ok') == 'ok'


def test_empty_input_is_safe():
    assert clean(None) == ''
    assert clean('') == ''
    assert disp_width('') == 0
    assert trunc('', 0) == ''
    assert trunc('', 5) == ''
    assert fit('', 4) == '    '


def test_fit_wide_glyph_at_cut_pads_to_width():
    out = fit('中文字', 4)
    assert out == '中… '
    assert disp_width(out) == 4


def test_trunc_keeps_combining_mark_with_base():
    out = trunc('éabc', 2)
    assert out == 'é…'
    assert disp_width(out) == 2


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason='defect: claude_sessions/render.py:52 _char_width uses '
           'unicodedata.combining (canonical class) not general category; '
           'Thai vowel mark U+0E34 is Mn with class 0 and counts 1 column',
)
def test_disp_width_thai_vowel_mark_is_zero_width():
    assert disp_width('กิ') == 1


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason='defect: claude_sessions/render.py:21 _ANSI_RE covers CSI only, so '
           'disp_width (render.py:59) counts the OSC 8 hyperlink URL that '
           'clean (render.py:28-36) treats as an escape',
)
def test_disp_width_osc_hyperlink_is_zero_width():
    assert disp_width('\x1b]8;;https://example.invalid/\x07link\x1b]8;;\x07') == 4
