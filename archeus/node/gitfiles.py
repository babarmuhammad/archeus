"""What a repository's own files say before git is started on it: where its git and
common directories are, and whether a configuration file includes another. Read as text,
because every git command (`rev-parse` included) opens what an include names."""

import os
import re

from ..infra import folders

#: an `include` or `includeIf` section, wherever on a line git would take one
_INCLUDE_SECTION = re.compile(rb'\[\s*include', re.I)
_BYTES = 1024 * 1024


def configs(dirs):
    """The configuration files of *dirs* (as :func:`git_dirs` answers) that exist."""
    if not dirs:
        return []
    named = (os.path.join(dirs[1], 'config'), os.path.join(dirs[0], 'config.worktree'))
    return [p for p in named if os.path.lexists(p)]


def includes(path):
    """Whether the configuration file *path* includes another, or is too long to say."""
    with open(path, 'rb') as f:
        text = f.read(_BYTES + 1)
    return len(text) > _BYTES or bool(_INCLUDE_SECTION.search(text))


def _pointer(base, path, prefix=''):
    """The path the one-line file *path* names after *prefix*, relative to *base*."""
    with open(path, 'rb') as f:
        text = f.read(_BYTES).decode('utf-8', 'surrogateescape')
    if not text.startswith(prefix):
        raise OSError('not a pointer of git: %s' % path)
    return os.path.normpath(os.path.join(base, text[len(prefix):].rstrip('\r\n')))


def git_dirs(root):
    """(git directory, common directory) git will find from *root*, or None when there is
    none. A pointer from a local folder to a network or device path raises OSError."""
    def judged(path):
        if not folders._away(root) and (folders._away(path) or folders._leads_away(path)):
            raise OSError('the repository points to a network or device path')
        return path
    here = os.path.abspath(root)
    while True:
        dot = judged(os.path.join(here, '.git'))
        if os.path.isdir(dot):
            gitdir = dot
        elif os.path.isfile(dot):
            gitdir = judged(_pointer(here, dot, 'gitdir: '))
        elif os.path.isfile(os.path.join(here, 'HEAD')) and (
                os.path.isdir(os.path.join(here, 'objects'))
                or os.path.isfile(os.path.join(here, 'commondir'))):
            gitdir = here
        else:
            parent = os.path.dirname(here)
            if parent == here:
                return None
            here = parent
            continue
        named = os.path.join(gitdir, 'commondir')
        return gitdir, judged(_pointer(gitdir, named)) if os.path.isfile(named) else gitdir
