"""The one place that changes a Windows access list (ADR-0054 "Access entries", owner Q504).

It adds and removes the entry of one protected run's app container, on a folder that
`appcontainer_grants` has checked is Core's own for that run and has logged first. It holds no
rule about which folders those are, and it calls neither the log nor `Isolation`.

`AclWriter` works on the calls handed to it. `real_api` hands out the real ones and is closed with
native runs, and nothing builds a writer: no test has run any of this against Windows.

A folder is opened without following a link, checked through the handle that was opened, and
written through that same handle. Every other entry of its list is handed back unchanged and a
list that cannot be read in full is refused. Windows then works the inherited entries out again,
here and below (ADR-0054 says what that can change).
"""
import ctypes as c
import re
import struct
import types

from . import mxc
from .win32_mxc import BOOL, DWORD, HANDLE, PTR

#: exactly what each rule of the grant inventory asks for: modify, and read with execute
MASKS = {'rw': 0x1301BF, 'rx': 0x1200A9}
INHERIT_TO_CHILDREN = 0x3           # object and container inherit
INHERITED = 0x10
ALLOW = 0x0
MAX_PATH_CHARS = 32768

READ_CONTROL, WRITE_DAC, FILE_READ_ATTRIBUTES = 0x20000, 0x40000, 0x80
SHARE_ALL, OPEN_EXISTING = 0x7, 3
# a folder, and the link itself where the name is one
OPEN_FLAGS = 0x02000000 | 0x00200000
ATTRIBUTE_DIRECTORY, ATTRIBUTE_REPARSE_POINT = 0x10, 0x400
FILE_ATTRIBUTE_TAG_INFO_CLASS, FILE_ID_INFO_CLASS, EXTENDED_FILE_ID_TYPE = 9, 18, 2
SE_FILE_OBJECT, DACL_INFORMATION = 1, 0x4
PROTECTED_DACL, UNPROTECTED_DACL = 0x80000000, 0x20000000
SE_DACL_PRESENT, SE_DACL_PROTECTED = 0x4, 0x1000


class FILE_ATTRIBUTE_TAG_INFO(c.Structure):
    _fields_ = [('attributes', DWORD), ('reparse_tag', DWORD)]


class FILE_ID_INFO(c.Structure):
    _fields_ = [('volume', c.c_uint64), ('id', c.c_ubyte * 16)]


class FILE_ID_DESCRIPTOR(c.Structure):
    _fields_ = [('size', DWORD), ('type', c.c_int), ('id', c.c_ubyte * 16)]


SIGNATURES = {
    'kernel32': {
        'CreateFileW': ([c.c_wchar_p, DWORD, DWORD, PTR, DWORD, DWORD, HANDLE], HANDLE),
        'OpenFileById': ([HANDLE, c.POINTER(FILE_ID_DESCRIPTOR), DWORD, DWORD, PTR, DWORD],
                         HANDLE),
        'GetFileInformationByHandleEx': ([HANDLE, c.c_int, PTR, DWORD], BOOL),
        'GetFinalPathNameByHandleW': ([HANDLE, c.c_wchar_p, DWORD, DWORD], DWORD),
        'CloseHandle': ([HANDLE], BOOL),
        'LocalFree': ([PTR], PTR),
    },
    'advapi32': {
        'GetSecurityInfo': (
            [HANDLE, c.c_int, DWORD, PTR, PTR, c.POINTER(PTR), PTR, c.POINTER(PTR)], DWORD),
        'GetSecurityDescriptorControl': (
            [PTR, c.POINTER(c.c_uint16), c.POINTER(DWORD)], BOOL),
        'SetSecurityInfo': ([HANDLE, c.c_int, DWORD, PTR, PTR, PTR, PTR], DWORD),
    },
}


class AclError(Exception):
    pass


