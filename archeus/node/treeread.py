"""Core's own reading of a worktree: git is never given the folder. A file or a folder is
opened once and judged from its handle (no link, inside the worktree by its final path)
before a byte of it is read or a name in it is listed. Windows only, as the guarded Git
call is."""

import ctypes
import functools
import os
import stat
import struct
import time
from collections import namedtuple

_READ, _SHARE_ALL, _OPEN_EXISTING = 0x80000000, 7, 3
_NO_FOLLOW, _FOLDER_TOO = 0x00200000, 0x02000000
_REPARSE_OR_FOLDER = stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_DIRECTORY
#: information classes of GetFileInformationByHandleEx
_BASIC, _LIST_ON, _LIST_FIRST = 0, 14, 15
#: FILE_FULL_DIR_INFO up to the name
_DIR_ENTRY = struct.Struct('<II6qIII')
_NO_MORE_FILES, _NO_FILE = 18, 2
_EPOCH = 116444736000000000                     # 1970 in FILETIME units

#: what a listing says of a name, as `os.stat_result` calls it
Entry = namedtuple('Entry', 'st_mode st_size st_mtime_ns st_file_attributes')


class HardLinked(OSError):
    """The file has more than one name; none of it was read."""


@functools.lru_cache(maxsize=1)
def _kernel32():
    from ctypes import wintypes as w
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD,
                              w.HANDLE]
    k.CreateFileW.restype = w.HANDLE
    k.GetFinalPathNameByHandleW.argtypes = [w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD]
    k.CloseHandle.argtypes = [w.HANDLE]
    k.GetFileInformationByHandleEx.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    return k


def _as_written(path):
    """With no Win32 rewriting of a name (a trailing dot, a device's name)."""
    return '\\\\?\\' + path if path[1:3] == ':\\' else path


def _open(k, path, flags):
    path = _as_written(path)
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


def _info(k, handle, kind, size):
    out = ctypes.create_string_buffer(size)
    if not k.GetFileInformationByHandleEx(handle, kind, out, size):
        raise ctypes.WinError(ctypes.get_last_error())
    return out.raw


def _inside(k, handle, final, parts):
    if _final(k, handle).lower() != '\\'.join((final, *parts)).lower():
        raise OSError('not inside the worktree')


def listing(folder, final, parts, limit=None, deadline=None):
    """({name: Entry}, whether cut) of the folder *parts* below *folder*, listed from the
    handle it was judged by. It stops one name past *limit*, or at *deadline*."""
    k = _kernel32()
    handle = _open(k, os.path.join(os.path.abspath(folder), *parts), _NO_FOLLOW | _FOLDER_TOO)
    try:
        _inside(k, handle, final, parts)
        attributes = struct.unpack_from('<I', _info(k, handle, _BASIC, 40), 32)[0]
        if attributes & _REPARSE_OR_FOLDER != stat.FILE_ATTRIBUTE_DIRECTORY:
            raise OSError('not an ordinary folder')
        out, buf, kind = {}, ctypes.create_string_buffer(65536), _LIST_FIRST
        while deadline is None or time.monotonic() <= deadline:
            if not k.GetFileInformationByHandleEx(handle, kind, buf, len(buf)):
                error = ctypes.get_last_error()
                if error in (_NO_MORE_FILES, _NO_FILE):
                    return out, False
                raise ctypes.WinError(error)
            data, at, kind = buf.raw, 0, _LIST_ON
            while True:
                (step, _index, _born, _used, written, _changed, size, _room, attributes,
                 length, _ea) = _DIR_ENTRY.unpack_from(data, at)
                start = at + _DIR_ENTRY.size
                name = data[start:start + length].decode('utf-16-le', 'surrogatepass')
                if name not in ('.', '..'):
                    mode = stat.S_IFDIR if attributes & stat.FILE_ATTRIBUTE_DIRECTORY \
                        else stat.S_IFREG
                    out[name] = Entry(mode, size, (written - _EPOCH) * 100, attributes)
                    if limit is not None and len(out) > limit:
                        return out, True
                if not step:
                    break
                at += step
        return out, True
    finally:
        k.CloseHandle(handle)


def stats(folder, deadline, names):
    """What each of the files *names* (parts below *folder*) says of itself: a listing's
    size and time are old while a name the file was written through is still open, or
    when it was written through another one. An OSError in place of an answer, None for
    what was not asked by *deadline*. No content is read."""
    root = _as_written(os.path.abspath(folder))
    out = []
    for parts in names:
        if time.monotonic() > deadline:
            out.append(None)
            continue
        try:
            out.append(os.lstat('\\'.join((root, *parts))))
        except OSError as e:
            out.append(e)
    return out


def read(folder, final, parts, limit):
    """At most *limit* bytes of the file *parts* (names as their folders list them) below
    *folder*, whose `final_path` is *final*; OSError when it is not that very file."""
    import msvcrt
    k = _kernel32()
    handle = _open(k, os.path.join(os.path.abspath(folder), *parts), _NO_FOLLOW)
    try:
        _inside(k, handle, final, parts)
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    except BaseException:
        k.CloseHandle(handle)
        raise
    with os.fdopen(fd, 'rb') as f:              # closes the handle
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_file_attributes & _REPARSE_OR_FOLDER:
            raise OSError('not an ordinary file')
        if st.st_nlink > 1:                     # the other name may be anywhere
            raise HardLinked('more than one name')
        return f.read(limit)
