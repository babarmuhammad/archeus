"""Core's pipe to one isolated execution, both ends opened by Core (ADR-0054 slice 5b; owner
Q474, Q475, Q487). The container cannot open it by name: its one program is given the handle.

No production code launches with it yet and none of it has run natively: every test replaces
win32_appcontainer.api(). The launch is

    with pair.client() as handle:           # once; Core's copy is closed on the way out
        child = bindings.create_suspended(..., extra=handle)
    bindings.resume(child)

The broker reads `io.BufferedReader(pair.server)` and writes `pair.server.write`. End a blocked
read with `pair.server.close()`, never the wrapper's close: that one waits for the read.
"""
import contextlib
import ctypes as c
import io
import os
import re
import threading

from . import appcontainer_spec, isolation
from . import win32_appcontainer as w32
from .appcontainer_native import _check, _error, _sid_text
from .win32_mxc import DWORD, HANDLE, INVALID_HANDLE, PTR, SecurityAttributes, Win32Error

# duplex, first instance only, overlapped (so that a close can cancel a read)
OPEN_MODE = 0x3 | 0x80000 | 0x40000000
PIPE_MODE = 0x8                 # bytes, blocking, no remote client
BUFFER = 65536
CLIENT_ACCESS = 0xC0000000      # GENERIC_READ | GENERIC_WRITE, synchronous: as the probes opened it
OPEN_EXISTING = 3
TOKEN_QUERY, TOKEN_USER = 0x8, 1
SE_KERNEL_OBJECT, DACL_SECURITY_INFORMATION, ACL_SIZE_CLASS = 6, 4, 2
ERROR_PIPE_CONNECTED, ERROR_IO_PENDING = 535, 997
ERROR_OPERATION_ABORTED, ERROR_NOT_FOUND = 995, 1168
#: what a read answers when there is nothing more: broken, no process on the other end, cancelled
ENDED = (109, 233, ERROR_OPERATION_ABORTED)


class PipeRefused(RuntimeError):
    pass


#: memory of the operations the kernel may still be writing into, by id of the OVERLAPPED. An
#: entry goes only when the operation is known to be over: otherwise it outlives every object here
_UNSETTLED = {}


def _settled(api, handle, overlapped):
    """Cancel this one operation and wait until the kernel has let go of its memory. False:
    Windows refused the cancel, so it may still be running."""
    if not api.CancelIoEx(handle, c.byref(overlapped)):
        return c.get_last_error() == ERROR_NOT_FOUND        # nothing of it is in flight
    done = DWORD()
    api.GetOverlappedResult(handle, c.byref(overlapped), c.byref(done), True)
    return True


def _user_sid(api):
    token = HANDLE()
    _check(api.OpenProcessToken(api.GetCurrentProcess(), TOKEN_QUERY, c.byref(token)),
           'OpenProcessToken')
    try:
        user, needed = c.create_string_buffer(512), DWORD()
        _check(api.GetTokenInformation(token.value, TOKEN_USER, user, len(user),
                                       c.byref(needed)), 'GetTokenInformation')
        return _sid_text(api, c.cast(user, c.POINTER(PTR))[0])
    finally:
        api.CloseHandle(token.value)


def _connected(api, server):
    """Core's client end is already open, so the only good answer is "already connected"."""
    event = api.CreateEventW(None, True, False, None)
    _check(event, 'CreateEventW')
    overlapped = w32.OVERLAPPED(event=event)
    key, pending, code = id(overlapped), False, 0
    try:
        _UNSETTLED[key] = (overlapped,)
        pending = True
        if not api.ConnectNamedPipe(server, c.byref(overlapped)):
            code = c.get_last_error()
        pending = code == ERROR_IO_PENDING
        if code != ERROR_PIPE_CONNECTED:
            raise PipeRefused('the server does not say connected (%d)' % code)
    finally:
        if pending:
            pending = not _settled(api, server, overlapped)
        if not pending:
            del _UNSETTLED[key]
            api.CloseHandle(event)