def real_api():
    if mxc.NATIVE_RUN_ENABLED is not True:
        raise AclError('the real access list calls are closed')
    bound = {'last_error': c.get_last_error}
    for dll, signatures in SIGNATURES.items():
        lib = c.WinDLL(dll, use_last_error=True)
        for name, (argtypes, restype) in signatures.items():
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = argtypes, restype
            bound[name] = fn
    return types.SimpleNamespace(**bound)


def _package_sid(sid):
    """The bytes of one app container's SID: eight sub-authorities under the app package
    authority, so neither of the two groups that mean every container."""
    if isinstance(sid, str) and re.fullmatch(r'S-1-15-2(-[0-9]{1,10}){7}', sid):
        subs = [int(part) for part in sid.split('-')[3:]]
        if max(subs) < 2 ** 32:
            return (bytes([1, len(subs)]) + (15).to_bytes(6, 'big')
                    + struct.pack('<%dI' % len(subs), *subs))
    raise AclError('not an app container SID: %r' % (sid,))


def _entries(acl):
    """The entries of a list as their own bytes, or `AclError` where a byte of it is not
    accounted for."""
    revision, _, size, count, _ = struct.unpack_from('<BBHHH', acl)
    if revision not in (2, 4) or size != len(acl):
        raise AclError('an access list of revision %d and size %d' % (revision, size))
    found, at = [], 8
    for _ in range(count):
        length = struct.unpack_from('<H', acl, at + 2)[0] if at + 4 <= size else 0
        if length < 4 or length % 4 or at + length > size:
            raise AclError('an access list entry that does not fit')
        found.append(acl[at:at + length])
        at += length
    if any(acl[at:]):
        raise AclError('bytes of the access list belong to no entry')
    return found


def _rewritten(acl, sid, mask):
    """*acl* without the explicit allow entries of *sid*, with one of *mask* after the explicit
    ones when there is a mask; and whether any was taken out."""
    old = _entries(acl)
    kept = [e for e in old
            if not (e[0] == ALLOW and not e[1] & INHERITED and e[8:8 + len(sid)] == sid)]
    removed = len(kept) != len(old)
    if mask is not None:
        at = next((i for i, e in enumerate(kept) if e[1] & INHERITED), len(kept))
        kept.insert(at, struct.pack('<BBHI', ALLOW, INHERIT_TO_CHILDREN, 8 + len(sid), mask) + sid)
    body = b''.join(kept)
    if 8 + len(body) > 0xFFFF:
        raise AclError('the access list would be too long')
    return struct.pack('<BBHHH', acl[0], 0, 8 + len(body), len(kept), 0) + body, removed


