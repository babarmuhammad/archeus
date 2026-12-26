"""T-1839 · probes for claude_sessions/proc.py branches no other test pins.

Source lines are read at the pv20-fxu3 worktree tip:
 1. 134, 150-151  remote_url_ok: plain remotes pass; ext::, fd::, file://, option-shaped
                  and path-shaped strings are refused; a Unicode lookalike scheme is refused;
                  userinfo is not policed; surrounding whitespace is trimmed.
 2. 134, 150-151  remote_url_ok: strict xfails. The regex has no end anchor and checks only
                  the first character after the scheme, so embedded whitespace, newline and
                  NUL pass, and an option-shaped host after the scheme passes.
 3. 161-192       pid_alive (POSIX): wrong-typed pids (None, text, NaN, inf, lists, bytes-like
                  numerals) answer False or coerce as int() does, and os.kill failures answer
                  None or True as the branches say.
 4. 184-192, 304-320  _zombie: a Z state answers False; /proc missing falls to `ps -o stat=`.
 5. 166-183       pid_alive (Windows): OpenProcess returning 0 is False and the exit code is
                  never read.
 6. 204-249       process_create_time: the /proc field 22 is read past a comm holding spaces
                  and ')'; a zombie is None; the darwin branch returns the libproc value.
 7. 258-267       process_started_at: POSIX btime plus ticks; missing /proc/stat is None.
 8. 210-229       process_create_time (Windows): FILETIME high and low words combine; a failed
                  GetProcessTimes or an exited process is None.
 9. 336-354       kill_pid_tree: a POSIX group leader is signalled with killpg; a failing
                  getpgid answers False; Windows runs taskkill and reports its return code.
10. 60-82         run: a bare name PATH does not hold is never run; keyword arguments are
                  pinned; an argument with a directory part skips the lookup; check and
                  exceptions answer None.
11. 85-90         git: stdout on success, None on failure or absence.
12. 662-687       _spawn_windows: a shim refuses any cmd metacharacter in its arguments; a
                  direct exe passes its argv list through unchanged; a failing Popen answers
                  (None, str).
13. 609-641       which: empty PATH entries, a file where a directory should be, PATHEXT with
                  empty entries, a name that already carries a PATHEXT suffix, the empty name,
                  and a trailing separator in avoid.
14. 432-440, 443-475  _is_locked / free_locked / restore_locked: unlocked, missing and None
                  paths are skipped; leftovers are removed; an os.replace failure is reported
                  and nothing is recorded; restore keeps the file pip wrote.
15. 407-430       python_exe: pythonw.exe maps to a sibling python.exe only when it exists;
                  every other name comes back unchanged.
16. 357-404       spawn_detached: an unreadable stdin_path refuses the spawn; an uncreatable
                  log folder falls back to DEVNULL; a failing Popen closes both files; Windows
                  picks the detached or hidden console flags.
17. 495-566       wait_and_run: a wrong-typed or zero pid skips the wait; pid_alive None stops
                  the wait; expiry skips the install; a failure restores the aside files; the
                  after commands run only on success.
 18. 133-134, 150-151 remote_url_ok strict xfails: see item 2.
 19. 478-480      _aside_siblings: strict xfail. The unescaped path goes to glob.glob, so a
                  bracket in a directory name matches a sibling directory and its leftovers are
                  removed.

Seams: subprocess.Popen and subprocess.run are replaced by recorders; os.kill, os.killpg,
os.getpgid, os.sysconf and os.replace are replaced where a branch needs them; builtins.open
is wrapped so that only the literal /proc paths the module reads are answered from memory,
everything else goes to the real open; ctypes.windll, ctypes.byref and ctypes.wintypes are
replaced for the Windows branches; proc.WINDOWS, proc.sys, proc.which, proc.run and the
other module helpers are set per test. No process is started, signalled or killed, no socket
is opened, and nothing under the real home or any Claude config folder is read.
"""

import builtins
import ctypes
import io
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from claude_sessions import proc  # noqa: E402


def _exe(name):
    return name + '.exe'


def _make_exe(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('')
    path.chmod(0o755)


def _stat_line(state='S', start=9001):
    tokens = [state] + ['0'] * 18 + [str(start)]
    return '77 (we ird) x) ' + ' '.join(tokens) + '\n'


def _fake_files(monkeypatch, files):
    real_open = builtins.open

    def fake_open(file, *args, **kw):
        key = os.fspath(file) if isinstance(file, (str, bytes, os.PathLike)) else None
        if key in files:
            value = files[key]
            if isinstance(value, Exception):
                raise value
            return io.StringIO(value)
        return real_open(file, *args, **kw)

    monkeypatch.setattr(builtins, 'open', fake_open)


def _posix(monkeypatch):
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, '_zombie', lambda pid: False)


class _Kernel32:
    def __init__(self, exit_codes=(259,), open_handle=1234, process_times=None):
        self.exit_codes = list(exit_codes)
        self.open_handle = open_handle
        self.process_times = process_times
        self.closed = []
        self.exit_code_reads = 0

    def OpenProcess(self, access, inherit, pid):
        return self.open_handle

    def GetExitCodeProcess(self, handle, ref):
        self.exit_code_reads += 1
        ref.value = self.exit_codes.pop(0)
        return 1

    def WaitForSingleObject(self, handle, timeout):
        return 0x102                                   # WAIT_TIMEOUT: still running

    def GetProcessTimes(self, handle, c, e, k, u):
        if self.process_times is None:
            return 0
        c.dwLowDateTime, c.dwHighDateTime = self.process_times
        return 1

    def CloseHandle(self, handle):
        self.closed.append(handle)
        return 1


