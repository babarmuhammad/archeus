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

Strict xfails (open defects):
 A. proc.py:65-66    run: a non-string program (None) raises TypeError from os.path.dirname
                     outside the try, instead of answering None. Reachable only if a caller
                     passes an unresolved exe; no such caller was audited.
 B. proc.py:393-401  spawn_detached (Windows): a .cmd/.bat target with cmd metacharacters in
                     its arguments is spawned, though _spawn_windows refuses the same case
                     (proc.py:681). Latent: the callers seen (versions.py:527, proc.py:571)
                     pass a `py -m` argv or caller-supplied after-commands, not a shim with
                     user text.
 C. proc.py:702      _spawn_posix keep_open: $SHELL is spliced into the `sh -c` script
                     unquoted, while the argv words are shlex-quoted. Low severity (SHELL is
                     the user's own environment).
 D. proc.py:686      _spawn_windows keep_open with an empty argv: a trailing '&&' with no
                     command reaches cmd. Latent: no caller seen passes an empty argv.
 E. proc.py:114-115  run_capped: a negative max_bytes is accepted, the child is spawned and
                     then terminated with cut True. Should refuse before spawning.

Seams: subprocess.Popen and subprocess.run are replaced by recorders; proc.WINDOWS and
shutil.which are set per test; SHELL and TERMINAL are set through monkeypatch. HOME,
USERPROFILE and CLAUDE_CONFIG_DIR point under tmp_path. No process is started and no
network is touched.
"""

import io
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
def popen(monkeypatch):
    _Rec.calls = []
    _Rec.data = b''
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


# ---- strict xfails -------------------------------------------------------

@pytest.mark.xfail(strict=True,
                   reason='claude_sessions/proc.py:65-66 run: a non-string program raises '
                          'TypeError from os.path.dirname outside the try, not None')
def test_run_answers_none_for_a_non_string_program():
    assert proc.run([None, '--version']) is None


@pytest.mark.xfail(strict=True,
                   reason='claude_sessions/proc.py:393-401 spawn_detached: a Windows .cmd/.bat '
                          'target with cmd metacharacters in argv is spawned; _spawn_windows '
                          'refuses the same case at proc.py:681')
def test_spawn_detached_refuses_a_cmd_shim_with_metacharacters_on_windows(popen, monkeypatch):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    p, err = proc.spawn_detached(['C:\\tools\\pi.cmd', _meta('x', '&', 'y')])
    assert p is None
    assert popen.calls == []


@pytest.mark.xfail(strict=True,
                   reason='claude_sessions/proc.py:702 _spawn_posix: $SHELL is spliced into the '
                          'sh -c script unquoted (the argv words are shlex-quoted)')
def test_posix_keep_open_quotes_the_shell_path_in_the_script(popen, monkeypatch):
    import shutil
    monkeypatch.setenv('SHELL', '/bin/sh;true')
    monkeypatch.setattr(shutil, 'which', lambda name: None)
    proc._spawn_posix(['tool'], None, None, '', True)
    script = popen.calls[0].args[2]
    assert "'/bin/sh;true'" in script


@pytest.mark.xfail(strict=True,
                   reason='claude_sessions/proc.py:686 _spawn_windows: keep_open with an empty '
                          'argv builds a trailing "&&" with no command after it')
def test_windows_keep_open_with_empty_argv_does_not_end_on_and_and(popen):
    proc._spawn_windows([], None, None, 'title', True)
    assert popen.calls[0].args[-1] != '&&'


@pytest.mark.xfail(strict=True,
                   reason='claude_sessions/proc.py:114-115 run_capped: a negative max_bytes '
                          'spawns the child, then terminates it with cut True')
def test_run_capped_refuses_a_negative_cap_before_spawning(popen):
    with pytest.raises(ValueError):
        proc.run_capped(['tool'], max_bytes=-1)
    assert popen.calls == []