def _check_access_list(api, server, sid):
    """The list on the object itself: one plain allow entry, this user, read and write."""
    dacl, descriptor = PTR(), PTR()
    status = api.GetSecurityInfo(server, SE_KERNEL_OBJECT, DACL_SECURITY_INFORMATION, None, None,
                                 c.byref(dacl), None, c.byref(descriptor))
    if status:
        raise Win32Error('GetSecurityInfo', status)
    try:
        if not dacl.value:
            raise PipeRefused('the pipe has no access list: everyone is admitted')
        info = w32.ACL_SIZE_INFORMATION()
        _check(api.GetAclInformation(dacl.value, c.byref(info), c.sizeof(info), ACL_SIZE_CLASS),
               'GetAclInformation')
        if info.count != 1:
            raise PipeRefused('the access list has %d entries' % info.count)
        ace = PTR()
        _check(api.GetAce(dacl.value, 0, c.byref(ace)), 'GetAce')
        size = c.c_uint16.from_address(ace.value + 2).value
        if ace.value + size > dacl.value + info.in_use:
            raise PipeRefused('the entry runs past the access list')
        entry = isolation.parse_ace(c.string_at(ace.value, size))
        if entry != (0, sid, appcontainer_spec.PIPE_RIGHTS, 0):
            raise PipeRefused('the access list does not grant exactly the one entry')
    finally:
        api.LocalFree(descriptor)


def open_pair(name):
    """Both ends of a new pipe under *name* (broker.pipe_name), or nothing: any answer that
    does not show both ends to be Core's own closes them and raises."""
    if not re.fullmatch(r'archeus\.pv20\.broker\.[\w.-]+', name, re.ASCII):
        raise ValueError('not a broker pipe name')
    path = '\\\\.\\pipe\\' + name
    api = w32.api()
    # `undo` runs only on failure; `scope` on every way out
    with contextlib.ExitStack() as undo, contextlib.ExitStack() as scope:
        sid = _user_sid(api)
        descriptor = PTR()
        _check(api.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            appcontainer_spec.pipe_sddl(sid), 1, c.byref(descriptor), None),
            'ConvertStringSecurityDescriptorToSecurityDescriptorW')
        scope.callback(api.LocalFree, descriptor)
        security = SecurityAttributes(c.sizeof(SecurityAttributes), descriptor, False)
        server = api.CreateNamedPipeW(path, OPEN_MODE, PIPE_MODE, 1, BUFFER, BUFFER, 0,
                                      c.byref(security))
        _check(server not in (None, INVALID_HANDLE), 'CreateNamedPipeW')
        undo.callback(api.CloseHandle, server)
        client = api.CreateFileW(path, CLIENT_ACCESS, 0, None, OPEN_EXISTING, 0, None)
        _check(client not in (None, INVALID_HANDLE), 'CreateFileW')
        undo.callback(api.CloseHandle, client)
        _connected(api, server)
        pid = DWORD()
        _check(api.GetNamedPipeClientProcessId(server, c.byref(pid)),
               'GetNamedPipeClientProcessId')
        if pid.value != os.getpid():
            raise PipeRefused('the client of the pipe is pid %d, not Core' % pid.value)
        _check_access_list(api, server, sid)
        scope.close()
        # last, and `undo` disarmed first: a collected stream closes its handle, so an interrupt
        # here must leave a handle open rather than close it twice
        undo.pop_all()
        return PipePair(api, server, client)


class _Closed:
    """Closes a handle once. A refusal is final, the handle is not ours to name again, so
    every later close raises it too: whoever closes last must not take it for clean."""
    _refusal = None

    def _shut(self, handle):
        if handle is not None:
            try:
                _check(self._api.CloseHandle(handle), 'CloseHandle')
            except Exception as err:
                self._refusal = err
                raise

    def _still_refused(self):
        if self._refusal is not None:
            raise PipeRefused('a handle of the pipe was not closed') from self._refusal


