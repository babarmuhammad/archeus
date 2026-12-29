"""Where a repository's git and common directories are, read from its own files before
git is started on it: git is handed both and discovers nothing, so no configuration is
read that Core did not judge first. The rules are git's (`setup.c`): an explicit git
directory skips git's check of who owns a repository, so it is made here."""

import ctypes
import logging
import os
import re
import sys
import time

from ..infra import folders
from .treeread import _as_written

#: what git takes for the content of a HEAD
_HEAD = re.compile(rb'ref:[ \t\r\n]*refs/|[0-9a-fA-F]{40}')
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


def _short(path):
    """The text of *path*; OSError when it is longer than Core reads, for git reads it whole."""
    with open(_look(path), 'rb') as f:
        data = f.read(_BYTES + 1)
    if len(data) > _BYTES:
        raise OSError('a pointer of git that is too long: %s' % path)
    return data.decode('utf-8', 'surrogateescape')


#: a drive letter without a root: Core would read it from the pointer's folder, git from
#: its own working folder
_ROOTLESS = re.compile(r'[A-Za-z]:(?![\\/])')
#: from here on Python may answer "not there" for what git, run with core.longpaths, opens
_CUT = 248


class _TooDeep(OSError):
    """A place Core cannot look at for its length."""


def _look(path):
    """*path* as Core hands it to Windows to look at: the long form for a deep one on a local
    drive. Only to look: what is judged is the ordinary text."""
    if os.name != 'nt' or len(path) < _CUT or folders._away(path):
        return path
    return _as_written(os.path.normpath(path))


def _real(path):
    """`realpath`, looking at a deep one by its long form."""
    seen = _look(path)
    real = os.path.realpath(seen)
    return real[4:] if seen != path and real.startswith('\\\\?\\') else real


def _named(text, path):
    """The path the pointer *text*, read from *path*, names."""
    text = text.rstrip('\r\n')
    if _ROOTLESS.match(text):
        raise OSError('a drive without a root: %s' % path)
    return text


def _there(folder):
    """Whether *folder* holds a `.git`; OSError when that cannot be told."""
    dot = os.path.join(folder, '.git')
    try:
        os.lstat(_look(dot))
    except PermissionError:
        return False                    # closed to git as well
    except (FileNotFoundError, NotADirectoryError):
        # where the long form cannot be used, "not there" says nothing past the length:
        # the folder's own listing does
        if len(dot) < _CUT or _look(dot) != dot:
            return False
        try:
            return any(n.lower() == '.git' for n in os.listdir(folder))
        except OSError as err:
            raise _TooDeep(dot) from err
    return True


def _pointer(base, path, prefix=''):
    """The path the one-line file *path* names after *prefix*, relative to *base*."""
    text = _short(path)
    if not text.startswith(prefix):
        raise OSError('not a pointer of git: %s' % path)
    return os.path.normpath(os.path.join(base, _named(text[len(prefix):], path)))


def _common(gitdir, judged, borrowed=True):
    """The common directory of *gitdir*, or None when git would not take it for a
    repository (`is_git_directory`). *borrowed* judges the borrowed object folders too."""
    head = judged(os.path.join(gitdir, 'HEAD'))
    if os.path.islink(_look(head)):
        valid = os.readlink(_look(head)).replace('\\', '/').startswith('refs/')
    elif os.path.isfile(_look(head)):
        with open(_look(head), 'rb') as f:
            valid = bool(_HEAD.match(f.read(256)))
    else:
        valid = False
    if not valid:
        return None
    named = judged(os.path.join(gitdir, 'commondir'))
    common = judged(_pointer(gitdir, named)) if os.path.isfile(_look(named)) else gitdir
    if all(os.path.exists(_look(judged(os.path.join(common, d)))) for d in ('objects', 'refs')):
        if borrowed:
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
        if not os.path.isfile(_look(names)):
            continue
        with open(_look(names), 'rb') as f:
            text = f.read(_BYTES + 1).decode('utf-8', 'surrogateescape')
        start = _real(at)                       # git starts from where a junction leads
        for line in text.split('\n'):
            if not line or line.startswith('#'):
                continue
            if len(text) > _BYTES or _NOT_AS_GIT.search(line):
                raise OSError('a list of borrowed objects Core does not read: %s' % names)
            todo.append(judged(os.path.normpath(os.path.join(start, line))))


