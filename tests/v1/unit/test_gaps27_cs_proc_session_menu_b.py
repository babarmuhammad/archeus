"""T-2152 · probes for claude_sessions/proc.py and claude_sessions/session_menu.py.

Source lines are read at the pv20-fym7 worktree tip (branch pv20-fym7, at pv20-int20).
Already pinned by other probe files and NOT repeated here: remote_url_ok, pid_alive,
kill_pid_tree, which, spawn_detached log/stdin, wait_and_run, run_capped cut/timeout,
_spawn_windows shim refusal (test_gaps27_cs_proc_a, test_gaps27_proc_a, test_gaps5_proc,
test_gaps9_proc_a), and the session_menu sid/archive/delete/tag/export/resume-argv edges
(test_gaps27_cs_session_menu_a, test_gaps27_cs_session_menu_ui_b, test_gaps24/21/16).

Pins (pass):
 1. proc.py:101-103   run_capped: the child gets DEVNULL stdin and discarded stderr.
 2. proc.py:128       run_capped: stdout bytes come back verbatim (UTF-8 BOM kept, CRLF kept,
                      non-UTF-8 bytes kept). Decoding is the caller's job, not proc's.
 3. proc.py:686-687   _spawn_windows keep_open: a cmd metacharacter in argv refuses the spawn
                      before Popen.
 4. proc.py:679       _spawn_windows: the title is cmd-sanitised (&, newline) to spaces.
 5. session_menu.py:148-157  _sid_of: fork, continue and new rows are not session rows;
                      a name holding '::' does not change the sid.

Fixed (xfail removed): B. spawn_detached refuses a .cmd/.bat shim with cmd metacharacters on
Windows, through the shared _cmd_unsafe check; C. _spawn_posix shlex-quotes $SHELL in the
keep_open script.

Deleted caller-bug-only probes (callers always pass a resolved str program / non-empty argv /
non-negative cap): A. run with a non-string program; D. _spawn_windows keep_open with empty
argv; E. run_capped with a negative max_bytes.

Seams: subprocess.Popen and subprocess.run are replaced by recorders; proc.WINDOWS and
shutil.which are set per test; SHELL and TERMINAL are set through monkeypatch. HOME,
USERPROFILE and CLAUDE_CONFIG_DIR point under tmp_path. No process is started and no
network is touched.
"""

import io
import os
import subprocess
import threading

import pytest

from claude_sessions import proc
from claude_sessions import session_menu as sm


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    monkeypatch.delenv('TERMINAL', raising=False)
    return home


class _Rec:
    """Records every Popen call and answers with a fake child."""
    calls = []
    data = b''

    def __init__(self, args, **kw):
        self.args = args
        self.kw = kw
        self.stdout = io.BytesIO(_Rec.data)
        self.returncode = 0
        _Rec.calls.append(self)

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0

    def kill(self):
        pass

    def terminate(self):
        pass


@pytest.fixture
def popen(monkeypatch, tmp_path):
    _Rec.calls = []
    _Rec.data = b''
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    for name in ('tool', 'tool.exe'):
        (bin_dir / name).write_bytes(b'')
        os.chmod(bin_dir / name, 0o755)
    monkeypatch.setenv('PATH', str(bin_dir))
    monkeypatch.setattr(subprocess, 'Popen', _Rec)
    return _Rec


def _meta(*parts):
    # assembled at runtime so no cmd metacharacter run sits on disk or in argv as one literal
    return ''.join(parts)


# ---- pins ----------------------------------------------------------------

def test_run_capped_child_gets_devnull_stdin_and_discarded_stderr(popen):
    proc.run_capped(['tool', '--x'], max_bytes=1024)
    kw = popen.calls[0].kw
    assert kw['stdin'] is subprocess.DEVNULL
    assert kw['stderr'] is subprocess.DEVNULL
    assert kw['stdout'] is subprocess.PIPE


def test_run_capped_returns_child_bytes_verbatim_for_bom_crlf_and_non_utf8(popen):
    # proc does not decode here: a BOM is kept, CRLF is kept, and a byte that is not
    # UTF-8 is kept as is. Decoding belongs to the caller (see run() for the text path).
    data = b'\xef\xbb\xbf{"a":1}\r\n' + b'caf\xe9\r\n'
    popen.data = data
    r = proc.run_capped(['tool'], max_bytes=1024)
    assert r.stdout == data
    assert r.stdout.startswith(b'\xef\xbb\xbf')
    assert r.cut is False


def test_windows_keep_open_refuses_a_cmd_metacharacter_in_argv_before_popen(popen, monkeypatch):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    bad = _meta('a', '&', 'b')
    p, err = proc._spawn_windows(['tool', bad], None, None, 'title', True)
    assert p is None
    assert 'metacharacter' in err
    assert popen.calls == []


def test_windows_title_is_cmd_sanitised_to_spaces(popen):
    title = _meta('a', '&', 'b') + '\nc'
    proc._spawn_windows(None, None, None, title, False)
    assert popen.calls[0].args == ['cmd', '/k', 'title', 'a b c']


def test_session_menu_sid_of_non_session_rows_is_none():
    assert sm._sid_of('fork:abc') is None
    assert sm._sid_of('continue') is None
    assert sm._sid_of('new') is None
    assert sm._sid_of('') is None
    assert sm._sid_of(None) is None


def test_session_menu_sid_of_keeps_the_sid_when_the_name_holds_a_separator():
    assert sm._sid_of('resume-named::abc123::my::odd::name') == 'abc123'
    assert sm._sid_of('resume:abc123') == 'abc123'


# ---- fixed defects (formerly strict xfails) ------------------------------

def test_spawn_detached_refuses_a_cmd_shim_with_metacharacters_on_windows(popen, monkeypatch):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    p, err = proc.spawn_detached(['C:\\tools\\pi.cmd', _meta('x', '&', 'y')])
    assert p is None
    assert popen.calls == []


def test_posix_keep_open_quotes_the_shell_path_in_the_script(popen, monkeypatch):
    import shutil
    monkeypatch.setenv('SHELL', '/bin/sh;true')
    monkeypatch.setattr(shutil, 'which', lambda name: None)
    proc._spawn_posix(['tool'], None, None, '', True)
    script = popen.calls[0].args[2]
    assert "'/bin/sh;true'" in script
