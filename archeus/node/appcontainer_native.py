"""The Windows calls behind the binding contract of appcontainer_launch (ADR-0054 slice 5b).

Nothing uses this yet and none of it has run natively: every test replaces win32_appcontainer.api().
Importing it is safe on any host; constructing NativeBindings needs Windows.
"""
import contextlib
import ctypes as c
import errno
import math
import ntpath
import os
import re
import subprocess

from ..core.domain import ids
from . import appcontainer_spec, isolation
from . import win32_appcontainer as w32
from .win32_mxc import (BOOL, DWORD, HANDLE, PTR, SIZE, FileTime, ProcessInformation,
                        StartupInfoEx, Win32Error, environment_block)

S_OK = 0
ERROR_INSUFFICIENT_BUFFER = 122
ERROR_FILE_NOT_FOUND_HR = 0x80070002
ERROR_NOT_FOUND_HR = 0x80070490
HANDLE_FLAG_INHERIT = 0x1
STARTF_USESTDHANDLES = 0x100
# suspended, extended start-up, Unicode environment, no window; never CREATE_BREAKAWAY_FROM_JOB
CREATION_FLAGS = 0x4 | 0x80000 | 0x400 | 0x08000000
WAIT_OBJECT_0, WAIT_TIMEOUT, INFINITE = 0, 0x102, 0xFFFFFFFF
ABANDON_WAIT_MS = 5000


def _error(name):
    return Win32Error(name, c.get_last_error())


def _check(ok, name):
    if not ok:
        raise _error(name)


def _hresult(name, hr):
    if hr != S_OK:
        raise Win32Error(name, hex(hr & 0xFFFFFFFF))


def _own_profile(name):
    # create and delete take a name from the caller: only one that isolation.profile_name
    # writes for an execution or a verification
    m = re.fullmatch(r'archeus\.(?:exec\.exe_(\w+)|verify\.ver_(\w+)\.\d+)', str(name), re.ASCII)
    if not (m and name == name.lower() and ids.is_ulid((m.group(1) or m.group(2)).upper())):
        raise ValueError('not an Archeus profile name')
    return name


def _sid_text(api, sid):
    text = PTR()
    _check(api.ConvertSidToStringSidW(sid, c.byref(text)), 'ConvertSidToStringSidW')
    try:
        return c.wstring_at(text.value)
    finally:
        api.LocalFree(text)


def _folder_of(api, sid_text):
    """(HRESULT as unsigned, path or None)."""
    folder = c.c_wchar_p()
    try:
        hr = api.GetAppContainerFolderPath(sid_text, c.byref(folder)) & 0xFFFFFFFF
        return hr, folder.value
    finally:
        if folder:
            api.CoTaskMemFree(folder)


@contextlib.contextmanager
def _inheritable(api, handle):
    """*handle* (None: nothing) is inheritable inside the block and private after it, however
    it ends. A restore that Windows refuses raises with the handle still inheritable: the caller
    closes it before any other process creation."""
    if handle is None:
        yield
        return
    try:
        _check(api.SetHandleInformation(handle, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT),
               'SetHandleInformation')
        yield
    finally:
        _check(api.SetHandleInformation(handle, HANDLE_FLAG_INHERIT, 0), 'SetHandleInformation')


def _open_stream(api, handle, mode):
    """A binary file over *handle*, which it takes: a failure closes it."""
    try:
        import msvcrt
        fd = msvcrt.open_osfhandle(handle, 0)
    except BaseException:
        api.CloseHandle(handle)
        raise
    try:
        return os.fdopen(fd, mode)
    except BaseException:
        os.close(fd)
        raise


class Child:
    def __init__(self, process, thread, pid, create_time, stdin, stdout, stderr):
        self.process_handle, self.thread_handle = process, thread
        self.pid, self.create_time, self.resumed = pid, create_time, False
        self.stdin, self.stdout, self.stderr = stdin, stdout, stderr
        self.closed = False

    def handle(self):
        if self.closed:
            raise RuntimeError('the child is closed')
        return self.process_handle