def repository_inside(folder, root, common):
    """Whether git takes the `.git` in *folder*, a folder below *root*, for a repository. Git
    follows whatever it names to tell, so each step is judged before anything looks at it:
    OSError when one leads to the network, or out of *root*, *common* and *folder* itself."""
    home = os.path.splitdrive(root)[0].lower()
    away = folders._away(root)

    def far(path):      # a project that is itself away may name its own share
        return None if away and os.path.splitdrive(path)[0].lower() == home \
            else folders._away(path)
    bases = []

    def judged(path):
        if far(path) or folders._leads_away(path, judge=far, look=_look):
            raise OSError('leads to the network: %s' % path)
        if len(path) >= _CUT and _look(path) == path:
            raise _TooDeep(path)
        real = os.path.normcase(_real(path))
        if not any(real == b or real.startswith(b.rstrip(os.sep) + os.sep) for b in bases):
            raise OSError('leads out of the project: %s' % path)
        return path
    bases += [os.path.normcase(_real(p)) for p in (root, common, folder)]
    dot = judged(os.path.join(folder, '.git'))
    if not os.path.isfile(_look(dot)):
        return _common(dot, judged, borrowed=False) is not None
    text = _short(dot)
    if not text.startswith('gitdir: '):
        return False                    # no pointer: git follows nothing
    # judged as written, before `..` is worked out: a link in front of it counts
    gitdir = os.path.join(folder, _named(text[8:], dot))
    return _common(os.path.normpath(judged(gitdir)), judged, borrowed=False) is not None


def outward(root, common, staged, ignored, until):
    """A sentence naming a folder below *root* through which git could be led out of the
    project, or None. It walks where git walks: not into another repository, nor into a folder
    that *ignored* leaves out and that holds nothing recorded. *staged* is `ls-files --stage
    -z`; the repositories it records are not judged here. TimeoutError past *until*."""
    fold = str.lower                # git walks here on Windows only
    links, files, tracked = set(), set(), {''}
    for entry in filter(None, staged.split('\0')):
        what, _, name = entry.partition('\t')
        (links if what.startswith('160000 ') else files).add(fold(name))
        while '/' in name:
            name = name.rpartition('/')[0]
            tracked.add(fold(name))
    look, seen = [''], {_real(root)}

    def in_time():
        if time.monotonic() > until:
            raise TimeoutError('the look for repositories inside took too long')

    def stopped(name, at_path, why):
        logging.getLogger(__name__).warning('not handed to git: %s', at_path, exc_info=True)
        return ('Archeus did not run git here: the folder "%s" %s, then try again.'
                % (name.encode('utf-8', 'replace').decode('utf-8'), why))
    deep = 'is too deep to be checked. Move it or shorten its path'
    unread = 'could not be read. Make it readable or move it out'
    led = ('holds a .git or a link that could lead git out of the project. Remove it or '
           'move the folder out')
    while look:
        level = {}
        while look:
            in_time()
            at = look.pop()
            full = os.path.join(root, at)
            try:
                with os.scandir(_look(full)) as it:
                    entries = list(it)
            except PermissionError:
                continue            # git cannot list it either
            except OSError as err:
                long = len(full) >= _CUT
                if isinstance(err, (FileNotFoundError, NotADirectoryError)) \
                        and not (long and _look(full) == full):
                    continue        # gone since it was listed
                return stopped(at, full, deep if long else unread)
            for e in entries:
                # a symbolic link is a file to git; a junction is a folder it walks
                if e.name.lower() == '.git' or not e.is_dir(follow_symlinks=False):
                    continue
                name = at + '/' + e.name if at else e.name
                if fold(name) in links:
                    continue
                path = os.path.join(full, e.name)       # `e.path` may be the long form
                try:
                    junction = getattr(e.stat(follow_symlinks=False),
                                       'st_file_attributes', 0) & 0x400
                    # git walks through it
                    if junction and folders._leads_away(path, judge=folders._away, look=_look):
                        return stopped(name, path, led)
                except (OSError, ValueError):
                    return stopped(name, path, led)
                level[name] = path, junction
        # asked before a folder's `.git` is judged: what git leaves out it does not open.
        # './': a name may start with ':'. No '/' behind it, as in `_changed`
        new = {'./' + n: n for n in level if fold(n) not in tracked and fold(n) not in files}
        out = {new[n] for n in ignored(list(new)) if n in new} if new else set()
        for name, (path, junction) in level.items():
            if name in out:
                continue
            in_time()
            try:
                if junction:
                    real = _real(path)
                    if real in seen:
                        continue
                    seen.add(real)
                repository = _there(path)
                # where a file is recorded, git opens the repository in the folder, with
                # whatever its configuration includes
                if repository and fold(name) in files:
                    raise OSError('a repository where a file is recorded')
                repository = repository and repository_inside(path, root, common)
            except _TooDeep:
                return stopped(name, path, deep)
            except (OSError, ValueError):
                return stopped(name, path, led)
            if fold(name) in tracked or not repository:
                look.append(name)
    return None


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