def _windows(monkeypatch, kernel32):
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(kernel32=kernel32), raising=False)
    monkeypatch.setattr(ctypes, 'byref', lambda obj: obj)


class _FileTime:
    def __init__(self):
        self.dwLowDateTime = 0
        self.dwHighDateTime = 0


# ── remote_url_ok ────────────────────────────────────────────

@pytest.mark.parametrize('url', [
    'https://github.com/o/r.git',
    'ssh://git@h/r',
    'git@h:o/r.git',
])
def test_plain_remotes_in_the_allowlist_pass(url):
    """Lines 134 and 150-151: each allowed scheme or scp form passes (T-9021.F8:
    http:// and git:// are no longer in the allowlist)."""
    assert proc.remote_url_ok(url)


@pytest.mark.parametrize('url', [
    'ext::sh -c touch${IFS}x',
    'fd::17',
    'file:///etc/passwd',
    '--upload-pack=touch x',
    '-oProxyCommand=x',
    '/srv/repo',
    'C:\\repo',
    'ftp://h/r',
    'git@[::1]:r',
    'https://',
    '',
])
def test_transport_tricks_and_option_shapes_are_refused(url):
    """Lines 134 and 150-151: ext::, fd::, file://, a leading '-' and paths are not
    in the scheme allowlist, so they never reach git."""
    assert not proc.remote_url_ok(url)


@pytest.mark.parametrize('url', [
    '\u04bbttps://h/r',
    '\uff48ttps://h/r',
    'https\uff1a//h/r',
])
def test_unicode_lookalike_schemes_are_refused(url):
    """Lines 134 and 150-151: the scheme match is literal ASCII, so a Cyrillic h or a
    fullwidth colon does not pass for https://."""
    assert not proc.remote_url_ok(url)


def test_userinfo_is_accepted_as_written_characterization():
    """Lines 134 and 150-151: the validator does not police userinfo, so a credential in
    the URL passes. Pinned as the current behaviour; whether to refuse it is an owner
    decision, not a regression."""
    assert proc.remote_url_ok('https://user:tok@h/r')


def test_surrounding_whitespace_is_trimmed_before_the_match():
    """Lines 150-151: strip() runs first, so padding around a valid URL does not matter."""
    assert proc.remote_url_ok('\thttps://h/r\n')
    assert not proc.remote_url_ok(b'https://h/r')


@pytest.mark.parametrize('url', [
    'https://h/r\n--upload-pack=x',
    'https://h/r --upload-pack=x',
    'https://h/r\x00x',
    'ssh://h/a b',
])
def test_embedded_whitespace_or_control_characters_are_refused(url):
    """Lines 134, 150-151: a URL with an inner space, newline or NUL is not a URL, and
    the allowlist is supposed to be the whole fix."""
    assert not proc.remote_url_ok(url)


@pytest.mark.parametrize('url', [
    'ssh://-oProxyCommand=x',
    'ssh://h@-x/r',
    'git@-x:r',
])
def test_option_shaped_hosts_are_refused(url):
    """Lines 134, 150-151: a host that looks like a command-line option is refused before
    git sees it."""
    assert not proc.remote_url_ok(url)


# ── pid_alive ────────────────────────────────────────────────

@pytest.mark.parametrize('pid', [None, 'abc', float('nan'), float('inf'), [], {}])
def test_pid_alive_answers_false_for_pids_that_do_not_coerce(monkeypatch, pid):
    """Lines 160-163: int() raises for these, and the except answers False before any
    signal is sent."""
    _posix(monkeypatch)
    monkeypatch.setattr(os, 'kill', lambda *a: pytest.fail('os.kill reached'))
    assert proc.pid_alive(pid) is False


def test_pid_alive_coerces_numeric_text_floats_and_bools_the_way_int_does(monkeypatch):
    """Lines 160-166, 184-186: ' 42 ' is 42, 42.9 is 42 and True is 1, so the signal
    goes to the coerced pid."""
    _posix(monkeypatch)
    sent = []
    monkeypatch.setattr(os, 'kill', lambda pid, sig: sent.append((pid, sig)))
    assert proc.pid_alive(' 42 ') is True
    assert proc.pid_alive(42.9) is True
    assert proc.pid_alive(True) is True
    assert sent == [(42, 0), (42, 0), (1, 0)]


def test_pid_alive_answers_none_for_an_os_error_that_is_not_a_lookup(monkeypatch):
    """Lines 184-192: an OSError other than ProcessLookupError or PermissionError means
    cannot tell, so the caller falls back to age."""
    _posix(monkeypatch)

    def refuse(pid, sig):
        raise OSError(22, 'invalid argument')
    monkeypatch.setattr(os, 'kill', refuse)
    assert proc.pid_alive(4242) is None


def test_pid_alive_answers_none_when_the_pid_overflows_the_signal_call(monkeypatch):
    """Lines 191-192: an OverflowError from os.kill is the generic except, not a crash."""
    _posix(monkeypatch)

    def overflow(pid, sig):
        raise OverflowError('pid too large')
    monkeypatch.setattr(os, 'kill', overflow)
    assert proc.pid_alive(2 ** 70) is None


