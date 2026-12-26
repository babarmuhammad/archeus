"""OWNER pin for T-3208: a line of exactly MAX_LINE characters followed by a newline.

The read window is readline(MAX_LINE + 1), so the newline counts toward the cap and such
a line is dropped (T-9361 #7). tests/test_fyq621_t3156.py pins that drop. Strict xfail
until the owner decides whether the cap counts the newline.
"""

import io

import pytest

from claude_sessions import transcripts


@pytest.mark.xfail(strict=True, reason="OWNER: cap counts the newline (T-9361 #7); test_fyq621_t3156 pins the drop")
def test_a_line_of_exactly_max_line_characters_with_newline_is_kept(monkeypatch):
    monkeypatch.setattr(transcripts, 'MAX_LINE', 8)
    assert list(transcripts.capped_lines(io.StringIO('abcdefgh\n'))) == ['abcdefgh\n']
