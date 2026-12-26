"""Raw keyboard input, on both families of terminal.

`import msvcrt` at the top of `ui.py` was the only one in the codebase, and
every screen funnels through `ui.wait_event()` / `poll_event()`, so the whole
POSIX port of the TUI is this one seam. `render.py` needs nothing: it already
emits plain ANSI.

The event vocabulary is unchanged — ('up',) ('down',) ('left',) ('right',)
('enter',) ('esc',) ('back',) ('del',) ('tab',) ('char', c) — because that is
what fifteen screens already match on.

`BACKEND` is a module attribute rather than a constant derived from os.name so
the test harness can drive the Windows decoder from a POSIX runner: its key
scripts are written in Windows scancodes, and the point of running the suite on
Linux is to exercise the screens, not to re-script every test.
"""

import os
import sys
import time

WINDOWS = os.name == 'nt'
BACKEND = 'windows' if WINDOWS else 'posix'

if WINDOWS:
    import msvcrt
else:
    msvcrt = None
    import select
    import termios
    import tty

__all__ = ['kbhit', 'getch', 'key_event', 'enable_vt', 'clear', 'lock_file', 'BACKEND']


# ── raw byte access ──────────────────────────────────────────

_eof = False   # stdin closed: select keeps reporting it readable, so it must not count as a key
_pushed = []   # a byte read ahead while deciding a bare Esc; kbhit and getch serve it first


def kbhit():
    if _pushed:
        return True
    if msvcrt is not None:
        return msvcrt.kbhit()
    if _eof:
        return False
    try:
        return bool(select.select([sys.stdin], [], [], 0)[0])
    except Exception:
        return False


def getch():
    """One raw byte, as bytes."""
    global _eof
    if _pushed:
        return _pushed.pop(0)
    if msvcrt is not None:
        return msvcrt.getch()
    try:
        b = os.read(sys.stdin.fileno(), 1)
    except OSError:
        b = b''
    if not b:
        _eof = True
    return b


_DBCS = (932, 936, 949, 950)
_lead = []   # a double-byte lead byte waiting for its trail byte


def _console_cp():
    try:
        import ctypes
        return ctypes.windll.kernel32.GetConsoleCP()
    except (AttributeError, OSError):
        return 0


def _console_char(raw):
    """The character one console byte stands for, in the console's code page, or
    None when that byte is not a whole character on its own."""
    try:
        return raw.decode(f'cp{_console_cp()}')
    except (LookupError, UnicodeDecodeError):
        return None


def _getch_timeout(seconds):
    """One byte if it arrives within *seconds*, else b''. POSIX only — this is
    what separates a bare Escape keypress from the start of an arrow key."""
    try:
        if not select.select([sys.stdin], [], [], seconds)[0]:
            return b''
        return os.read(sys.stdin.fileno(), 1)
    except Exception:
        return b''


# ── decoding ─────────────────────────────────────────────────

def key_event():
    """The next key as an event tuple, or None for one this UI ignores."""
    return _decode_windows() if BACKEND == 'windows' else _decode_posix()


def _decode_windows():
    raw = getch()
    if _lead:
        ch = _console_char(_lead.pop() + raw)
        return ('char', ch) if ch else None
    key = ord(raw)
    if key in (0, 224):
        k2 = ord(getch())
        return {72: ('up',), 80: ('down',), 75: ('left',), 77: ('right',),
                83: ('del',)}.get(k2, None)
    if key == 13: return ('enter',)
    if key == 27: return ('esc',)
    if key == 8:  return ('back',)
    if key == 9:  return ('tab',)
    if 32 <= key <= 126:
        return ('char', chr(key))
    if key >= 0xc0 and _console_cp() == 65001:
        need = 1 if key < 0xe0 else (2 if key < 0xf0 else 3)
        try:
            return ('char', (raw + b''.join(getch() for _ in range(need))).decode('utf-8'))
        except UnicodeDecodeError:
            return None
    if key > 127:
        ch = _console_char(raw)
        if ch is None and _console_cp() in _DBCS:
            _lead.append(raw)
            return None
        return ('char', ch) if ch else None
    return None


