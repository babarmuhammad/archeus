"""pv20-fyq1588 rows F4, F9, F10 (Qwen T-2769 review, system_prompt.py).

F4: a stray NUL in UTF-8 ASCII text lets a CJK-plus-space UTF-16 reading win over the
    real text, so the prompt comes back as mojibake.
F9: _read_prompt reads the whole file with no cap; a 20 MB NUL-bearing file is decoded
    in full at spawn time.
F10: _CONTROL does not list the bidi overrides, zero-width and no-break code points,
    so a UTF-16 reading carrying U+202E counts as clean.
"""
import pytest

from claude_sessions import system_prompt


def test_f4_a_stray_nul_in_ascii_text_keeps_the_text(tmp_path):
    # found by search on base: the swapped-end reading holds a space and no visible ASCII,
    # so it outscored the real text and the letters were lost
    p = tmp_path / 'sp.txt'
    p.write_bytes(b'kglj\x00 dCf ')
    assert 'kglj' in system_prompt._read_prompt(str(p))


def test_f9_a_huge_prompt_is_read_only_up_to_the_cap(tmp_path, monkeypatch):
    p = tmp_path / 'sp.txt'
    # a \x01 makes the UTF-8 text carry a control character, so the NUL branch (the one that loops per char) runs
    p.write_bytes(b'Rule\x01\x00' * (20 * 1024 * 1024 // 6))
    seen = []
    real = system_prompt.bomless_utf16_readings
    monkeypatch.setattr(system_prompt, 'bomless_utf16_readings',
                        lambda raw: seen.append(len(raw)) or real(raw))
    system_prompt._read_prompt(str(p))
    assert seen, 'the NUL branch was not reached'
    assert max(seen) <= 1024 * 1024


def test_f10_a_utf16_reading_with_a_bidi_override_is_not_preferred(tmp_path):
    p = tmp_path / 'sp.txt'
    # BOM-less UTF-16LE: the reading keeps score 3 (four newlines minus the bidi mark)
    p.write_bytes('你好吗‮\n\n\n\n'.encode('utf-16-le'))
    text = system_prompt._read_prompt(str(p))
    assert '‮' not in text


def test_plain_utf8_with_no_break_space_is_still_returned_as_is(tmp_path):
    # guards the F10 widening: the top-level UTF-8 check keeps the ASCII control set,
    # so Italian text with a NBSP and no NUL is never re-read as UTF-16
    p = tmp_path / 'sp.txt'
    p.write_bytes('Ciao mondo, perché no\n'.encode('utf-8'))
    assert system_prompt._read_prompt(str(p)) == 'Ciao mondo, perché no'
