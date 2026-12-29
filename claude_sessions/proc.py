"""Every subprocess and process-lifetime primitive, in one place.

There were three git wrappers (two identical with their arguments in the
opposite order), two byte-for-byte copies of `_pid_alive`, two copies of the
`taskkill /T` tree-kill, and four hand-rolled terminal spawns. That is four to
eight places to write each platform branch, which is why this module has to
exist before the POSIX port rather than after it.
"""

import contextlib
import logging
import os
import re as _re
import subprocess
import sys
import threading
import time

_log = logging.getLogger('archeus')

__all__ = ['run', 'run_capped', 'git', 'pid_alive', 'kill_tree', 'spawn_terminal',
           'spawn_detached', 'wait_and_run', 'python_exe', 'new_console_flags',
           'no_window_flags', 'which', 'WINDOWS', 'process_create_time', 'kill_pid_tree',
           'file_lock']

WINDOWS = os.name == 'nt'

#: Longest an update worker's pip run may last. A `.old-<ts>` younger than this
#: can still belong to a live worker, so a start-up restore must leave it alone.
RUN_LIMIT = 1800

#: CREATE_NEW_CONSOLE where it exists, 0 elsewhere — `getattr` because the
#: constant is not defined on POSIX and a bare reference is an AttributeError
#: at import, not at the call.
new_console_flags = getattr(subprocess, 'CREATE_NEW_CONSOLE', 0)

#: CREATE_NO_WINDOW — the opposite flag, and the one every CAPTURED call needs.
#: Without it Windows gives each console child its own console window: opening
#: the Repos or Tools tab runs git across a dozen repos and the user watches a
#: dozen black windows flash open and shut. Nothing is ever shown in them —
#: stdout and stderr are captured — so the window is pure visual noise.
no_window_flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

#: DETACHED_PROCESS — no console AT ALL, and no tie to ours. The child of a
#: detached spawn outlives archeus, which is the whole point of the deferred
#: upgrade worker: it starts here and does its work after we are gone.
detached_flags = getattr(subprocess, 'DETACHED_PROCESS', 0) or no_window_flags

#: A console of its own that nobody sees, in its own process group. For a child
#: that starts console programs itself (a harness running its hooks, git, test
#: commands): under DETACHED_PROCESS it has no console, so Windows opens a new,
#: VISIBLE one for every such grandchild. A hidden console is inherited instead.
#: The new group keeps a Ctrl+C in our console from reaching it, as detaching did.
hidden_console_flags = no_window_flags | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)


#: per thread: whether the last run() on it was cut by its timeout
_runs = threading.local()


def timed_out():
    """True when the last run() on this thread was killed at its timeout."""
    return bool(getattr(_runs, 'timed_out', False))


