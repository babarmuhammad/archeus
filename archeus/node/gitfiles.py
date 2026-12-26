"""Where a repository's git and common directories are, read from its own files before
git is started on it: git is handed both and discovers nothing, so no configuration is
read that Core did not judge first. The rules are git's (`setup.c`): an explicit git
directory skips git's check of who owns a repository, so it is made here."""

import ctypes
import os
import re
import sys

from ..infra import folders

#: what git takes for the content of a HEAD
_HEAD = re.compile(rb'ref:\s*refs/|[0-9a-fA-F]{40}')
_BYTES = 1024 * 1024
BORROWED_MAX = 32
#: a line git takes for another folder than Core would: quoted, a drive without a root, a
#: control character, a name whose last space or dot Windows drops
_NOT_AS_GIT = re.compile(r'^"|^[A-Za-z]:(?![\\/])|[\0-\x1f]|[^\\/. ][. ]+(?=[\\/]|$)|\.{3}| (?=[\\/]|$)')
_ADMINISTRATORS = 'S-1-5-32-544'


def _advapi32():
    from ctypes import wintypes as w
    a = ctypes.WinDLL('advapi32', use_last_error=True)
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    a.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD] + [ctypes.c_void_p] * 5
    a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    a.ConvertStringSidToSidW.argtypes = [w.LPCWSTR, ctypes.c_void_p]
    a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p]
    a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD,
                                      ctypes.c_void_p]
    a.CheckTokenMembership.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p]
    k.GetCurrentProcess.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    k.LocalFree.argtypes = [ctypes.c_void_p]
    return a, k


def _checked(ok):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())


def _sid_text(a, k, sid):
    out = ctypes.c_void_p()
    _checked(a.ConvertSidToStringSidW(sid, ctypes.byref(out)))
    try:
        return ctypes.wstring_at(out.value)
    finally:
        k.LocalFree(out)


def owner_sid(path):
    """Who owns *path*; OSError when that cannot be read."""
    a, k = _advapi32()
    if path[1:3] in (':/', ':\\'):
        path = '\\\\?\\' + os.path.normpath(path)
    sid, descriptor = ctypes.c_void_p(), ctypes.c_void_p()
    # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION
    error = a.GetNamedSecurityInfoW(path, 1, 1, ctypes.byref(sid), None, None, None,
                                    ctypes.byref(descriptor))
    if error:
        raise ctypes.WinError(error)
    try:
        return _sid_text(a, k, sid)
    finally:
        k.LocalFree(descriptor)


def account():
    """(this process's user, whether its token is a member of Administrators)."""
    a, k = _advapi32()
    token = ctypes.c_void_p()
    _checked(a.OpenProcessToken(k.GetCurrentProcess(), 8, ctypes.byref(token)))    # TOKEN_QUERY
    try:
        user, size = ctypes.create_string_buffer(256), ctypes.c_ulong()
        _checked(a.GetTokenInformation(token, 1, user, len(user), ctypes.byref(size)))  # TokenUser
        me = _sid_text(a, k, ctypes.c_void_p.from_buffer(user))
    finally:
        k.CloseHandle(token)
    group, member = ctypes.c_void_p(), ctypes.c_int()
    _checked(a.ConvertStringSidToSidW(_ADMINISTRATORS, ctypes.byref(group)))
    try:
        _checked(a.CheckTokenMembership(None, group, ctypes.byref(member)))
    finally:
        k.LocalFree(group)
    return me, bool(member.value)


def owned(path):
    """git's `is_path_owned_by_current_sid`."""
    me, member = account()
    owner = owner_sid(path)
    return owner == me or (member and owner == _ADMINISTRATORS)


def _ours(*paths):
    """git's `ensure_valid_ownership`, with no `safe.directory`: none is read."""
    if sys.platform == 'win32':
        for path in paths:
            if not owned(path):
                raise OSError('the repository belongs to another user: %s' % path)


def _pointer(base, path, prefix=''):
    """The path the one-line file *path* names after *prefix*, relative to *base*."""
    with open(path, 'rb') as f:
        text = f.read(_BYTES).decode('utf-8', 'surrogateescape')
    if not text.startswith(prefix):
        raise OSError('not a pointer of git: %s' % path)
    return os.path.normpath(os.path.join(base, text[len(prefix):].rstrip('\r\n')))


def _common(gitdir, judged):
    """The common directory of *gitdir*, or None when git would not take it for a
    repository (`is_git_directory`)."""
    head = judged(os.path.join(gitdir, 'HEAD'))
    if os.path.islink(head):
        valid = os.readlink(head).replace('\\', '/').startswith('refs/')
    elif os.path.isfile(head):
        with open(head, 'rb') as f:
            valid = bool(_HEAD.match(f.read(256)))
    else:
        valid = False
    if not valid:
        return None
    named = os.path.join(gitdir, 'commondir')
    common = judged(_pointer(gitdir, named)) if os.path.isfile(named) else gitdir
    if all(os.path.exists(judged(os.path.join(common, d))) for d in ('objects', 'refs')):
        _borrowed(os.path.join(common, 'objects'), judged)
        return common
    return None


def _borrowed(objects, judged):
    """git reads the object folders `info/alternates` names, and those that they name:
    each is judged before git is started. What Core would not read as git does is refused."""
    todo, seen = [objects], set()
    while todo:
        at = todo.pop()
        if at in seen:
            continue
        seen.add(at)
        if len(seen) > BORROWED_MAX:
            raise OSError('the repository borrows objects from too many folders')
        names = judged(os.path.join(at, 'info', 'alternates'))
        if not os.path.isfile(names):
            continue
        with open(names, 'rb') as f:
            text = f.read(_BYTES + 1).decode('utf-8', 'surrogateescape')
        start = os.path.realpath(at)            # git starts from where a junction leads
        for line in text.split('\n'):
            if not line or line.startswith('#'):
                continue
            if len(text) > _BYTES or _NOT_AS_GIT.search(line):
                raise OSError('a list of borrowed objects Core does not read: %s' % names)
            todo.append(judged(os.path.normpath(os.path.join(start, line))))


def _as_git(*paths):
    return tuple(p.replace(os.sep, '/') for p in paths)


def git_dirs(root):
    """(git directory, common directory) of the repository holding *root*, written as
    `rev-parse --path-format=absolute` writes them, or None when there is none. A `.git`
    file that names no repository, a pointer from a local folder to a network or device
    path, and a repository that belongs to another user, raise OSError."""
    def judged(path):
        if not folders._away(root) and (folders._away(path) or folders._leads_away(path)):
            raise OSError('the repository points to a network or device path')
        return path
    here = os.path.abspath(root)
    while True:
        dot = judged(os.path.join(here, '.git'))
        if os.path.isfile(dot):
            gitdir = judged(_pointer(here, dot, 'gitdir: '))
            common = _common(gitdir, judged)
            if common is None:
                raise OSError('not a repository: %s' % gitdir)
            _ours(dot, gitdir, here)
            return _as_git(gitdir, common)
        # a `.git` folder that is not a repository is passed over, and the folder itself
        # may be one (bare)
        for gitdir in ([dot] if os.path.isdir(dot) else []) + [here]:
            common = _common(gitdir, judged)
            if common is not None:
                _ours(gitdir, here)
                return _as_git(gitdir, common)
        parent = os.path.dirname(here)
        if parent == here:
            return None
        here = parent
