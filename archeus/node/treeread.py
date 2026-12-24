"""Core's own reading of a worktree's files: git is never given the folder. A file is
opened once and judged from its handle (an ordinary file, no link, inside the worktree by
its final path) before a byte of it is read. Windows only, as the guarded Git call is."""

import ctypes
import os
import stat

_READ, _SHARE_ALL, _OPEN_EXISTING = 0x80000000, 7, 3
_NO_FOLLOW, _FOLDER_TOO = 0x00200000, 0x02000000
_REPARSE_OR_FOLDER = stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_DIRECTORY


def _kernel32():
    from ctypes import wintypes as w
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD,
                              w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.GetFinalPathNameByHandleW.argtypes = [w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    return k


def _open(k, path, flags):
    # as written, with no Win32 rewriting of a name (a trailing dot, a device's name)
    if path[1:3] == ':\\':
        path = '\\\\?\\' + path
    handle = k.CreateFileW(path, _READ, _SHARE_ALL, None, _OPEN_EXISTING, flags, None)
    if handle in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def _final(k, handle):
    out = ctypes.create_unicode_buffer(32768)
    if not 0 < k.GetFinalPathNameByHandleW(handle, out, len(out), 0) < len(out):
        raise ctypes.WinError(ctypes.get_last_error())
    return out.value


def final_path(folder):
    """What the folder is called from its handle, for `read` to compare with."""
    k = _kernel32()
    handle = _open(k, os.path.abspath(folder), _NO_FOLLOW | _FOLDER_TOO)
    try:
        return _final(k, handle).rstrip('\\')
    finally:
        k.CloseHandle(handle)


def read(folder, final, parts, limit):
    """At most *limit* bytes of the file *parts* (names as their folders list them) below
    *folder*, whose `final_path` is *final*; OSError when it is not that very file."""
    import msvcrt
    k = _kernel32()
    handle = _open(k, os.path.join(os.path.abspath(folder), *parts), _NO_FOLLOW)
    try:
        if _final(k, handle).lower() != '\\'.join((final, *parts)).lower():
            raise OSError('not inside the worktree')
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    except BaseException:
        k.CloseHandle(handle)
        raise
    with os.fdopen(fd, 'rb') as f:              # closes the handle
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_file_attributes & _REPARSE_OR_FOLDER:
            raise OSError('not an ordinary file')
        return f.read(limit)
