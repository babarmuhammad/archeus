"""Where a repository's git and common directories are, read from its own files before
git is started on it: git is handed both and discovers nothing, so no configuration is
read that Core did not judge first. The rules are git's (`setup.c`)."""

import os
import re

from ..infra import folders

#: what git takes for the content of a HEAD
_HEAD = re.compile(rb'ref:\s*refs/|[0-9a-fA-F]{40}')
_BYTES = 1024 * 1024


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
        return common
    return None


def _as_git(*paths):
    return tuple(p.replace(os.sep, '/') for p in paths)


def git_dirs(root):
    """(git directory, common directory) of the repository holding *root*, written as
    `rev-parse --path-format=absolute` writes them, or None when there is none. A `.git` file that names no repository, and a pointer from a local
    folder to a network or device path, raise OSError."""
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
            return _as_git(gitdir, common)
        # a `.git` folder that is not a repository is passed over, and the folder itself
        # may be one (bare)
        for gitdir in ([dot] if os.path.isdir(dot) else []) + [here]:
            common = _common(gitdir, judged)
            if common is not None:
                return _as_git(gitdir, common)
        parent = os.path.dirname(here)
        if parent == here:
            return None
        here = parent