def test_zombie_by_proc_state_is_not_alive(monkeypatch):
    """Lines 184-186, 304-313: the os.kill succeeds, but a Z state in /proc says exited."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: None)
    _fake_files(monkeypatch, {'/proc/4242/stat': _stat_line('Z')})
    assert proc.pid_alive(4242) is False
    _fake_files(monkeypatch, {'/proc/4242/stat': _stat_line('S')})
    assert proc.pid_alive(4242) is True


def test_zombie_without_proc_asks_ps_for_the_state(monkeypatch):
    """Lines 314-320: no /proc (macOS and BSD) sends `ps -o stat= -p<pid>`, attached as
    one element, and a Z in its answer is a zombie. A failing ps is not a zombie."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    no_proc = FileNotFoundError('no /proc')
    _fake_files(monkeypatch, {'/proc/9/stat': no_proc})
    seen = []

    def ps(argv, **kw):
        seen.append(argv)
        return SimpleNamespace(stdout='Z+\n')
    monkeypatch.setattr(subprocess, 'run', ps)
    assert proc._zombie(9) is True
    assert seen == [['ps', '-o', 'stat=', '-p9']]

    def broken(argv, **kw):
        raise OSError('no ps')
    monkeypatch.setattr(subprocess, 'run', broken)
    assert proc._zombie(9) is False


# ── pid_alive / process_create_time on Windows ───────────────

def test_windows_open_failure_is_not_alive_and_reads_no_exit_code(monkeypatch):
    """Lines 167-172: OpenProcess returning 0 is False; the exit code is never asked."""
    k32 = _Kernel32(open_handle=0)
    _windows(monkeypatch, k32)
    assert proc.pid_alive(1234) is False
    assert k32.exit_code_reads == 0 and k32.closed == []


def test_windows_failed_exit_code_query_is_not_alive_and_still_closes(monkeypatch):
    """Lines 177-181: GetExitCodeProcess failing returns False, and the handle is closed."""
    class Refuses(_Kernel32):
        def GetExitCodeProcess(self, handle, ref):
            return 0
    k32 = Refuses()
    _windows(monkeypatch, k32)
    assert proc.pid_alive(1234) is False
    assert k32.closed == [1234]


def test_windows_process_create_time_combines_the_two_filetime_words(monkeypatch):
    """Lines 210-225: the 64-bit creation time is high<<32 | low."""
    monkeypatch.setattr(ctypes, 'wintypes', SimpleNamespace(FILETIME=_FileTime), raising=False)
    k32 = _Kernel32(process_times=(5, 1))
    _windows(monkeypatch, k32)
    assert proc.process_create_time(1234) == (1 << 32) | 5
    assert k32.closed == [1234]


def test_windows_process_create_time_is_none_when_times_fail_or_it_exited(monkeypatch):
    """Lines 220-224: an exited process or a failed GetProcessTimes gives None."""
    monkeypatch.setattr(ctypes, 'wintypes', SimpleNamespace(FILETIME=_FileTime), raising=False)
    _windows(monkeypatch, _Kernel32(exit_codes=(0,), process_times=(5, 1)))
    assert proc.process_create_time(1234) is None
    _windows(monkeypatch, _Kernel32(exit_codes=(259,), process_times=None))
    assert proc.process_create_time(1234) is None


# ── process_create_time / process_started_at on POSIX ───────

def test_posix_start_time_is_field_22_past_a_comm_with_spaces_and_parens(monkeypatch):
    """Lines 230-238: the stat line is split after the last ')', so a comm such as
    `we ird) x` does not shift field 22."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, '_zombie', lambda pid: False)
    monkeypatch.setattr(proc, 'sys', SimpleNamespace(platform='linux'))
    _fake_files(monkeypatch, {'/proc/77/stat': _stat_line('S', 9001)})
    assert proc.process_create_time(77) == 9001


def test_posix_zombie_has_no_create_time(monkeypatch):
    """Lines 230-231: a zombie answers None, so kill_pid_tree refuses it."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, '_zombie', lambda pid: True)
    assert proc.process_create_time(77) is None


def test_darwin_create_time_comes_from_libproc_and_converts_to_seconds(monkeypatch):
    """Lines 232-233, 260-261: on darwin the libproc value is returned, and
    process_started_at divides microseconds by 1e6."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, '_zombie', lambda pid: False)
    monkeypatch.setattr(proc, 'sys', SimpleNamespace(platform='darwin'))
    monkeypatch.setattr(proc, '_darwin_start_time', lambda pid: 2_500_000)
    assert proc.process_create_time(77) == 2_500_000
    assert proc.process_started_at(77) == pytest.approx(2.5)
    monkeypatch.setattr(proc, '_darwin_start_time', lambda pid: None)
    assert proc.process_started_at(77) is None


def test_posix_started_at_adds_ticks_to_boot_time(monkeypatch):
    """Lines 262-265: btime plus start ticks divided by SC_CLK_TCK."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'sys', SimpleNamespace(platform='linux'))
    monkeypatch.setattr(os, 'sysconf', lambda name: 100, raising=False)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 500)
    _fake_files(monkeypatch, {'/proc/stat': 'cpu  1 2 3\nbtime 1000\n'})
    assert proc.process_started_at(77) == pytest.approx(1005.0)