class PipePair(_Closed):
    def __init__(self, api, server, client):
        self._api, self._client, self._lent = api, client, False
        self._lock = threading.Lock()
        self.server = PipeStream(api, server)          # last: nothing after it can fail

    @contextlib.contextmanager
    def client(self):
        """The client handle, once, for one process creation; closed on the way out."""
        mine = False
        try:
            with self._lock:
                if self._lent or self._client is None:
                    raise RuntimeError('the client end is given once')
                mine = True
                self._lent = True
            yield self._client
        finally:
            if mine:
                with self._lock:
                    handle, self._client = self._client, None
                self._shut(handle)

    def close(self):
        """Both ends, each once. A lent client end is left to its borrower: a creation may
        be naming the handle."""
        handle = None
        with self._lock:
            if not self._lent:
                handle, self._client = self._client, None
        try:
            self._shut(handle)
        finally:
            self.server.close()
        self._still_refused()


class PipeStream(_Closed, io.RawIOBase):
    """The server end. Every read and write is overlapped and issued under the lock, so
    close() cancels all that exist and no new one starts; the handle is closed by close()
    when none is running and otherwise by the last one out."""

    def __init__(self, api, handle):
        self._api, self._handle = api, handle
        self._lock = threading.Lock()
        self._running, self._ending = 0, False

    def readable(self):
        return True

    def writable(self):
        return True

    def readinto(self, buffer):
        view = memoryview(buffer).cast('B')
        if not view:
            return 0
        data = c.create_string_buffer(len(view))
        count = 0
        while not count:        # a zero-byte write by the peer completes a read with nothing
            count, code = self._transfer('ReadFile', data, len(view))
            if code in ENDED:
                return 0
            if code:
                raise OSError('ReadFile: winerror=%d' % code)
        view[:count] = data.raw[:count]
        return count

    def write(self, data):
        data, sent = bytes(data), 0
        while sent < len(data):
            chunk = data[sent:sent + BUFFER]
            count, code = self._transfer('WriteFile', chunk, len(chunk))
            if code or not count:
                raise BrokenPipeError('WriteFile: winerror=%d' % code)
            sent += count
        return sent

    def _transfer(self, call, buffer, size):
        """(bytes moved, 0) or (0, the Windows error)."""
        api, done = self._api, DWORD()
        event = api.CreateEventW(None, True, False, None)
        _check(event, 'CreateEventW')
        overlapped = w32.OVERLAPPED(event=event)
        key, handle, counted, pending = id(overlapped), None, False, False
        try:
            with self._lock:
                if self._ending:
                    return 0, ERROR_OPERATION_ABORTED
                handle = self._handle
                self._running += 1
                counted = True
                # before the call: whatever is raised from here, the memory stays referenced
                _UNSETTLED[key] = (buffer, overlapped)
                pending = True
                if not getattr(api, call)(handle, buffer, size, None, c.byref(overlapped)):
                    code = c.get_last_error()
                    if code != ERROR_IO_PENDING:
                        pending = False
                        return 0, code
            # waits until the kernel is done with `buffer` and `overlapped`
            ok = api.GetOverlappedResult(handle, c.byref(overlapped), c.byref(done), True)
            pending = False
            return (done.value, 0) if ok else (0, c.get_last_error())
        finally:
            if pending:
                pending = not _settled(api, handle, overlapped)
            # an operation that may still run keeps its event, and the handle stays counted
            if not pending:
                _UNSETTLED.pop(key, None)
                try:
                    if counted:
                        with self._lock:
                            self._running -= 1
                            if self._ending and not self._running:
                                self._release()
                finally:
                    api.CloseHandle(event)

    def _release(self):
        handle, self._handle = self._handle, None
        self._shut(handle)

    def close(self):
        with self._lock:
            if self._handle is None:
                return self._still_refused()
            self._ending = True
            if not self._running:
                super().close()         # first: a refused handle must not make the finalizer raise
                self._release()
            elif (not self._api.CancelIoEx(self._handle, None)
                    and c.get_last_error() != ERROR_NOT_FOUND):
                raise _error('CancelIoEx')      # the handle stays: close() again retries
        super().close()