def run(args, *, cwd=None, env=None, timeout=30, stdin=None, check=False):
    """`subprocess.run` with the decoding pinned and the console suppressed.
    Returns the CompletedProcess, or None if it could not be run at all, which
    includes a bare program name that PATH does not hold outside *cwd*.

    `text=True` alone decodes with the locale codepage — cp1252 on Windows —
    so one non-ASCII path or branch name raises *inside* subprocess and the
    caller concludes the command failed. Every call in this codebase goes
    through here for that reason.

    `creationflags` is the second reason: output is captured, so a console
    window would show nothing and only flash. See no_window_flags.

    With no `stdin`, the child gets DEVNULL rather than inheriting ours. A CLI
    that decides to ask a question would otherwise block forever on a terminal
    nobody is watching — and inside a captured run there is no prompt to see.
    """
    _runs.timed_out = False
    args = _resolve_program(args, cwd)
    if args is None:
        return None
    if _cmd_unsafe(args):
        # a .cmd/.bat shim runs under cmd.exe, which would read & | > in an argument
        return None
    # Popen, not subprocess.run: its timeout kills only the direct child and then waits
    # for the pipes, so a grandchild holding stdout held the call past the timeout.
    # The timer kills the whole tree (kill_tree), as run_capped does.
    try:
        p = subprocess.Popen(args, cwd=cwd, env=env, text=True, encoding='utf-8',
                             errors='ignore', stdin=subprocess.PIPE if stdin is not None
                             else subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, creationflags=no_window_flags,
                             start_new_session=not WINDOWS)
    except Exception:
        return None
    box = []

    def pump():
        try:
            box.append(p.communicate(stdin))
        except Exception:
            kill_group(p)
    t = threading.Thread(target=pump, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        # a grandchild holding the pipes keeps communicate() blocked after the kill, so
        # this join is bounded too: the pipes stay with the thread that owns them
        kill_group(p)
        t.join(3)
        if t.is_alive() and not WINDOWS:
            kill_group(p, 9)
        # close from a daemon thread: a close can block on the pump still reading the pipe
        threading.Thread(target=_close_pipes, args=(p,), daemon=True).start()
        try:
            p.wait(1)
        except subprocess.TimeoutExpired:
            pass
        _runs.timed_out = True
        return None
    _close_pipes(p)
    if not box or (check and p.returncode):
        return None
    out, err = box[0]
    return subprocess.CompletedProcess(args, p.returncode, out, err)


def _claim_is_dead(path, stale):
    # Age alone never frees a claim: a holder may work longer than `stale`.
    # Old and unreadable means the writer died before its pid landed.
    try:
        if time.time() - os.path.getmtime(path) <= stale:
            return False
    except OSError:
        return False
    try:
        with open(path, encoding='utf-8') as f:
            pid = int(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return True
    return pid_alive(pid) is False


@contextlib.contextmanager
def file_lock(path, wait=10.0, stale=30.0):
    # Windows answers PermissionError, not FileExistsError, while another worker
    # is removing its claim. The random token tells our claim from a successor's,
    # so release never removes a claim that was reclaimed and rewritten meanwhile.
    deadline = time.monotonic() + wait
    token = '%d %.3f %s' % (os.getpid(), time.time(), os.urandom(8).hex())
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except (FileExistsError, PermissionError) as e:
            if isinstance(e, PermissionError) and not WINDOWS and not os.path.exists(path):
                raise
            if _claim_is_dead(path, stale):
                try:
                    os.remove(path)
                    continue
                except OSError:
                    pass
            if time.monotonic() >= deadline:
                raise TimeoutError(path)
            time.sleep(0.02)
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(token)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(path)
        raise
    try:
        yield
    finally:
        try:
            with open(path, encoding='utf-8') as f:
                held = f.read()
            if held == token:
                os.remove(path)
        except OSError:
            pass


def _close_pipes(p):
    for f in (p.stdin, p.stdout, p.stderr):
        if f is not None:
            try:
                f.close()
            except Exception:
                pass


GIT_SAFE = ('-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=' + os.devnull, '--no-optional-locks')


class CutText(str):
    """Text read up to a byte cap; `cut` is True when the source had more."""
    cut = False


def git(args, cwd, timeout=15, max_bytes=None):
    """git stdout, or None when the command failed or git is absent. The project's
    own config may name a fsmonitor or hooks program that would run on the first
    status, so those are switched off, with no index lock and no prompt.
    With *max_bytes* the stdout is read capped (run_capped): a longer output comes
    back cut to that size as a CutText with `cut` True, and a timeout still reads
    as None, never as empty."""
    argv = ['git', *GIT_SAFE, *args]
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL=os.devnull)
    if max_bytes is None:
        r = run(argv, cwd=cwd, env=env, timeout=timeout)
        if r is None or r.returncode:
            return None
        return r.stdout
    try:
        r = run_capped(argv, cwd=cwd, env=env, timeout=timeout, max_bytes=max_bytes)
    except OSError:
        return None
    # a cut child was killed, so its return code says nothing about the command
    if r.cut:
        text = CutText(r.stdout.decode('utf-8', 'replace'))
        text.cut = True
        return text
    if r.returncode:
        return None
    return r.stdout.decode('utf-8', 'replace')


def _resolve_program(args, cwd):
    """*args* with a bare program name replaced by its absolute path, or None when
    PATH does not hold it outside *cwd*. A bare name is never left to CreateProcess,
    which searches the current directory first."""
    if args and not os.path.dirname(args[0]):
        exe = which(args[0], avoid=[cwd])
        if exe is None:
            return None
        return [exe, *args[1:]]
    return args


def run_capped(args, *, cwd=None, env=None, timeout=30, max_bytes):
    """`run` for a child whose stdout may be large: at most *max_bytes* of it are
    read, in chunks while the child runs. The CompletedProcess has `cut` True when
    the child had more, and then the child and its tree are killed (kill_tree; a
    grandchild holding the pipe would otherwise keep running) and reaped, so
    nothing is left writing into a pipe nobody reads.
    stderr is discarded, not piped, for the same reason. It raises FileNotFoundError
    when the program is not found (a bare name PATH does not hold outside *cwd*
    counts as not found) and what Popen raises otherwise; a timeout kills the child
    and its return code says so. *max_bytes* must be a positive int."""
    if type(max_bytes) is not int or max_bytes < 1:
        raise ValueError('max_bytes must be a positive int, not %r' % (max_bytes,))
    resolved = _resolve_program(args, cwd)
    if resolved is None:
        raise FileNotFoundError("%r is not on PATH outside the working directory" % args[0])
    if _cmd_unsafe(resolved):
        # raised, not returned as None: callers read .stdout from the result
        raise OSError(_CMD_REFUSED)
    p = subprocess.Popen(resolved, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         creationflags=no_window_flags, start_new_session=not WINDOWS)
    timer = threading.Timer(timeout, lambda: kill_tree(p))
    timer.start()
    buf = bytearray()
    try:
        # one byte past the cap says the child had more than the cap
        while len(buf) <= max_bytes:
            # `read1` allocates what it is asked for, on every chunk: never the whole cap
            chunk = p.stdout.read1(min(1 << 16, max_bytes + 1 - len(buf)))
            if not chunk:
                break
            buf += chunk
        cut = len(buf) > max_bytes
        if cut:
            kill_tree(p)
            try:
                p.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                p.kill()
        p.wait()
    finally:
        timer.cancel()
        if p.poll() is None:
            p.kill()
            p.wait()
        p.stdout.close()
    r = subprocess.CompletedProcess(args, p.returncode, bytes(buf[:max_bytes]), b'')
    r.cut = cut
    return r

#: schemes a remote may use. Deliberately an allowlist, not a denylist of the
#: dangerous ones — git keeps adding transports. https and ssh only: http:// and
#: git:// are cleartext or unauthenticated, and their content becomes hooks and
#: skills (T-9019.F10, T-9021.F8).
_REMOTE_RE = _re.compile(r'^(?:https://|ssh://|git@(?!-)[\w.-]+:)[\w.@:/~%-]')


def remote_url_ok(url):
    """Is this safe to hand to `git clone` / `claude plugin marketplace add`?

    Two separate hazards, and argv-list form only closes one of them:

      * `ext::sh -c <payload>` is a real git transport, and `protocol.ext.allow`
        defaults to `user` — which a direct CLI invocation is. Cloning that URL
        executes the payload. No shell is involved; git IS the shell.
      * a URL beginning `-` lands in an OPTION position (`--upload-pack=…`,
        `--config=…`), so callers must also pass `--` before it.

    An allowlist of schemes is the whole fix. Callers still add `--`.
    """
    u = str(url or '').strip()
    if not u or len(u) >= 2048 or not _REMOTE_RE.match(u):
        return False
    if any(c.isspace() or not c.isprintable() for c in u):
        return False
    # a dash at the start of the user, the host or the path reaches ssh or
    # git as an option (-oProxyCommand=..., --upload-pack=...)
    if '://' in u:
        authority, _, path = u.split('://', 1)[1].partition('/')
    else:
        authority, _, path = u.partition(':')
    return not (authority.startswith('-') or authority.rpartition('@')[2].startswith('-')
                or path.startswith('-'))


def pid_alive(pid):
    """True / False, or None when it cannot be determined.

    NEVER `os.kill(pid, 0)` on Windows — that signal number is not a probe
    there, it terminates the process.
    """
    try:
        pid = int(pid)
    except Exception:
        return False
    if pid <= 0:
        return False
    if WINDOWS:
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x101000, False, pid)   # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
            if not h:
                return False
            try:
                # Opening a handle is not enough: an exited process keeps one
                # until every handle is closed, so ask for the exit code.
                code = ctypes.c_ulong()
                if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                    # 259 is also a process's own exit code: only a wait that times out says it runs
                    return code.value == 259 and k32.WaitForSingleObject(h, 0) == 0x102
                return False
            finally:
                k32.CloseHandle(h)
        except Exception:
            return None                               # unknown → age decides
    try:
        os.kill(pid, 0)
        return not _zombie(pid)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True          # exists, owned by someone else
    except Exception:
        return None