def test_posix_started_at_is_none_without_proc_stat(monkeypatch):
    """Lines 266-267: no /proc/stat means no boot time, so None rather than a guess."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'sys', SimpleNamespace(platform='linux'))
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 500)
    _fake_files(monkeypatch, {'/proc/stat': FileNotFoundError('no proc')})
    assert proc.process_started_at(77) is None


# ── kill_pid_tree ────────────────────────────────────────────

def test_kill_pid_tree_signals_the_group_when_the_pid_leads_it(monkeypatch):
    """Lines 347-349: a process that leads its own group gets killpg(pid, 15)."""
    sent = []
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 77)
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)   # the TERM landed: pid is gone
    monkeypatch.setattr(os, 'getpgid', lambda pid: pid, raising=False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: sent.append(('pid', pid, sig)))
    monkeypatch.setattr(os, 'killpg', lambda pgid, sig: sent.append(('pgid', pgid, sig)),
                        raising=False)
    assert proc.kill_pid_tree(4242, 77) is True
    assert sent == [('pgid', 4242, 15)]


def test_kill_pid_tree_answers_false_when_the_group_lookup_fails(monkeypatch):
    """Lines 353-354: getpgid raising (the process vanished) answers False, no signal."""
    sent = []
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 77)

    def gone(pid):
        raise ProcessLookupError(pid)
    monkeypatch.setattr(os, 'getpgid', gone, raising=False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: sent.append(pid))
    assert proc.kill_pid_tree(4242, 77) is False
    assert sent == []


def test_kill_pid_tree_on_windows_reports_the_taskkill_return_code(monkeypatch):
    """Lines 343-346: taskkill /F /T /PID <pid> runs, and its return code decides."""
    calls = []
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: 77)

    def taskkill(argv, **kw):
        calls.append(argv)
        return SimpleNamespace(returncode=0 if len(calls) == 1 else 128)
    monkeypatch.setattr(subprocess, 'run', taskkill)
    assert proc.kill_pid_tree(4242, 77) is True
    assert proc.kill_pid_tree(4242, 77) is False
    assert calls == [['taskkill', '/F', '/T', '/PID', '4242']] * 2


def test_kill_pid_tree_accepts_a_text_pid_and_signals_the_int(monkeypatch):
    """Lines 336-341: the create-time check gets the pid as given, the kill gets int(pid)."""
    sent = []
    monkeypatch.setattr(proc, 'WINDOWS', False)
    seen = []

    def create_time(pid):
        seen.append(pid)
        return 77
    monkeypatch.setattr(proc, 'process_create_time', create_time)
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: False)   # the TERM landed: pid is gone
    monkeypatch.setattr(os, 'getpgid', lambda pid: 99, raising=False)
    monkeypatch.setattr(os, 'kill', lambda pid, sig: sent.append((pid, sig)))
    assert proc.kill_pid_tree('4242', 77) is True
    assert seen == ['4242'] and sent == [(4242, 15)]


# ── run and git ──────────────────────────────────────────────

def test_run_refuses_a_bare_name_path_does_not_hold_and_checks_the_avoided_cwd(monkeypatch, tmp_path):
    """Lines 65-71: a bare program name goes through which(avoid=[cwd]); no hit is None,
    and Popen is never called."""
    seen = {}

    def which(name, path=None, avoid=()):
        seen['avoid'] = list(avoid)
        return None
    monkeypatch.setattr(proc, 'which', which)
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: pytest.fail('a bare name was run'))
    assert proc.run(['git', 'status'], cwd=str(tmp_path)) is None
    assert seen['avoid'] == [str(tmp_path)]


def test_run_passes_the_resolved_program_and_the_pinned_decoding(monkeypatch, tmp_path):
    """Lines 72-82: the resolved absolute program replaces the bare name; decoding is utf-8
    with errors ignored; the console flag is the no-window one; stdin defaults to DEVNULL."""
    kw_seen = {}
    monkeypatch.setattr(proc, 'which', lambda name, path=None, avoid=(): '/bin/git')
    monkeypatch.setattr(subprocess, 'Popen', _fake_popen(kw_seen, 'ok', ''))
    r = proc.run(['git', 'status'], cwd=str(tmp_path), timeout=3)
    assert r.stdout == 'ok'
    assert kw_seen['argv'] == ['/bin/git', 'status']
    assert kw_seen['encoding'] == 'utf-8' and kw_seen['errors'] == 'ignore'
    assert kw_seen['text'] is True
    assert kw_seen['creationflags'] == proc.no_window_flags
    assert kw_seen['stdin'] is subprocess.DEVNULL and kw_seen['input'] is None


def test_run_hands_stdin_as_input_and_not_as_a_stream(monkeypatch):
    """Lines 73-77: a given stdin becomes input=, and the stdin stream is None."""
    kw_seen = {}
    monkeypatch.setattr(subprocess, 'Popen', _fake_popen(kw_seen, '', ''))
    proc.run(['bin/tool', 'x'], stdin='prompt')
    assert kw_seen['input'] == 'prompt' and kw_seen['stdin'] is subprocess.PIPE


def test_run_does_no_lookup_for_a_path_qualified_program(monkeypatch):
    """Lines 65-66: a program with a directory part skips which() entirely."""
    monkeypatch.setattr(proc, 'which', lambda *a, **k: pytest.fail('which was consulted'))
    monkeypatch.setattr(subprocess, 'Popen', _fake_popen({}, '', ''))
    assert proc.run(['bin/tool', 'x']).returncode == 0


def test_run_with_check_returns_none_on_nonzero_and_on_exceptions(monkeypatch):
    """Lines 78-82: check=True with a nonzero return answers None; an exception from
    Popen answers None rather than raising."""
    monkeypatch.setattr(subprocess, 'Popen', _fake_popen({}, '', '', returncode=2))
    assert proc.run(['/bin/tool'], check=True) is None
    assert proc.run(['/bin/tool']).returncode == 2

    def boom(argv, **kw):
        raise OSError('no such program')
    monkeypatch.setattr(subprocess, 'Popen', boom)
    assert proc.run(['/bin/tool']) is None


def _fake_popen(seen, out, err, returncode=0):
    """A Popen stand-in: records its argv and keywords, and answers communicate()."""
    class _P:
        stdin = stdout = stderr = None      # proc._close_pipes reads all three after communicate()

        def __init__(self, argv, **kw):
            seen.update(kw, argv=argv, input=None)
            self.returncode = returncode

        def communicate(self, input=None):
            seen['input'] = input
            return out, err

        def poll(self):
            return self.returncode
    return _P


def test_git_is_stdout_on_success_and_none_on_failure_or_absence(monkeypatch):
    """Lines 85-90: git answers its stdout on rc 0, None on a nonzero rc and None when
    run itself gave up."""
    answers = [SimpleNamespace(returncode=0, stdout='abc\n'),
               SimpleNamespace(returncode=1, stdout='x'),
               None]
    monkeypatch.setattr(proc, 'run', lambda argv, cwd, env=None, timeout=15: answers.pop(0))
    assert proc.git(['rev-parse', 'HEAD'], '/w') == 'abc\n'
    assert proc.git(['status'], '/w') is None
    assert proc.git(['status'], '/w') is None


# ── _spawn_windows ───────────────────────────────────────────

@pytest.mark.parametrize('bad', ['a"b', 'a%PATH%', 'a!b', 'a^b', 'a&b', 'a|b', 'a<b', 'a>b',
                                 'a\x01b'])
def test_a_shim_refuses_any_cmd_metacharacter_in_its_arguments(monkeypatch, bad):
    """Lines 674-676: a .cmd shim goes through cmd.exe, so every argument must be free of
    the metacharacter set; the spawn is refused and nothing is started."""
    started = []
    monkeypatch.setattr(subprocess, 'Popen', lambda cmd, **kw: started.append(cmd))
    p, err = proc._spawn_windows([r'C:\bin\pi.cmd', bad], None, None, '', False)
    assert p is None and 'metacharacter' in err and started == []


def test_a_direct_exe_passes_its_argv_list_through_unchanged(monkeypatch):
    """Lines 677-685, 682: a direct exe is started without cmd, so metacharacters in its
    arguments are not refused and the list reaches Popen as given."""
    seen = {}

    class FakePopen:
        def __init__(self, cmd, **kw):
            seen['cmd'] = cmd
            seen.update(kw)
    monkeypatch.setattr(subprocess, 'Popen', FakePopen)
    argv = [r'C:\bin\claude.exe', 'say "hi" & exit', 'dir\\', '']
    p, err = proc._spawn_windows(argv, None, None, '', False)
    assert err == '' and seen['cmd'] == argv
    assert seen['creationflags'] == proc.new_console_flags


def test_a_failing_popen_answers_none_with_its_message(monkeypatch):
    """Lines 683-687: Popen raising answers (None, str(e)) and does not propagate."""
    def refuse(cmd, **kw):
        raise OSError('access denied')
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    p, err = proc._spawn_windows([r'C:\bin\claude.exe'], None, None, '', False)
    assert p is None and err == 'access denied'


# ── which ────────────────────────────────────────────────────

def test_which_skips_empty_path_entries_and_finds_the_name_in_a_later_one(monkeypatch, tmp_path):
    """Lines 629-632, 632: an empty entry from a leading or trailing separator is skipped."""
    _make_exe(tmp_path / 'claude')
    monkeypatch.setattr(proc, 'WINDOWS', False)
    hit = proc.which('claude', path=os.pathsep.join(['', str(tmp_path), '']))
    assert hit is not None and os.path.dirname(hit) == str(tmp_path)


def test_which_treats_a_file_entry_as_a_directory_to_skip(monkeypatch, tmp_path):
    """Lines 637-640: a PATH entry that is a file rather than a folder yields no hit and
    no error."""
    blocker = tmp_path / 'blocker'
    blocker.write_text('')
    monkeypatch.setattr(proc, 'WINDOWS', False)
    assert proc.which('claude', path=str(blocker)) is None


def test_which_on_windows_uses_only_the_non_empty_pathext_entries(monkeypatch, tmp_path):
    """Lines 621-625: PATHEXT ';;.EXE;' means only .exe is tried, so a .bat sibling is
    not found."""
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setenv('PATHEXT', ';;.EXE;')
    _make_exe(tmp_path / 'tool.bat')
    assert proc.which('tool', path=str(tmp_path)) is None
    _make_exe(tmp_path / 'tool.exe')
    assert os.path.basename(proc.which('tool', path=str(tmp_path))) == 'tool.exe'


def test_which_on_windows_with_no_pathext_tries_the_default_extensions(monkeypatch, tmp_path):
    """Lines 623-624: an empty PATHEXT falls back to .com .exe .bat .cmd."""
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setenv('PATHEXT', '')
    _make_exe(tmp_path / 'pi.cmd')
    assert os.path.basename(proc.which('pi', path=str(tmp_path))) == 'pi.cmd'


def test_which_does_not_append_an_extension_to_a_name_that_already_has_one(monkeypatch, tmp_path):
    """Lines 625, 638: a name that already ends in a PATHEXT suffix is looked up as is."""
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setenv('PATHEXT', '.exe')
    _make_exe(tmp_path / 'claude.EXE')
    assert os.path.basename(proc.which('claude.EXE', path=str(tmp_path))) == 'claude.EXE'


def test_which_answers_none_for_the_empty_name(monkeypatch, tmp_path):
    """Lines 618-640: an empty name never resolves to a directory."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    assert proc.which('', path=str(tmp_path)) is None