_CSI = {'A': ('up',), 'B': ('down',), 'C': ('right',), 'D': ('left',)}


def _decode_posix():
    b = _pushed.pop(0) if _pushed else getch()
    if not b:
        return None
    key = b[0]
    if key == 0x1b:
        return _decode_escape()
    if key in (13, 10): return ('enter',)
    if key in (8, 127):  return ('back',)      # DEL is the usual Backspace here
    if key == 9:        return ('tab',)
    if 32 <= key <= 126:
        return ('char', chr(key))
    if key >= 0xc0:
        return _decode_utf8(key)
    return None


def _decode_escape():
    """ESC alone, or the start of a CSI/SS3 sequence. The distinction is
    timing: a real Escape has nothing behind it."""
    nxt = _getch_timeout(0.03)
    if nxt not in (b'[', b'O'):
        # a second Esc is dropped (Esc Esc is one event); any other byte is the
        # next key, typed right after the Esc (Alt+letter), so it is kept
        if nxt and nxt != b'\x1b':
            _pushed.append(nxt)
        return ('esc',)
    final = _getch_timeout(0.03)
    if not final:
        return ('esc',)
    ch = final.decode('latin-1')
    if ch in _CSI:
        return _CSI[ch]
    if ch.isdigit():                      # ESC [ <params> <final>  — Del is ESC [ 3 ~
        num = ch
        while True:
            more = _getch_timeout(0.03)
            if not more or 0x40 <= more[0] <= 0x7e:   # any final byte ends it, not only '~'
                break
            num += more.decode('latin-1')
        return ('del',) if num == '3' and more == b'~' else None
    return None


def _decode_utf8(first):
    """Rebuild one non-ASCII character from its continuation bytes."""
    need = 1 if first < 0xe0 else (2 if first < 0xf0 else 3)
    buf = bytes([first])
    for _ in range(need):
        nxt = _getch_timeout(0.03)
        if not nxt:
            break
        buf += nxt
    try:
        return ('char', buf.decode('utf-8'))
    except UnicodeDecodeError:
        return None


# ── terminal mode ────────────────────────────────────────────

_saved_tty = None


def enable_vt():
    """Turn on ANSI escape handling, and put the terminal where single
    keypresses arrive without Enter. True when ANSI can be used."""
    global _saved_tty
    if WINDOWS:
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_ulong()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                if kernel32.SetConsoleMode(handle, mode.value | 0x0004):
                    return True
        except Exception:
            pass
        return False
    # POSIX: cbreak, not full raw — Ctrl-C must still reach the process, and
    # the alternate-screen restore in render.py runs from atexit.
    if _saved_tty is not None:
        return True             # a second save would record cbreak as the mode to restore
    try:
        fd = sys.stdin.fileno()
        _saved_tty = termios.tcgetattr(fd)
    except Exception:
        _saved_tty = None
        return True             # not a tty: nothing to set up, ANSI output still works
    try:
        tty.setcbreak(fd)
    except Exception:
        _saved_tty = None
        return False            # keypresses would wait for Enter: report no live input
    import atexit
    atexit.register(restore)
    return True


def restore():
    global _saved_tty
    if _saved_tty is not None and not WINDOWS:
        try:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, _saved_tty)
        except Exception:
            pass
        _saved_tty = None


def clear():
    """Fallback screen clear for a console with no ANSI at all. Only an old
    Windows conhost lands here; every POSIX terminal takes the escape."""
    if os.name == 'nt':
        os.system('cls')
    else:
        sys.stdout.write('\x1b[2J\x1b[H')
        sys.stdout.flush()


#: Seconds lock_file waits for a holder before it gives up. A holder that is
#: stuck (or a dead one on Windows) must not pin the caller's thread forever.
LOCK_WAIT = 5


def lock_file(f):
    """Hold an exclusive lock on the open file `f`, waiting at most LOCK_WAIT
    seconds. Returns False when the lock was not got. The lock goes when `f`
    is closed."""
    deadline = time.monotonic() + LOCK_WAIT
    if WINDOWS:
        f.seek(0)
    while True:
        try:
            if WINDOWS:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)