def process_create_time(pid):
    """When process *pid* was created, as an opaque comparable value, or None
    when it does not exist or cannot be read.

    A PID alone does not name a process: the OS reuses them, so a PID recorded
    before a restart can belong to a stranger by the time it is used. The pair
    (pid, create time) does. Only equality between two readings of the same
    platform is meaningful — the value is not a timestamp to display.
    """
    try:
        pid = int(pid)
    except Exception:
        return None
    if pid <= 0:
        return None
    if WINDOWS:
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x101000, False, pid)   # QUERY_LIMITED_INFORMATION | SYNCHRONIZE
            if not h:
                return None
            try:
                code = ctypes.c_ulong()
                if (not k32.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259
                        or k32.WaitForSingleObject(h, 0) != 0x102):
                    return None                        # exited: nothing to match
                t = [wintypes.FILETIME() for _ in range(4)]
                if not k32.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
                    return None
                return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime
            finally:
                k32.CloseHandle(h)
        except Exception:
            return None
    if _zombie(pid):
        return None                                   # exited: nothing to match
    if sys.platform == 'darwin':
        return _darwin_start_time(pid)
    try:
        with open('/proc/%d/stat' % pid, encoding='utf-8', errors='replace') as f:
            # field 22 (starttime); split after the ')' that ends comm, which
            # may itself contain spaces or parentheses
            return int(f.read().rsplit(')', 1)[1].split()[19])
    except Exception:
        pass
    try:                                              # other BSDs: no /proc
        # `-p<pid>` attached: a bare '-p' element is what the headless-claude
        # spawn gate (test_primitives) looks for, and this is not one
        r = subprocess.run(['ps', '-o', 'lstart=', '-p%d' % pid],
                           capture_output=True, text=True, timeout=5,
                           creationflags=no_window_flags)
        return r.stdout.strip() or None
    except Exception:
        return None