@pytest.mark.skipif(os.name == 'nt', reason='POSIX execute bit is not checked on Windows')
def test_which_on_posix_skips_a_file_without_the_execute_bit(monkeypatch, tmp_path):
    """Lines 639: os.access(X_OK) is the test, so a file without the bit is not a hit."""
    monkeypatch.setattr(proc, 'WINDOWS', False)
    (tmp_path / 'claude').write_text('')
    (tmp_path / 'claude').chmod(0o644)
    assert proc.which('claude', path=str(tmp_path)) is None


def test_which_avoid_matches_a_trailing_separator_spelling(monkeypatch, tmp_path):
    """Lines 627, 635: avoid is normalised before the comparison, so a workspace given
    with a trailing separator is still avoided."""
    ws = tmp_path / 'ws'
    _make_exe(ws / _exe('claude'))
    monkeypatch.setattr(proc, 'WINDOWS', False)
    assert proc.which('claude', path=str(ws), avoid=[str(ws) + os.sep]) is None


def test_which_with_no_path_argument_searches_the_interpreter_folder_last(monkeypatch, tmp_path):
    """Lines 629-631: with the default path the running interpreter's folder is searched
    after PATH, so a PATH hit wins and an interpreter-only copy is still found."""
    interp_dir = tmp_path / 'py'
    _make_exe(interp_dir / 'claude')
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(sys, 'executable', str(interp_dir / 'python'))
    monkeypatch.setenv('PATH', str(tmp_path / 'empty'))
    assert proc.which('claude') == str(interp_dir / 'claude')