class NativeBindings:
    def __init__(self):
        if isolation.WindowsBoundary is None:
            raise RuntimeError('the AppContainer bindings need Windows')
        self._jobs = isolation.WindowsBoundary()

    # ── the profile ──

    def create_profile(self, name):
        _own_profile(name)
        api = w32.api()
        sid = PTR()
        _hresult('CreateAppContainerProfile',
                 api.CreateAppContainerProfile(name, name, name, None, 0, c.byref(sid)))
        try:
            try:
                text = _sid_text(api, sid)
                hr, root = _folder_of(api, text)
                _hresult('GetAppContainerFolderPath', hr)
            finally:
                api.FreeSid(sid)
            return text, root
        except BaseException as err:    # the caller is told of no profile: leave none
            try:
                self.delete_profile(name)
            except Exception as left:
                raise RuntimeError('the profile %s was left behind: %s' % (name, left)) from err
            raise

    def delete_profile(self, name):
        _own_profile(name)
        hr = w32.api().DeleteAppContainerProfile(name)
        if hr & 0xFFFFFFFF != ERROR_NOT_FOUND_HR:       # already gone; the caller reads it back
            _hresult('DeleteAppContainerProfile', hr)

    def derive_sid(self, name):
        """The SID text *name* derives. It only hashes the name: no profile is needed or made."""
        api = w32.api()
        sid = PTR()
        try:
            _hresult('DeriveAppContainerSidFromAppContainerName',
                     api.DeriveAppContainerSidFromAppContainerName(name, c.byref(sid)))
            return _sid_text(api, sid)
        finally:
            if sid.value:
                api.FreeSid(sid)

    def profile_exists(self, name):
        api = w32.api()
        text = self.derive_sid(name)
        # Absence is proved by GetAppContainerFolderPath on the SID (deriving the SID only hashes
        # the name): build 26300 answered S_OK with the profile present and 0x80070002 before its
        # create and after its delete. Any other answer proves nothing.
        hr, _ = _folder_of(api, text)
        if hr == S_OK:
            return True
        if hr == ERROR_FILE_NOT_FOUND_HR:
            return False
        raise Win32Error('GetAppContainerFolderPath', hex(hr))

    # ── the launch ──

    def create_suspended(self, job, argv, env, cwd, sid, extra=None):
        argv = [os.fspath(a) for a in argv]
        cwd = os.fspath(cwd)
        if job is None:
            raise ValueError('the child needs the Job it is born in')
        # .exe only: a batch file runs through cmd.exe, whose quoting list2cmdline does not do
        if not (ntpath.isabs(argv[0]) and ntpath.splitdrive(argv[0])[0]
                and argv[0].lower().endswith('.exe')):
            raise ValueError('the program is an absolute path to an .exe')
        if any('\0' in text for text in (*argv, cwd)):
            raise ValueError('NUL in the arguments or the working directory')
        if extra is not None and not (type(extra) is int and extra > 0):
            raise ValueError('the extra handle is a handle value')
        command = c.create_unicode_buffer(subprocess.list2cmdline(argv))
        environment = environment_block(env)    # always passed: none would inherit Core's
        api = w32.api()

        # `undo` runs only on failure; `scope` on every way out, its first entry last
        with contextlib.ExitStack() as undo, contextlib.ExitStack() as scope:
            package_sid = PTR()
            _check(api.ConvertStringSidToSidW(sid, c.byref(package_sid)),
                   'ConvertStringSidToSidW')
            scope.callback(api.LocalFree, package_sid)

            child_ends, parent_ends = [], []
            for child_reads in (True, False, False):    # stdin, stdout, stderr
                read, write = HANDLE(), HANDLE()
                _check(api.CreatePipe(c.byref(read), c.byref(write), None, 0), 'CreatePipe')
                theirs, ours = (read, write) if child_reads else (write, read)
                scope.callback(api.CloseHandle, theirs.value)
                undo.callback(self._close_unwrapped, api, parent_ends, ours.value)
                parent_ends.append(ours.value)
                _check(api.SetHandleInformation(theirs.value, HANDLE_FLAG_INHERIT,
                                                HANDLE_FLAG_INHERIT), 'SetHandleInformation')
                child_ends.append(theirs.value)

            # the list points at these: they live until it is deleted
            capabilities = w32.SECURITY_CAPABILITIES(package_sid, None,
                                                     len(appcontainer_spec.CAPABILITIES), 0)
            jobs = (HANDLE * 1)(job)
            handles = child_ends if extra is None else [*child_ends, extra]
            inherited = (HANDLE * len(handles))(*handles)
            entries = ((w32.ATTR_SECURITY_CAPABILITIES, c.byref(capabilities),
                        c.sizeof(capabilities)),
                       (w32.ATTR_JOB_LIST, jobs, c.sizeof(jobs)),
                       (w32.ATTR_HANDLE_LIST, inherited, c.sizeof(inherited)))
            size = SIZE()
            sized = api.InitializeProcThreadAttributeList(None, len(entries), 0, c.byref(size))
            if sized or c.get_last_error() != ERROR_INSUFFICIENT_BUFFER:
                raise _error('InitializeProcThreadAttributeList')
            attributes = c.create_string_buffer(size.value)
            _check(api.InitializeProcThreadAttributeList(attributes, len(entries), 0,
                                                         c.byref(size)),
                   'InitializeProcThreadAttributeList')
            scope.callback(api.DeleteProcThreadAttributeList, attributes)
            for attribute, value, length in entries:
                _check(api.UpdateProcThreadAttribute(attributes, 0, attribute, value, length,
                                                     None, None), 'UpdateProcThreadAttribute')

            startup = StartupInfoEx()
            startup.startup.cb = c.sizeof(startup)
            startup.startup.flags = STARTF_USESTDHANDLES
            startup.startup.stdin, startup.startup.stdout, startup.startup.stderr = child_ends
            startup.attributes = c.cast(attributes, PTR)
            info = ProcessInformation()
            with _inheritable(api, extra):
                _check(api.CreateProcessW(argv[0], command, None, None, True, CREATION_FLAGS,
                                          environment, cwd, c.byref(startup), c.byref(info)),
                       'CreateProcessW')
                undo.callback(api.CloseHandle, info.process)
                undo.callback(api.CloseHandle, info.thread)
                undo.callback(self._abandon, api, info.process, info.pid)

            times = [FileTime() for _ in range(4)]
            _check(api.GetProcessTimes(info.process, *(c.byref(t) for t in times)),
                   'GetProcessTimes')
            streams = []
            for mode in ('wb', 'rb', 'rb'):
                streams.append(_open_stream(api, parent_ends.pop(0), mode))
                undo.callback(streams[-1].close)
            child = Child(info.process, info.thread, info.pid,
                          times[0].high << 32 | times[0].low, *streams)
            scope.close()           # a release that fails still undoes the child
            undo.pop_all()
            return child

    @staticmethod
    def _close_unwrapped(api, parent_ends, handle):
        if handle in parent_ends:       # a wrapped one is its stream's to close
            api.CloseHandle(handle)

    @staticmethod
    def _abandon(api, process, pid):
        api.TerminateProcess(process, 1)
        if api.WaitForSingleObject(process, ABANDON_WAIT_MS) != WAIT_OBJECT_0:
            raise RuntimeError('the suspended process %d was left in its Job' % pid)

    # ── the child ──

    def is_in_job(self, job, proc):
        if not job:                     # Windows would answer whether it is in any Job
            raise ValueError('no Job to ask about')
        result = BOOL()
        _check(w32.api().IsProcessInJob(proc.handle(), job, c.byref(result)), 'IsProcessInJob')
        return bool(result.value)

    def resume(self, proc):
        proc.handle()
        if proc.resumed:
            raise RuntimeError('the child was already resumed')
        proc.resumed = True
        previous = w32.api().ResumeThread(proc.thread_handle)
        if previous == 0xFFFFFFFF:
            raise _error('ResumeThread')
        if previous != 1:
            raise RuntimeError('the suspend count was %d, not one' % previous)

    def wait(self, proc, timeout):
        api = w32.api()
        ms = INFINITE if timeout is None else min(max(0, math.ceil(timeout * 1000)), INFINITE - 1)
        status = api.WaitForSingleObject(proc.handle(), ms)
        if status == WAIT_TIMEOUT:
            return None
        if status != WAIT_OBJECT_0:
            raise _error('WaitForSingleObject')
        code = DWORD()
        _check(api.GetExitCodeProcess(proc.handle(), c.byref(code)), 'GetExitCodeProcess')
        return code.value

    def terminate(self, proc):
        _check(w32.api().TerminateProcess(proc.handle(), 1), 'TerminateProcess')

    def close_process(self, proc):
        """Every handle of the child, once; a failed close skips none."""
        if proc.closed:
            return
        proc.closed = True
        api = w32.api()

        def close(handle):
            _check(api.CloseHandle(handle), 'CloseHandle')

        def close_stdin():
            try:
                proc.stdin.close()
            except OSError as err:  # unflushed input to an ended child: Windows says EPIPE or EINVAL
                if err.errno not in (errno.EPIPE, errno.EINVAL):
                    raise

        with contextlib.ExitStack() as cleanup:         # runs last first
            cleanup.callback(close, proc.process_handle)
            cleanup.callback(close, proc.thread_handle)
            cleanup.callback(proc.stderr.close)
            cleanup.callback(proc.stdout.close)
            cleanup.callback(close_stdin)

    # ── the Job and the pid: the boundary's own readings ──

    def terminate_job(self, job):
        self._jobs.terminate_job(job)

    def job_active_processes(self, job):
        return self._jobs.job_active_processes(job)

    def process_started(self, pid):
        return self._jobs.process_started(pid)