def process_started_at(pid):
    """Epoch seconds at which *pid* started, or None when it does not exist or the
    platform's start time cannot be turned into one."""
    ct = process_create_time(pid)
    if not isinstance(ct, int):
        return None
    if WINDOWS:
        return ct / 1e7 - 11644473600                 # 100 ns since 1601
    if sys.platform == 'darwin':
        return ct / 1e6
    try:
        with open('/proc/stat', encoding='utf-8') as f:
            btime = next(int(line.split()[1]) for line in f if line.startswith('btime'))
        return btime + ct / os.sysconf('SC_CLK_TCK')
    except Exception:
        return None


_libproc = None


def _darwin_start_time(pid):
    """macOS: microseconds since the epoch at which *pid* started, from
    libproc's PROC_PIDTBSDINFO, or None. `ps -o lstart` has whole-second
    resolution, so two processes started in the same second — an orphan and
    the stranger now holding its recycled pid — read the same there."""
    global _libproc
    try:
        if _libproc is None:
            import ctypes

            class BsdInfo(ctypes.Structure):          # struct proc_bsdinfo, <sys/proc_info.h>
                _fields_ = [('ids', ctypes.c_uint32 * 12),       # pbi_flags … rfu_1
                            ('comm', ctypes.c_char * 16), ('name', ctypes.c_char * 32),
                            ('counts', ctypes.c_uint32 * 5),     # pbi_nfiles … e_tpgid
                            ('nice', ctypes.c_int32),
                            ('start_tvsec', ctypes.c_uint64), ('start_tvusec', ctypes.c_uint64)]
            lib = ctypes.CDLL('/usr/lib/libproc.dylib')
            lib.proc_pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64,
                                         ctypes.POINTER(BsdInfo), ctypes.c_int]
            lib.proc_pidinfo.restype = ctypes.c_int
            _libproc = (lib, BsdInfo, ctypes)
        lib, BsdInfo, ctypes = _libproc
        info = BsdInfo()
        size = ctypes.sizeof(info)
        if lib.proc_pidinfo(pid, 3, 0, ctypes.byref(info), size) != size:   # 3 = PROC_PIDTBSDINFO
            return None                               # gone, or not ours to read
        return info.start_tvsec * 1000000 + info.start_tvusec
    except Exception:
        return None


def _zombie(pid):
    """POSIX: exited, but not yet reaped by its parent. It still answers
    `kill(pid, 0)` and keeps its start time, like the exited process an open
    Windows handle keeps — which the Windows branches above already treat as
    gone. Its pid cannot be reused until it is reaped."""
    try:
        with open('/proc/%d/stat' % pid, encoding='utf-8', errors='replace') as f:
            return f.read().rsplit(')', 1)[1].split()[0] == 'Z'
    except OSError:
        pass
    try:                                              # macOS / BSD: no /proc
        r = subprocess.run(['ps', '-o', 'stat=', '-p%d' % pid],
                           capture_output=True, text=True, timeout=5,
                           creationflags=no_window_flags)
        return r.stdout.strip().startswith('Z')
    except Exception:
        return False


def kill_pid_tree(pid, create_time):
    """Kill process *pid* and everything it spawned — only if it is still the
    process that was created at *create_time*. Returns True when a kill was
    issued, False when it was refused (unknown/None create time, no such
    process, or a PID that now belongs to a different process).

    The counterpart of `kill_tree` for a process this interpreter did not
    start, or started before a restart: there is no Popen to ask, only a
    recorded (pid, create time) pair.
    """
    # ponytail: the check and the kill are two steps, so a PID recycled in the
    # microseconds between them is not caught; closing that needs a handle-based
    # kill of the whole tree (Job Objects on Windows).
    if create_time is None:
        return False
    current = process_create_time(pid)
    if current is None or current != create_time:
        return False
    pid = int(pid)
    try:
        if WINDOWS:
            r = subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)],
                               capture_output=True, creationflags=no_window_flags)
            return r.returncode == 0
        _signal_pid(pid, 15)
    except Exception:
        return False
    # "killed" means gone: a child that ignores TERM gets KILL after the grace
    end = time.monotonic() + _TERM_GRACE
    while pid_alive(pid) is not False and time.monotonic() < end:
        time.sleep(0.05)
    if pid_alive(pid) is False:
        return True
    if process_create_time(pid) != create_time:     # the pid was recycled during the grace
        return False
    try:
        _signal_pid(pid, 9)
    except Exception:
        return False
    end = time.monotonic() + 1
    while pid_alive(pid) is not False and time.monotonic() < end:
        time.sleep(0.05)
    return pid_alive(pid) is False


_TERM_GRACE = 2.0


def _signal_pid(pid, sig):
    if pid <= 1:            # killpg(1) is kill(-1): every process this user owns
        raise ValueError('refused to signal pid %d' % pid)
    if os.getpgid(pid) == pid:
        # it leads its own group (spawn_detached's start_new_session)
        os.killpg(pid, sig)
    else:
        os.kill(pid, sig)


