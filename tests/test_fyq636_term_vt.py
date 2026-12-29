"""PROPOSED-135-5 (Qwen card): term.enable_vt() on POSIX must report False when the
cbreak setup fails, because keypress input (kbhit/getch, live TUI) then does not
work. A stdin that is not a tty (tcgetattr fails) keeps returning True as before,
since ANSI output does not depend on it."""

import atexit
import types

from claude_sessions import term


def _posix(monkeypatch, tcgetattr, setcbreak):
    fake_termios = types.SimpleNamespace(TCSADRAIN=1, tcgetattr=tcgetattr,
                                         tcsetattr=lambda *a: None)
    monkeypatch.setattr(term, 'WINDOWS', False)
    monkeypatch.setattr(term, 'termios', fake_termios, raising=False)
    monkeypatch.setattr(term, 'tty', types.SimpleNamespace(setcbreak=setcbreak),
                        raising=False)
    monkeypatch.setattr(term, 'sys',
                        types.SimpleNamespace(stdin=types.SimpleNamespace(fileno=lambda: 0)))
    monkeypatch.setattr(term, '_saved_tty', None)
    monkeypatch.setattr(atexit, 'register', lambda fn: None)


def test_fyq636_enable_vt_posix_false_when_cbreak_fails(monkeypatch):
    def setcbreak(fd):
        raise OSError('cbreak refused')

    _posix(monkeypatch, lambda fd: ['saved'], setcbreak)
    assert term.enable_vt() is False
    assert term._saved_tty is None


def test_fyq636_enable_vt_posix_true_when_stdin_not_a_tty(monkeypatch):
    def tcgetattr(fd):
        raise OSError('not a tty')

    _posix(monkeypatch, tcgetattr, lambda fd: None)
    assert term.enable_vt() is True