# ── free_locked / restore_locked / python_exe ────────────────

def test_free_locked_leaves_unlocked_missing_and_empty_entries_alone(monkeypatch, tmp_path):
    """Lines 457-460: only a file that exists and is locked is moved; None and '' are
    skipped without a check."""
    free = tmp_path / 'free.exe'
    free.write_text('')
    monkeypatch.setattr(proc, '_is_locked', lambda path: False)
    moved = proc.free_locked([str(free), str(tmp_path / 'gone.exe'), None, ''], out=lambda m: None)
    assert moved == [] and free.exists()


def test_free_locked_moves_a_locked_file_aside_and_drops_old_leftovers(monkeypatch, tmp_path):
    """Lines 461-474: leftovers of an earlier update are removed, the locked file moves to
    <path>.old-<n>, and the pair is returned for a restore."""
    target = tmp_path / 'archeus.exe'
    target.write_text('new')
    leftover = tmp_path / 'archeus.exe.old-1'
    leftover.write_text('stale')
    monkeypatch.setattr(proc, '_is_locked', lambda path: True)
    msgs = []
    moved = proc.free_locked([str(target)], out=msgs.append)
    assert not leftover.exists() and not target.exists()
    assert len(moved) == 1 and moved[0][1] == str(target)
    assert os.path.exists(moved[0][0]) and moved[0][0].startswith(str(target) + '.old-')
    assert msgs == ['moved aside (in use): ' + str(target)]


def test_free_locked_reports_a_failed_move_and_records_nothing(monkeypatch, tmp_path):
    """Lines 468-473: an os.replace failure is reported with the path and not recorded."""
    target = tmp_path / 'archeus.exe'
    target.write_text('x')
    monkeypatch.setattr(proc, '_is_locked', lambda path: True)
    real_replace = os.replace

    def refuse(src, dst):
        if '.old-' in str(dst):
            raise PermissionError('sharing violation')
        return real_replace(src, dst)
    monkeypatch.setattr(os, 'replace', refuse)
    msgs = []
    assert proc.free_locked([str(target)], out=msgs.append) == []
    assert msgs[0].startswith('could not move ' + str(target) + ' aside: ')
    assert target.exists()


def test_restore_locked_keeps_the_file_pip_wrote_and_restores_the_rest(tmp_path):
    """Lines 485-492: a path that exists again is pip's new file and is left alone; a
    missing path gets its aside copy back."""
    kept_aside = tmp_path / 'a.exe.old-1'
    kept_aside.write_text('old')
    kept_path = tmp_path / 'a.exe'
    kept_path.write_text('new from pip')
    back_aside = tmp_path / 'b.exe.old-1'
    back_aside.write_text('old b')
    back_path = tmp_path / 'b.exe'
    msgs = []
    proc.restore_locked([(str(kept_aside), str(kept_path)), (str(back_aside), str(back_path))],
                        out=msgs.append)
    assert kept_path.read_text() == 'new from pip' and kept_aside.exists()
    assert back_path.read_text() == 'old b' and not back_aside.exists()
    assert msgs == ['restored: ' + str(back_path)]