def spawn_detached(argv, *, cwd=None, env=None, log=None, stdin_path=None, hidden_console=False):
    """Start *argv* with no console and no tie to this process.

    Returns (Popen|None, error) — the same shape as spawn_terminal, because
    it is the same decision made the other way. A console is right for work
    the user is meant to watch (a Claude session, a shell in a project) and
    pure damage for work they are not: the upgrade worker's first act is to
    BLOCK until archeus exits, so its window stole focus and then sat there
    doing nothing until you quit.

    *log* is a file to append the output to, since a detached child has
    nowhere else to put it and its failure is the only record of why an
    upgrade did not happen.

    *stdin_path* is a file the child reads as its stdin (a headless `claude -p`
    takes its prompt there). Default: no stdin, as before.
    """
    # A plain exe gets its argv without cmd.exe parsing, so metacharacters do nothing there.
    if WINDOWS and _cmd_unsafe(argv):
        return None, _CMD_REFUSED
    source = subprocess.DEVNULL
    if stdin_path:
        try:
            source = open(stdin_path, 'rb')
        except Exception as e:
            return None, str(e)
    sink = subprocess.DEVNULL
    if log:
        try:
            os.makedirs(os.path.dirname(log) or '.', exist_ok=True)
            sink = open(log, 'ab')
        except Exception:
            sink = subprocess.DEVNULL
    kw ={'cwd': cwd, 'env': env, 'stdin': source,
          'stdout': sink, 'stderr': subprocess.STDOUT}
    if WINDOWS:
        # *hidden_console*: see hidden_console_flags — for a child that spawns
        kw['creationflags'] = hidden_console_flags if hidden_console else detached_flags
    else:
        kw['start_new_session'] = True
    try:
        return subprocess.Popen(list(argv), **kw), ''
    except Exception as e:
        return None, str(e)
    finally:
        for f in (sink, source):
            if f is not subprocess.DEVNULL:
                try:
                    f.close()         # the child holds its own handle now
                except Exception:
                    pass


def python_exe():
    """`sys.executable`, but never `pythonw.exe`.

    This is the whole reason the self-update had never once worked from the
    desktop app. The GUI runs under `pythonw`, so `sys.executable` is
    `pythonw.exe`, and a `pythonw` child started with an inherited FILE handle
    gets `sys.stdout = None` — pip then exits 1 having printed nothing at all,
    not even the traceback, because its stderr is None too. The update log held
    the worker's own two lines and no pip output whatsoever, which reads as
    "the install never ran".

    Measured, both ways: `pythonw.exe -m pip --version` through the detached
    worker returns 1 with an empty log; `python.exe -m pip --version` through
    the same worker returns 0 and logs the version. Same family as the hook
    lesson already in CLAUDE.md — under `pythonw` there is no stdout, and
    anything that writes to one dies.
    """
    exe = sys.executable or ''
    base = os.path.basename(exe)
    if base.lower().startswith('pythonw'):
        cand = os.path.join(os.path.dirname(exe), 'python' + base[7:])
        if os.path.isfile(cand):
            return cand
    return exe


def _is_locked(path):
    """Can pip overwrite this file? Opening for append is the cheap probe: a
    running .exe is mapped by the loader and refuses write sharing."""
    try:
        with open(path, 'ab'):
            return False
    except OSError:
        return True


def free_locked(paths, out=print):
    """Move any locked file in *paths* aside, and say what was moved.

    An upgrade cannot overwrite the console script of the process running it —
    but Windows opens a running image with FILE_SHARE_DELETE, so it can be
    RENAMED, and pip then writes a fresh one beside it. That is the difference
    between "quit archeus and update" and "update now", and it is measured: with
    the script locked, `pip install -U` fails with WinError 32 **after it has
    already uninstalled the package**, leaving nothing installed at all. With
    the script moved aside first, the same install returns 0.

    Returns [(aside, original)] so a FAILED install can put them back — a user
    whose upgrade did not happen must still have the command they had before.
    """
    moved = []
    for path in paths or ():
        if not path or not os.path.isfile(path) or not _is_locked(path):
            continue
        # leftovers from a previous update, now that nothing holds them
        for old in _aside_siblings(path):
            try:
                os.remove(old)
            except OSError:
                pass
        aside = '%s.old-%d' % (path, int(time.time()))
        try:
            os.replace(path, aside)
        except OSError as e:
            out('could not move %s aside: %s' % (path, e))
            continue
        moved.append((aside, path))
        out('moved aside (in use): ' + path)
    return moved


def _aside_siblings(path):
    import glob
    return [p for p in glob.glob(glob.escape(path) + '.old-*') if os.path.isfile(p)]


def _aside_age(aside):
    """Seconds since free_locked stamped *aside*; None when the stamp is not an epoch."""
    try:
        return time.time() - int(aside.rsplit('.old-', 1)[1])
    except (IndexError, ValueError):
        return None