class Folder:
    """One open folder. `id` names it wherever it is moved to, `path` is where the handle says
    it stands."""

    def __init__(self, api, handle):
        self.api, self.handle = api, handle
        tag, ident = FILE_ATTRIBUTE_TAG_INFO(), FILE_ID_INFO()
        self._info(FILE_ATTRIBUTE_TAG_INFO_CLASS, tag)
        if not tag.attributes & ATTRIBUTE_DIRECTORY or tag.attributes & ATTRIBUTE_REPARSE_POINT:
            raise AclError('a link, or no folder: attributes 0x%x' % tag.attributes)
        self._info(FILE_ID_INFO_CLASS, ident)
        self.id = '%016x-%s' % (ident.volume, bytes(ident.id).hex())
        name = c.create_unicode_buffer(MAX_PATH_CHARS)
        length = api.GetFinalPathNameByHandleW(handle, name, MAX_PATH_CHARS, 0)
        if not 0 < length < MAX_PATH_CHARS:
            raise AclError('GetFinalPathNameByHandleW: %s' % api.last_error())
        path = name.value
        self.path = path[4:] if path.startswith('\\\\?\\') else path

    def _info(self, kind, out):
        if not self.api.GetFileInformationByHandleEx(self.handle, kind, c.byref(out),
                                                     c.sizeof(out)):
            raise AclError('GetFileInformationByHandleEx: %s' % self.api.last_error())

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.api.CloseHandle(self.handle)

    def grant(self, sid, access):
        if access not in MASKS:
            raise AclError('access %r' % (access,))
        self._write(sid, MASKS[access], True)

    def revoke(self, sid, *, again=False):
        """Without an entry of *sid* nothing is written, unless *again*: a write that was cut
        short may have left copies inside, and only another write reaches them."""
        self._write(sid, None, again)

    def _write(self, sid, mask, always):
        sid = _package_sid(sid)
        api = self.api
        acl, descriptor = PTR(), PTR()
        try:
            error = api.GetSecurityInfo(self.handle, SE_FILE_OBJECT, DACL_INFORMATION, None,
                                        None, c.byref(acl), None, c.byref(descriptor))
            if error:
                raise AclError('GetSecurityInfo: %s' % error)
            control, revision = c.c_uint16(), DWORD()
            if not api.GetSecurityDescriptorControl(descriptor, c.byref(control),
                                                    c.byref(revision)):
                raise AclError('GetSecurityDescriptorControl: %s' % api.last_error())
            # no list grants everyone everything: writing one would take that away
            if not control.value & SE_DACL_PRESENT or not acl.value:
                raise AclError('the folder has no access list')
            size = struct.unpack('<H', c.string_at(acl.value + 2, 2))[0]
            if size < 8:
                raise AclError('an access list of size %d' % size)
            new, removed = _rewritten(c.string_at(acl.value, size), sid, mask)
        finally:
            if descriptor.value:
                api.LocalFree(descriptor)
        if not (always or removed):
            return
        buffer = (DWORD * ((len(new) + 3) // 4))()      # a list is aligned to four bytes
        c.memmove(buffer, new, len(new))
        protected = PROTECTED_DACL if control.value & SE_DACL_PROTECTED else UNPROTECTED_DACL
        error = api.SetSecurityInfo(self.handle, SE_FILE_OBJECT, DACL_INFORMATION | protected,
                                    None, None, buffer, None)
        if error:
            raise AclError('the access list was not set: %s' % error)


class AclWriter:
    def __init__(self, api):
        if api is None:
            raise AclError('no calls were handed in')
        self.api = api

    def open(self, path):
        """The folder at exactly *path*. A link on the way, or a name the file system spells
        otherwise, gives another final path and is refused."""
        folder = self._folder(self.api.CreateFileW(
            path, READ_CONTROL | WRITE_DAC | FILE_READ_ATTRIBUTES, SHARE_ALL, None,
            OPEN_EXISTING, OPEN_FLAGS, None), path)
        if folder.path != path:
            folder.__exit__()
            raise AclError('%s is reached as %s' % (path, folder.path))
        return folder

    def find(self, ident, near):
        """The folder *ident* names, wherever it now is on the volume of the folder *near*."""
        api = self.api
        hint = api.CreateFileW(near, FILE_READ_ATTRIBUTES, SHARE_ALL, None, OPEN_EXISTING,
                               OPEN_FLAGS, None)
        if hint == c.c_void_p(-1).value:
            raise AclError('%s was not opened: %s' % (near, api.last_error()))
        try:
            descriptor = FILE_ID_DESCRIPTOR(size=c.sizeof(FILE_ID_DESCRIPTOR),
                                            type=EXTENDED_FILE_ID_TYPE)
            descriptor.id[:] = bytes.fromhex(ident.partition('-')[2])
            folder = self._folder(api.OpenFileById(
                hint, c.byref(descriptor), READ_CONTROL | WRITE_DAC | FILE_READ_ATTRIBUTES,
                SHARE_ALL, None, OPEN_FLAGS), ident)
        finally:
            api.CloseHandle(hint)
        if folder.id != ident:          # the same number on another volume
            folder.__exit__()
            raise AclError('%s was not found' % ident)
        return folder

    def _folder(self, handle, name):
        if handle == c.c_void_p(-1).value:
            raise AclError('%s was not opened: %s' % (name, self.api.last_error()))
        try:
            return Folder(self.api, handle)
        except BaseException:
            self.api.CloseHandle(handle)
            raise