def test_leftover_cleanup_stays_inside_the_locked_files_folder(monkeypatch, tmp_path):
    """Lines 462-466, 478-480: a cleanup of one folder's leftovers must not touch another
    folder's files, whatever brackets its name carries."""
    locked_dir = tmp_path / 'a[1]'
    other_dir = tmp_path / 'a1'
    locked_dir.mkdir()
    other_dir.mkdir()
    (locked_dir / 'archeus.exe').write_text('new')
    other_leftover = other_dir / 'archeus.exe.old-1'
    other_leftover.write_text('not ours')
    monkeypatch.setattr(proc, '_is_locked', lambda path: True)
    proc.free_locked([str(locked_dir / 'archeus.exe')], out=lambda m: None)
    assert other_leftover.exists()


def test_python_exe_maps_pythonw_to_a_sibling_python_only_when_it_exists(monkeypatch, tmp_path):
    """Lines 424-430: pythonw.exe becomes python.exe beside it when that file exists, and
    otherwise the original name comes back."""
    pythonw = tmp_path / 'pythonw.exe'
    monkeypatch.setattr(sys, 'executable', str(pythonw))
    assert proc.python_exe() == str(pythonw)
    (tmp_path / 'python.exe').write_text('')
    assert proc.python_exe() == str(tmp_path / 'python.exe')


def test_python_exe_leaves_other_names_and_an_empty_executable_alone(monkeypatch, tmp_path):
    """Lines 424-430: only a name starting pythonw is rewritten; an empty sys.executable
    comes back as an empty string."""
    monkeypatch.setattr(sys, 'executable', str(tmp_path / 'python.exe'))
    assert proc.python_exe() == str(tmp_path / 'python.exe')
    monkeypatch.setattr(sys, 'executable', '')
    assert proc.python_exe() == ''


# ── spawn_detached ───────────────────────────────────────────

def test_spawn_detached_refuses_an_unreadable_stdin_path(monkeypatch, tmp_path):
    """Lines 374-379: a stdin file that cannot be opened answers (None, message) and
    Popen is never called."""
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: pytest.fail('spawned'))
    p, err = proc.spawn_detached(['tool'], stdin_path=str(tmp_path / 'missing.txt'))
    assert p is None and err


def test_spawn_detached_hands_the_stdin_file_to_the_child_and_closes_it(monkeypatch, tmp_path):
    """Lines 374-377, 398-404: the child gets the opened stdin file, the parent closes it
    after Popen, and POSIX starts a new session."""
    prompt = tmp_path / 'prompt.txt'
    prompt.write_text('hello')
    seen = {}

    class FakePopen:
        def __init__(self, argv, **kw):
            seen.update(kw)
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(subprocess, 'Popen', FakePopen)
    p, err = proc.spawn_detached(['tool'], stdin_path=str(prompt))
    assert err == '' and p is not None
    assert seen['stdin'].name == str(prompt) and seen['stdin'].closed
    assert seen['start_new_session'] is True


def test_spawn_detached_falls_back_to_devnull_when_the_log_folder_cannot_be_made(monkeypatch, tmp_path):
    """Lines 380-386: a log whose folder cannot be created goes to DEVNULL and the child is
    still started."""
    seen = {}

    class FakePopen:
        def __init__(self, argv, **kw):
            seen.update(kw)
    monkeypatch.setattr(subprocess, 'Popen', FakePopen)

    def no_dir(path, exist_ok=False):
        raise OSError('read-only')
    monkeypatch.setattr(os, 'makedirs', no_dir)
    p, err = proc.spawn_detached(['tool'], log=str(tmp_path / 'sub' / 'up.log'))
    assert err == '' and seen['stdout'] is subprocess.DEVNULL


def test_spawn_detached_closes_both_files_when_popen_fails(monkeypatch, tmp_path):
    """Lines 394-404: a failing Popen answers (None, str(e)) and the log and stdin handles
    opened for it are closed in the finally."""
    prompt = tmp_path / 'prompt.txt'
    prompt.write_text('x')
    seen = {}

    def refuse(argv, **kw):
        seen.update(kw)
        raise OSError('spawn failed')
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    p, err = proc.spawn_detached(['tool'], log=str(tmp_path / 'up.log'),
                                 stdin_path=str(prompt))
    assert p is None and err == 'spawn failed'
    assert seen['stdin'].closed and seen['stdout'].closed


@pytest.mark.parametrize('hidden, expected', [(False, 'detached'), (True, 'hidden')])
def test_windows_detached_spawn_picks_the_console_flags_by_intent(monkeypatch, hidden, expected):
    """Lines 389-391: a worker gets the detached flags; a child that starts console
    programs gets the hidden-console flags. The constants are sentinels so the test
    means the same on every platform."""
    seen = {}

    class FakePopen:
        def __init__(self, argv, **kw):
            seen.update(kw)
    monkeypatch.setattr(proc, 'WINDOWS', True)
    monkeypatch.setattr(proc, 'detached_flags', 111)
    monkeypatch.setattr(proc, 'hidden_console_flags', 222)
    monkeypatch.setattr(subprocess, 'Popen', FakePopen)
    proc.spawn_detached(['tool'], hidden_console=hidden)
    assert seen['creationflags'] == {'detached': 111, 'hidden': 222}[expected]
    assert 'start_new_session' not in seen