def _restore_orphans(paths, out=print, min_age=0):
    """A worker that died between free_locked and its restore leaves the script
    only as `<path>.old-<ts>`; put the newest copy back when nothing is in place,
    so the next update starts from a working command.

    *min_age* (start-up only) skips the path while any aside is younger than it:
    that aside may be the running image of a live worker, and restoring it would
    put the locked file back where pip must write."""
    for path in paths or ():
        if not path or os.path.exists(path):
            continue
        asides = sorted(_aside_siblings(path))
        if min_age and any(age is not None and age < min_age
                           for age in map(_aside_age, asides)):
            continue
        if asides:
            try:
                os.replace(asides[-1], path)
                out('restored orphaned: ' + path)
            except OSError as e:
                out('could not restore %s: %s' % (path, e))


def restore_locked(moved, out=print):
    """Undo `free_locked` — only for the paths pip did not replace itself."""
    for aside, path in moved or ():
        if os.path.exists(path):
            continue                      # pip wrote a new one; keep that
        try:
            os.replace(aside, path)
            out('restored: ' + path)
        except OSError as e:
            out('could not restore %s: %s' % (path, e))


RESTART_WAIT_LIMIT = 30 * 60


def wait_and_run(pid, argv, timeout=None, poll=0.5, out=print, after=(), free=(),
                 always=(), unknown_is_alive=False, failed_mark=None):
    """Wait for *pid* to exit, then run *argv* and return its exit code.

    This is what lets a program replace its own files: archeus's upgrade
    rewrites the console script it is running from, which Windows keeps locked
    until the process ends. Lives here rather than in versions.py so the waiting
    process can reach it without importing the package pip is replacing — this
    module imports only the standard library, nothing from archeus.

    The wait is UNBOUNDED, and that is the fix for the bug this shipped with: it
    was capped at five minutes, after which it ran the install anyway. The user
    is told "it installs when you close archeus" and then keeps working — a
    session lasts hours — so the cap fired first every time, pip met the locked
    console script it was told to wait for, and the whole thing failed into a
    log file nobody reads. Which is what "update now does nothing" was. A
    finite *timeout* is still honoured for a caller that wants one, but on
    expiry the command is SKIPPED rather than run against a live process: a
    deferral that gives up and does the unsafe thing anyway is worse than one
    that reports it could not.

    The restart helper passes *timeout* RESTART_WAIT_LIMIT with *unknown_is_alive*:
    a pid it cannot read counts as alive until the limit, and then nothing is
    installed and no relaunch starts (the old archeus is still up).
    *always* runs on both outcomes (the relaunch); *after* only on success.

    `pid_alive` returning None means "cannot tell"; that stops the wait rather
    than hanging on it, and the command's own error is then the honest report.

    *after* is argv lists to start once the command SUCCEEDS — the desktop
    notification saying the upgrade landed, and archeus itself when the user
    asked to restart into it. They are built by the caller before the install
    begins, because pip is replacing every file this package could import.
    """
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        pid = 0
    if not argv:
        return 2
    out('Waiting for archeus to exit...')
    deadline = None if timeout is None else time.monotonic() + timeout
    while pid:
        alive = pid_alive(pid)
        if alive is not True and not (alive is None and unknown_is_alive):
            break
        if deadline is not None and time.monotonic() >= deadline:
            _mark_failed(failed_mark, 'archeus did not exit within the wait limit', out)
            out('Gave up waiting for pid %d — NOT installing over a running '
                'archeus. Quit it and update again.' % pid)
            return 1
        time.sleep(poll)
    _restore_orphans(free, out)
    moved = free_locked(free, out)
    out('Running: ' + ' '.join(argv))
    # CAPTURED, never inherited, and this is the bug that made the self-update
    # fail silently for its whole life. This process is detached: its stdout is
    # a file handle, and a child started with no redirection of its own does not
    # inherit it — CreateProcess is called with bInheritHandles false — so pip
    # came up with `sys.stdout` None, printed nothing anywhere, and under
    # `pythonw` died of it with exit 1 and not one line of traceback. The log
    # held this function's own two lines and nothing else, which reads exactly
    # like "the install never ran". Capturing gives pip real pipes AND puts its
    # output in the log, which is the only place a windowless worker can speak.
    r = run(argv, timeout=RUN_LIMIT)
    if r is None:
        out('Failed: could not run ' + argv[0])
        rc = 1
    else:
        for chunk in (r.stdout, r.stderr):
            if chunk and chunk.strip():
                out(chunk.strip())
        rc = r.returncode
        if rc:
            out('Exit code %s' % rc)
    if rc:
        restore_locked(moved, out)
        _mark_failed(failed_mark, 'the install failed (exit %s)' % rc, out)
    else:
        _clear_failed(failed_mark)
        for cmd in after or ():
            if cmd:
                spawn_detached(cmd)
    # `always` is the relaunch: archeus comes back whatever the install did.
    for cmd in always or ():
        if cmd:
            spawn_detached(cmd)
    return rc


