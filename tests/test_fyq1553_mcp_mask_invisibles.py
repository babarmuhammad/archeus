"""pv20-fyq1553 (P24 fix, T-2752 rows 1 and 2 in mcp): mask_detail masks an Environment or
Headers value when an invisible or bidi control character sits before the label or inside
the label, for the whole list the repo already treats as hidden (skillscan._HIDDEN_CHARS)."""

import pytest

from claude_sessions import mcp

# the list of skillscan._HIDDEN_CHARS, one sample per range, plus the tag block
HIDDEN = [
    '­', '͏', 'ᅟ', '᠎', '​', '‌', '‍', '‎', '‏',
    '‪', '‫', '‬', '‭', '‮', '⁠', '⁡', '⁢', '⁣',
    '⁤', '⁦', '⁧', '⁨', '⁩', 'ㅤ', '﻿', '؜',
    '\U000e0001', '\U000e0041', '\U000e007f', '\U000e0100',
]


@pytest.mark.parametrize('c', HIDDEN, ids=[f'U+{ord(c):04X}' for c in HIDDEN])
def test_hidden_char_before_the_environment_label_still_masks_the_value(c):
    out = mcp.mask_detail(c + 'Environment: TOKEN=zzsec\nStatus: ok\n')
    assert 'zzsec' not in out
    assert 'TOKEN' in out and 'Status: ok' in out


@pytest.mark.parametrize('c', HIDDEN, ids=[f'U+{ord(c):04X}' for c in HIDDEN])
def test_hidden_char_inside_the_environment_label_still_masks_the_value(c):
    out = mcp.mask_detail('Environment' + c + ': TOKEN=zzsec\nStatus: ok\n')
    assert 'zzsec' not in out
    assert 'Status: ok' in out


@pytest.mark.parametrize('c', HIDDEN, ids=[f'U+{ord(c):04X}' for c in HIDDEN])
def test_hidden_char_inside_the_headers_label_still_masks_the_value(c):
    out = mcp.mask_detail('Headers' + c + ': Authorization: zzsec\n')
    assert 'zzsec' not in out


@pytest.mark.parametrize('c', HIDDEN, ids=[f'U+{ord(c):04X}' for c in HIDDEN])
def test_hidden_char_before_the_headers_label_still_masks_the_value(c):
    out = mcp.mask_detail('  ' + c + 'Headers: Authorization: zzsec\n')
    assert 'zzsec' not in out


@pytest.mark.parametrize('c', HIDDEN[:6], ids=[f'U+{ord(c):04X}' for c in HIDDEN[:6]])
def test_hidden_char_in_a_label_after_a_line_break_still_arms_the_block(c):
    out = mcp.mask_detail('Scope: x Environment' + c + ': TOKEN=zzsec\n')
    assert 'zzsec' not in out


def test_visible_text_around_the_hidden_chars_is_kept():
    out = mcp.mask_detail('‮Environment​: TOKEN=zzsec\nStatus: ok\n')
    assert out == 'Environment: TOKEN=[redacted]\nStatus: ok'