# ── wait_and_run ─────────────────────────────────────────────

def _runner(monkeypatch, rc=0, stdout='', stderr=''):
    calls = []

    def fake_run(argv, timeout=None):
        calls.append(list(argv))
        return SimpleNamespace(returncode=rc, stdout=stdout, stderr=stderr)
    monkeypatch.setattr(proc, 'run', fake_run)
    return calls


@pytest.mark.parametrize('pid', ['abc', None, 0])
def test_wait_and_run_skips_the_wait_for_a_pid_that_is_not_a_process(monkeypatch, pid):
    """Lines 523-531: a text, None or zero pid becomes 0, so pid_alive is never asked and
    the command runs at once."""
    asked = []
    monkeypatch.setattr(proc, 'pid_alive', lambda p: asked.append(p) or False)
    calls = _runner(monkeypatch)
    assert proc.wait_and_run(pid, ['pipx', 'upgrade'], out=lambda m: None) == 0
    assert calls == [['pipx', 'upgrade']]
    assert asked == []


def test_wait_and_run_refuses_an_empty_command_before_waiting(monkeypatch):
    """Lines 527-528: an empty argv returns 2 before the wait and before any message."""
    asked = []
    monkeypatch.setattr(proc, 'pid_alive', lambda p: asked.append(p) or True)
    msgs = []
    assert proc.wait_and_run(1234, [], out=msgs.append) == 2
    assert asked == [] and msgs == []


def test_wait_and_run_stops_waiting_when_the_pid_cannot_be_read(monkeypatch):
    """Lines 532-533: pid_alive None is not True, so the wait ends and the command runs
    rather than hanging."""
    monkeypatch.setattr(proc, 'pid_alive', lambda p: None)
    calls = _runner(monkeypatch, rc=0)
    assert proc.wait_and_run(1234, ['pip', 'install'], out=lambda m: None) == 0
    assert calls == [['pip', 'install']]


def test_wait_and_run_skips_the_install_when_the_deadline_passes(monkeypatch):
    """Lines 534-537: a live process at the deadline means the command is not run at all,
    and the answer is 1."""
    monkeypatch.setattr(proc, 'pid_alive', lambda p: True)
    calls = _runner(monkeypatch)
    msgs = []
    assert proc.wait_and_run(1234, ['pip', 'install'], timeout=0, out=msgs.append) == 1
    assert calls == []
    assert msgs[-1].startswith('Gave up waiting for pid 1234')


def test_wait_and_run_restores_the_aside_files_when_the_command_fails(monkeypatch, tmp_path):
    """Lines 551-561: a nonzero exit puts the moved-aside files back, and the captured
    output is logged line by line."""
    aside = tmp_path / 'archeus.exe.old-1'
    aside.write_text('old')
    path = tmp_path / 'archeus.exe'
    monkeypatch.setattr(proc, 'pid_alive', lambda p: False)
    monkeypatch.setattr(proc, 'free_locked', lambda paths, out=print: [(str(aside), str(path))])
    _runner(monkeypatch, rc=1, stdout='pip said no\n', stderr='')
    msgs = []
    assert proc.wait_and_run(0, ['pip'], free=[str(path)], out=msgs.append) == 1
    assert path.read_text() == 'old' and not aside.exists()
    assert 'pip said no' in msgs and 'Exit code 1' in msgs


def test_wait_and_run_reports_a_command_that_could_not_start(monkeypatch):
    """Lines 550-554: run answering None is reported as a failure naming argv[0]."""
    monkeypatch.setattr(proc, 'pid_alive', lambda p: False)
    monkeypatch.setattr(proc, 'run', lambda argv, timeout=None: None)
    msgs = []
    assert proc.wait_and_run(0, ['pipx', 'upgrade'], out=msgs.append) == 1
    assert msgs[-1] == 'Failed: could not run pipx'


def test_wait_and_run_starts_the_after_commands_only_on_success(monkeypatch):
    """Lines 562-566: the notification is detached only when the install returns 0.
    The relaunch (`always`) runs on both outcomes (Q88): see the test below."""
    monkeypatch.setattr(proc, 'pid_alive', lambda p: False)
    started = []
    monkeypatch.setattr(proc, 'spawn_detached', lambda cmd, **kw: started.append(cmd) or (None, ''))
    _runner(monkeypatch, rc=0)
    assert proc.wait_and_run(0, ['pip'], after=[['notify'], None], out=lambda m: None) == 0
    assert started == [['notify']]
    started.clear()
    _runner(monkeypatch, rc=3)
    assert proc.wait_and_run(0, ['pip'], after=[['notify']], out=lambda m: None) == 3
    assert started == []


def test_wait_and_run_relaunches_after_a_failed_install_without_the_notice(monkeypatch):
    """Q88: a failed install still brings archeus back (the `always` relaunch), and the
    success notice stays off."""
    monkeypatch.setattr(proc, 'pid_alive', lambda p: False)
    started = []
    monkeypatch.setattr(proc, 'spawn_detached', lambda cmd, **kw: started.append(cmd) or (None, ''))
    _runner(monkeypatch, rc=3)
    assert proc.wait_and_run(0, ['pip'], after=[['notify']], always=[['archeus']],
                             out=lambda m: None) == 3
    assert started == [['archeus']]