def _mark_failed(path, reason, out):
    """One line the relaunched archeus can read: the update did not land."""
    if not path:
        return
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write('update failed: %s\n' % reason)
    except OSError as e:
        out('could not write %s: %s' % (path, e))


def _clear_failed(path):
    if path:
        with contextlib.suppress(OSError):
            os.remove(path)


def kill_tree(proc):
    """Kill a process and everything it spawned. `Popen.kill` on Windows kills
    only the direct child, which for a `cmd /c claude ...` chain leaves the
    thing the user actually wanted stopped still running."""
    if proc is None or proc.poll() is not None:
        return
    terminate_tree(proc)


def _left(end, cap=None):
    """Seconds left until *end* (None = no end), at most *cap*, never negative."""
    if end is None:
        return cap
    left = max(0.0, end - time.monotonic())
    return left if cap is None else min(cap, left)


def terminate_tree(proc, group=None, *, budget=None):
    """kill_tree without the has-exited shortcut: a direct child that already exited
    can still have a grandchild holding its stdout pipe, and that one must die too.
    TERM first; KILL when the leader is still up after a bounded wait. *group* is the
    process-group id taken while the leader was alive, since a reaped leader has none
    to ask for. *budget* seconds caps the whole teardown (None = unbounded)."""
    end = None if budget is None else time.monotonic() + budget

    def _kill(sig):
        if end is None:
            kill_group(proc, sig, group)
        else:
            kill_group(proc, sig, group, budget=_left(end))

    _kill(15)
    try:
        proc.wait(_left(end, 2))
    except subprocess.TimeoutExpired:
        _kill(9)
        return
    if group is None or WINDOWS:
        return
    # a leader that exited on TERM can leave grandchildren that ignore it: give the
    # group the same bounded grace, then KILL whatever still answers signal 0
    deadline = time.monotonic() + _left(end, 2)
    while time.monotonic() < deadline:
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            return
        except PermissionError:
            break
        time.sleep(0.1)
    _kill(9)


def kill_group(proc, sig=15, group=None, budget=None):
    """Signal the process group of *proc*. sig is the POSIX signal sent when *proc*
    leads its own group (15 TERM, 9 KILL). On Windows the tree is killed with taskkill
    /F, whatever sig, and a child that does not lead its group is killed outright.
    *budget* seconds caps the taskkill call; past it only the direct child is killed."""
    try:
        if WINDOWS:
            try:
                r = subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                                   capture_output=True,
                                   creationflags=no_window_flags, timeout=budget)
            except subprocess.TimeoutExpired:
                _log.warning('taskkill of pid %s did not finish in %.1f s; killed the '
                             'direct child only', proc.pid, budget)
                proc.kill()
                return
            if r.returncode:      # no such pid, or access denied — try direct
                proc.kill()
        elif proc.pid > 1 and (group if group is not None else os.getpgid(proc.pid)) == proc.pid:
            # pid 1 never: killpg(1) is kill(-1), every process this user owns.
            # Only when the child leads its own group. Otherwise its group is
            # OURS, and killpg would take down archeus along with it.
            os.killpg(proc.pid, sig)
        else:
            proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


# ── terminal windows ─────────────────────────────────────────

#: tried in order; the first one on PATH wins
_POSIX_TERMINALS = [
    ('x-terminal-emulator', ['-e']),
    ('gnome-terminal', ['--']),
    ('konsole', ['-e']),
    ('xfce4-terminal', ['-e']),
    ('alacritty', ['-e']),
    ('kitty', []),
    ('xterm', ['-e']),
]


def which(name, path=None, avoid=()):
    """The first executable called *name* in *path* (default PATH), absolute, or None.

    Not `shutil.which`: on Windows (before Python 3.12) it searches the current
    directory first, so a core or GUI started inside an untrusted checkout would
    run that checkout's `claude.exe` or `pi.cmd`. Here a relative entry, the
    current directory and any directory inside one of *avoid* (a workspace) are
    never searched, and a *name* with a directory part is never found. With the
    default *path* the running interpreter's directory is searched last."""
    if os.path.dirname(name):
        return None
    exts = ['']
    if WINDOWS:
        # an empty entry (a trailing ';') would match every name as already suffixed
        pathext = ([e for e in os.environ.get('PATHEXT', '').lower().split(';') if e]
                   or ['.com', '.exe', '.bat', '.cmd'])
        exts = [''] if name.lower().endswith(tuple(pathext)) else pathext
    norm = lambda d: os.path.normcase(os.path.abspath(d))
    barred = [norm(d) for d in avoid if d]
    cwd = norm(os.getcwd())
    dirs = (os.environ.get('PATH', '') if path is None else path).split(os.pathsep)
    if path is None:        # where CreateProcess also looks: the interpreter's own directory
        dirs.append(os.path.dirname(sys.executable))
    for d in filter(None, dirs):
        a = norm(d)
        if (not os.path.isabs(d) or a == cwd
                or any(a == b or a.startswith(b.rstrip(os.sep) + os.sep) for b in barred)):
            continue
        for e in exts:
            p = os.path.join(d, name + e)
            if os.path.isfile(p) and os.access(p, os.X_OK):
                return os.path.abspath(p)
    return None


