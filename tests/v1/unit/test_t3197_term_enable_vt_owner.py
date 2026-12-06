"""T-3197 (OWNER): term.enable_vt() on POSIX reports True when stdin is not a tty.

The card asks for False there so the TUI would not assume live keypresses.
tests/test_fyq636_term_vt.py pins the opposite (True: ANSI output does not depend
on stdin), and ui.py's import-time check would switch to the 16-colour fallback
for every piped stdin. Owner decides which pin stands; until then this strict
xfail records the card's expectation.
"""

import atexit
import types

import pytest

from claude_sessions import term


@pytest.mark.xfail(strict=True, reason='T-3197 OWNER: non-tty stdin reports True by design (fyq636 pin)')
def test_t3197_posix_non_tty_stdin_reports_no_live_input(monkeypatch):
    def tcgetattr(fd):
        raise OSError('not a tty')

    monkeypatch.setattr(term, 'WINDOWS', False)
    monkeypatch.setattr(term, 'termios', types.SimpleNamespace(
        TCSADRAIN=1, tcgetattr=tcgetattr, tcsetattr=lambda *a: None), raising=False)
    monkeypatch.setattr(term, 'tty', types.SimpleNamespace(setcbreak=lambda fd: None), raising=False)
    monkeypatch.setattr(term, 'sys', types.SimpleNamespace(
        stdin=types.SimpleNamespace(fileno=lambda: 0)))
    monkeypatch.setattr(term, '_saved_tty', None)
    monkeypatch.setattr(atexit, 'register', lambda fn: None)
    assert term.enable_vt() is False