def spawn_terminal(argv=None, *, cwd=None, env=None, title='', keep_open=False,
                   detach=True):
    """Open a NEW terminal window running *argv* (a plain shell when None).

    Returns (Popen|None, error). *keep_open* leaves the window up after the
    command exits — the "just give me a shell here" case. Otherwise the window
    closes on ANY exit code: ending a Claude session with Ctrl+C returns
    non-zero on Windows, and a `|| pause` left the window stuck on a keypress
    for every normal exit, not just crashes.

    *title* names the window only where cmd opens it (a bare shell or *keep_open*
    on Windows): a command started directly has no cmd to set one, and Popen
    cannot set a console title.

    *detach*: with no terminal program on Linux, start the command without a
    window (the caller shows it, to be run by hand). False makes that an error.
    """
    if WINDOWS:
        return _spawn_windows(argv, cwd, env, title, keep_open)
    return _spawn_posix(argv, cwd, env, title, keep_open, detach)


#: cmd.exe does not honour list2cmdline's backslash-quote, so any of these in a
#: word that reaches cmd's parser can end the quoting and start a second command.
_CMD_META = _re.compile(r'[&|<>^%!"\x00-\x1f]')
_CMD_REFUSED = 'refused: an argument contains a cmd.exe metacharacter'


def _cmd_unsafe(argv, keep_open=False):
    # cmd is used only for keep_open, and for a .cmd/.bat shim CreateProcess hands to
    # cmd itself; there every word must be free of cmd metacharacters.
    shim = bool(argv) and argv[0].lower().endswith(('.cmd', '.bat'))
    return bool(argv) and (keep_open or shim) and any(_CMD_META.search(a) for a in argv)


def _cmd_value_refused(argv):
    """Why a headless call must not start, or ''. Only the model and effort values: a
    JSON schema in the same list holds quotes and has to keep working."""
    if not argv or not str(argv[0]).lower().endswith(('.cmd', '.bat')):
        return ''
    for flag, value in zip(argv, argv[1:]):
        if flag in ('--model', '--effort') and _CMD_META.search(str(value)):
            return '%s %r: %s; call not started' % (flag[2:], value, _CMD_REFUSED)
    return ''


def _spawn_windows(argv, cwd, env, title, keep_open):
    # Text we did not write (a session title inside --append-system-prompt, a
    # prompt, a branch) must never reach cmd.exe's parser: the program is
    # started directly.
    title = _CMD_META.sub(' ', title)
    if _cmd_unsafe(argv, keep_open):
        return None, _CMD_REFUSED
    if argv is None:
        cmd = ['cmd', '/k'] + (['title', title] if title else [])
    elif keep_open:
        cmd = ['cmd', '/k', 'title', title or 'archeus', '&&'] + list(argv)
    else:
        cmd = list(argv)
    try:
        return subprocess.Popen(cmd, cwd=cwd, env=env,
                                creationflags=new_console_flags), ''
    except Exception as e:
        return None, str(e)


def _spawn_posix(argv, cwd, env, title, keep_open, detach=True):
    import shutil

    inner = list(argv) if argv else [os.environ.get('SHELL') or '/bin/sh']
    if keep_open and argv:
        sh = os.environ.get('SHELL') or '/bin/sh'
        inner = [sh, '-c', _quote(inner) + '; exec ' + _quote([sh])]

    if sys.platform == 'darwin':
        script = 'cd %s && %s' % (_quote([cwd or os.getcwd()]), _quote(inner))
        try:
            return subprocess.Popen(
                ['osascript', '-e',
                 'tell application "Terminal" to do script %s' % _applescript_str(script)],
                env=env), ''
        except Exception as e:
            return None, str(e)

    for name, flag in [(os.environ.get('TERMINAL') or '', ['-e'])] + _POSIX_TERMINALS:
        if not name or not shutil.which(name):
            continue
        try:
            return subprocess.Popen([name] + flag + inner, cwd=cwd, env=env,
                                    start_new_session=True), ''
        except Exception:
            continue
    # No terminal emulator at all (a headless box, or a container). Detaching is
    # still better than refusing: the caller reports the command so the user can
    # run it in their own window.
    if not detach:
        return None, 'no terminal program was found on this computer'
    try:
        return subprocess.Popen(inner, cwd=cwd, env=env, start_new_session=True), ''
    except Exception as e:
        return None, str(e)


def _quote(args):
    import shlex
    return ' '.join(shlex.quote(a) for a in args)


def _applescript_str(s):
    return '"%s"' % s.replace('\\', '\\\\').replace('"', '\\"')
