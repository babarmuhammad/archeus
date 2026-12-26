"""Which git repos live under a project, and what state each one is in.

WHY THIS IS NOT `claude_md.find_git_repos`
------------------------------------------
That function is where discovery lived, and it was wrong in three ways that only
show up on a project which is a PARENT of repos rather than a repo:

  · it tested `isdir('.git')`, so every submodule and every linked worktree was
    invisible — both store `.git` as a FILE holding one `gitdir:` line
  · it stopped descending as soon as a child turned out to be a repo, so a
    repo's own nested repos were unreachable
  · depth 2 was too shallow for a tree like D:/Lavoro/python/Scripts/<x>/<repo>

Measured on the machine this was written for: D:/repos returned 8 repos and
missed all 7 of IKM.Workspace's submodules; D:/Lavoro returned 1 of 5.

THE ONE LINE THAT CLASSIFIES
----------------------------
A `.git` FILE says where the real gitdir is, and that path is the whole answer:
`.git/modules/<name>` is a submodule, `.git/worktrees/<name>` is a linked
worktree. No subprocess. This matters because a linked worktree must NOT be
counted as a repo — `.claude/worktrees/` holds ten of them here — and because
`git worktree list` run inside a submodule reports the GITDIR, not the working
directory, which would silently break the board's session-to-path join.

COST
----
The walk is cheap and is not cached: depth 4 over D:/repos is 21ms for 1183
directories. `git status` is not cheap (60-270ms) and IS cached, keyed by the
mtime of `.git/index`. The branch is never cached — reading `.git/HEAD` is
cheaper than the cache lookup and cannot go stale.

The cache lives beside the other per-account caches rather than in the project's
own `.archeus/`: the statusline resolves a bare cwd with no project folder,
and writing into `D:/repos/SV3/.archeus/` would show up in that repo's own
`git status` — this tool must never dirty a tree it is reporting on.
"""

import json
import contextlib
import math
import os
import re
import threading
import time

from . import config as _c
from . import jsonstore
from . import proc

#: a pathological root (a whole drive) must not hang a statusline
MAX_DIRS = 4000

#: `git status` is re-run at most this often per repo
STATE_TTL = 60

#: a discovered repo list is re-walked at most this often
LIST_TTL = 300


def _git(args, cwd, timeout=15):
    """Kept as the name eight modules import; the implementation is
    `proc.git`."""
    return proc.git(args, cwd, timeout)


def _other_server(name, tree):
    """Whether *name*, read from a file, is on a server *tree* is not on. Told from the text:
    Windows signs in to a server as soon as something on it is looked at."""
    drive = os.path.splitdrive(name.replace('/', '\\'))[0].lower()
    return os.name == 'nt' and (
        name.replace('/', '\\').startswith(('\\\\', '\\??\\'))
        and drive != os.path.splitdrive(os.path.abspath(tree))[0].lower())


def _gitdir(path):
    """The real git directory for a working tree, resolving a `.git` file."""
    g = os.path.join(path, '.git')
    if os.path.isdir(g):
        return g
    try:
        with open(g, encoding='utf-8-sig', errors='ignore') as f:
            text = f.read(4096).strip()
    except (OSError, ValueError):
        return ''
    if not text.startswith('gitdir:'):
        return ''
    p = text[7:].strip()
    if _other_server(p, path):
        return ''
    gd = p if os.path.isabs(p) else os.path.normpath(os.path.join(path, p))
    return os.path.realpath(gd) if _git_dir_contained(path, gd) else ''


def _git_dir_contained(path, gd):
    """A `.git` file may name a directory inside the working tree (a submodule's
    or worktree's own store under the tree) or a git store under a `.git/modules/`
    or `.git/worktrees/` of some repository. Anything else is refused: a planted
    `.git` file must not point archeus at an arbitrary directory's HEAD and refs."""
    real = os.path.normcase(os.path.realpath(gd))
    root = os.path.normcase(os.path.realpath(path))
    try:
        if os.path.commonpath([root, real]) == root:
            return True
    except ValueError:
        pass
    # On POSIX a backslash is a filename character: keep it literal.
    parts = (real.replace('\\', '/') if os.sep == '\\' else real).split('/')
    return any(parts[i] == '.git' and parts[i + 1] in ('modules', 'worktrees')
               for i in range(len(parts) - 1)) and _linked_back(path, real)


def _linked_back(path, gd):
    """git links a store back to its tree: a worktree's store names the tree's `.git`
    in `gitdir`, a submodule's store names its tree in `core.worktree`. A `.git` file
    pointing at someone else's store has no such link, so it is refused."""
    root = os.path.normcase(os.path.realpath(path))
    try:
        with open(os.path.join(gd, 'gitdir'), encoding='utf-8', errors='ignore') as f:
            back = f.read(4096).strip()
        if not _other_server(back, path) and os.path.normcase(os.path.realpath(back)) == \
                os.path.normcase(os.path.realpath(os.path.join(root, '.git'))):
            return True
    except OSError:
        pass
    try:
        with open(os.path.join(gd, 'config'), encoding='utf-8', errors='ignore') as f:
            text = f.read(65536)
    except OSError:
        return False
    section = ''
    for raw in text.splitlines():
        line = raw.strip()
        header = _SECTION.match(line)
        if header:
            section = header.group(1).strip().lower()
            continue
        if line.startswith('['):
            section = ''            # a malformed header opens no section
            continue
        key, sep, val = line.partition('=')
        # git reads section and variable names case-insensitively, and only [core] sets the tree
        if sep and section == 'core' and key.strip().lower() == 'worktree':
            back = os.path.join(gd, _cfg_value(val))
            if not _other_server(back, path) and os.path.normcase(os.path.realpath(back)) == root:
                return True
    return False


_ESCAPES = {'n': '\n', 't': '\t', 'b': '\b'}
_SECTION = re.compile(r'\[([^\]]*)\]\s*(?:[#;].*)?$')


def _cfg_value(val):
    """A git config value as git reads it: a double-quoted run keeps `#` and `;`,
    with `\\` and `\\"` escapes; outside quotes an unescaped `#` or `;` starts a comment."""
    out, quoted, esc, keep = [], False, False, 0
    for ch in val.lstrip():
        if esc:
            out.append(_ESCAPES.get(ch, ch))
            esc = False
            keep = len(out)
        elif ch == '\\':
            esc = True
        elif ch == '"':
            quoted = not quoted
        elif ch in '#;' and not quoted:
            break
        else:
            out.append(ch)
            if quoted or not ch.isspace():
                keep = len(out)
    return ''.join(out[:keep])


def classify(path):
    """'repo' | 'submodule' | 'worktree' | None — filesystem only, no git."""
    g = os.path.join(path, '.git')
    if os.path.isdir(g):
        return 'repo'
    if not os.path.isfile(g):
        return None
    gd = _gitdir(path)
    if not gd:
        return None
    # On POSIX a backslash is a filename character: keep it literal.
    p = gd.replace('\\', '/') if os.sep == '\\' else gd
    if '.git/modules/' in p:
        return 'submodule'
    if '.git/worktrees/' in p:
        return 'worktree'
    return 'repo'


def find_git_repos(root, max_depth=4, max_dirs=None, cut_short=None):
    """Every repo at or under `root`, submodules included, worktrees excluded.

    Unlike the function this replaces it keeps descending after a hit — that is
    what makes a repo's submodules reachable. When `max_dirs` runs out before the
    walk finishes, True is appended to `cut_short` (if given): the list is partial.
    """
    from .connections import SKIP_DIRS      # 22ms to import; the walk-up path never needs it
    found, budget = [], [MAX_DIRS if max_dirs is None else max_dirs]

    def walk(d, depth):
        if budget[0] <= 0:
            if cut_short is not None:
                cut_short.append(True)
            return
        budget[0] -= 1
        kind = classify(d)
        if kind in ('repo', 'submodule'):
            found.append(d)
        if depth >= max_depth:
            return
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            return
        for e in entries:
            if (e.is_dir(follow_symlinks=False) and e.name not in SKIP_DIRS
                    and not e.name.startswith('.') and not _is_junction(e)):
                walk(e.path, depth + 1)

    walk(os.path.abspath(root), 0)
    return found


def _is_junction(entry):
    # Python 3.10 has no os.path.isjunction, and is_dir(follow_symlinks=False) is True for
    # a Windows junction: a walk would descend into the target and count it a second time.
    if os.name != 'nt':
        return False
    try:
        return bool(entry.stat(follow_symlinks=False).st_file_attributes & 0x400)
    except OSError:
        return False


#: a directory holding one of these is its own project, git or not
SUBPROJECT_MARKERS = {'package.json', 'pyproject.toml', 'go.mod', 'Cargo.toml',
                      'composer.json', 'Gemfile', 'pom.xml', 'build.gradle'}


def find_subprojects(root, max_depth=4):
    """Directories UNDER `root` holding their own manifest.

    A subproject dropped into a project is a section of that project's memory
    even when it has no `.git` of its own — without this it is folded into the
    parent's cluster and its directories are flattened into the parent's module
    keys, so it never gets a summary, a rule file or a digest bullet.

    `root` itself is never returned: a subproject is *under* the root, and
    returning the root would relabel every file of a non-git project from its
    top-level directory to the root's basename.
    """
    from .connections import SKIP_DIRS
    found, budget = [], [MAX_DIRS]

    def walk(d, depth):
        if budget[0] <= 0 or depth >= max_depth:
            return
        try:
            entries = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError:
            return
        for e in entries:
            if not (e.is_dir(follow_symlinks=False) and e.name not in SKIP_DIRS
                    and not e.name.startswith('.') and not _is_junction(e)):
                continue
            budget[0] -= 1
            if budget[0] <= 0:
                return
            if any(os.path.isfile(os.path.join(e.path, m)) for m in SUBPROJECT_MARKERS):
                found.append(e.path)
            walk(e.path, depth + 1)

    walk(os.path.abspath(root), 0)
    return found


def owner_of(path):
    """The repo a path sits in, walking up. '' when there is none.

    Filesystem only — this is the statusline's hot path and runs every turn.
    """
    d = os.path.abspath(path)
    while True:
        if classify(d):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return ''
        d = parent


def head_branch(repo):
    """Branch name from `.git/HEAD`, '' when detached. Never cached: reading
    the file costs less than the cache lookup and cannot be stale."""
    gd = _gitdir(repo)
    if not gd:
        return ''
    try:
        with open(os.path.join(gd, 'HEAD'), encoding='utf-8-sig', errors='ignore') as f:
            text = f.readline(4096).strip()
    except OSError:
        return ''
    if not text.startswith('ref: refs/heads/'):
        return ''
    branch = text[16:]
    # a branch is drawn, not execed: no control byte and no DEL may reach a terminal
    # through it. Not a ref grammar — git's own check-refname_format is that, and a
    # name this refuses is a repo that reads as detached, which is a worse lie.
    if any(ord(ch) < 32 or ord(ch) == 0x7f for ch in branch):
        return ''
    return branch


# ── cached git state ─────────────────────────────────────────

def _cache_file():
    return os.path.join(_c.config_dir, 'archeus-repostate.json')


def _recent(at, max_age):
    """A cache stamp no newer than now and younger than max_age. A future, infinite
    or non-numeric stamp is stale, never fresh."""
    try:
        age = time.time() - at
    except (TypeError, OverflowError):
        return False
    return 0 <= age < max_age


def _usable(part, v):
    """A hand-edited or torn entry is a miss: no numeric timestamp, or a roots
    list that does not hold only paths."""
    if not isinstance(v, dict) or not isinstance(v.get('at'), (int, float)):
        return False
    if isinstance(v['at'], float) and not math.isfinite(v['at']):
        return False
    return part == 'repos' or (isinstance(v.get('list'), list)
                               and all(isinstance(p, str) for p in v['list']))


def _load_cache():
    key = os.path.abspath(_cache_file())
    try:
        with open(_cache_file(), encoding='utf-8-sig') as f:
            # NaN/Infinity read as None: a non-finite float in a sibling field would make
            # the later save (allow_nan=False) fail for every repo
            c = json.load(f, parse_constant=lambda _literal: None)
    except FileNotFoundError:
        jsonstore.unreadable.discard(key)
        return {}
    except OSError:
        jsonstore.unreadable.add(key)
        return {}
    except Exception:
        if jsonstore._quarantine(_cache_file()):
            jsonstore.unreadable.discard(key)
        return {}
    jsonstore.unreadable.discard(key)
    if not isinstance(c, dict):
        if jsonstore._quarantine(_cache_file()):
            jsonstore.unreadable.discard(key)
        return {}
    for part in ('repos', 'roots'):
        sec = c.get(part) if isinstance(c.get(part), dict) else {}
        c[part] = {k: v for k, v in sec.items() if _usable(part, v)}
    return c


def _fresh_stamp(at, now, window):
    try:
        return now - (at or 0) < window
    except (TypeError, OverflowError):
        return False


#: the board's workers call state() at once (worktrees.project_board), and each
#: save is read-merge-write of one file, so the three steps run under one lock
_CACHE_LOCK = threading.Lock()

#: a held cache lock means another writer is mid-save, which takes milliseconds
_CACHE_LOCK_WAIT = 0.2


@contextlib.contextmanager
def _cross_process_lock():
    # The statusline and the board are separate processes: without this, two
    # read-merge-writes of the cache file interleave and one keeps only its own keys.
    # A busy lock is not waited for, the save is skipped: the statusline shares this
    # path and must not sit on another process's write.
    lk = proc.file_lock(_cache_file() + '.lock', wait=_CACHE_LOCK_WAIT)
    try:
        _c._ensure_dir(os.path.dirname(_cache_file()))   # a fresh config dir has no lock folder yet
        lk.__enter__()
    except (TimeoutError, OSError):   # an unlocked merge can lose another writer's keys
        yield False
        return
    try:
        yield True
    finally:
        lk.__exit__(None, None, None)


def _save_cache(c):
    """Temp + os.replace. Claude Code CANCELS an in-flight statusline when a new
    update arrives, so a plain write would leave a torn file behind.

    Merges into the file as it is now, not into the caller's snapshot: a key
    another writer added since the caller loaded survives, and per key the
    newer `at` wins."""
    now = time.time()
    with _CACHE_LOCK, _cross_process_lock() as got:
        if not got:
            return False
        current = _load_cache()
        if jsonstore.refused(_cache_file()):
            # the same refusal save() makes, WITH the event the user sees: a cache
            # that stops updating is otherwise silent
            return False
        for part in ('repos', 'roots'):
            merged = dict(current.get(part) or {})
            for k, v in (c.get(part) or {}).items():
                if (v.get('at') or 0) >= (merged.get(k, {}).get('at') or 0):
                    merged[k] = v
            c[part] = {k: v for k, v in merged.items()
                       if _fresh_stamp(v.get('at'), now, 604800)}
        _c.write_json_atomic(_cache_file(), c, indent=None)
        return True


def _index_stamp(repo):
    gd = _gitdir(repo)
    if not gd:
        return 0
    try:
        return os.stat(os.path.join(gd, 'index')).st_mtime_ns
    except OSError:
        return 0


def _fields(repo):
    """branch + dirty + ahead/behind in ONE git call.

    `--porcelain=v2 --branch` is 60ms where rev-parse + rev-list + status is
    ~180ms — on Windows the cost is process creation, so the win is spawning
    once rather than three times.
    """
    out = _git(['status', '--porcelain=v2', '--branch'], repo, timeout=5)
    if out is None:
        return None
    d = {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': ''}
    for line in out.splitlines():
        if not line.startswith('#'):
            d['dirty'] += 1
        elif line.startswith('# branch.oid '):
            d['head'] = line[13:].strip()[:8]
        elif line.startswith('# branch.ab '):
            try:
                a, b = line[12:].split()
                d['ahead'], d['behind'] = int(a), -int(b)
            except ValueError:
                pass
    return d


def state(repo, max_age=STATE_TTL, refresh=True):
    """{branch, dirty, ahead, behind, head, stale} for one repo.

    With refresh=False this NEVER spawns git — that is the contract the
    statusline runs on. `branch` is always exact; `ahead`/`behind` are
    invalidated by the index mtime, so only `dirty` can be stale (a plain file
    edit touches nothing under .git, so no filesystem signature can see it).
    """
    key = os.path.normcase(os.path.abspath(repo))
    cache = _load_cache()
    hit = (cache.get('repos') or {}).get(key)
    stamp = _index_stamp(repo)
    fresh = (isinstance(hit, dict) and hit.get('idx') == stamp
             and _recent(hit.get('at'), max_age))
    failed = False
    if not fresh and refresh:
        f = _fields(repo)
        failed = f is None
        if f is not None:
            hit = dict(f, at=time.time(), idx=stamp)
            # re-read: another process may have saved other repos while git ran
            cache = _load_cache()
            cache.setdefault('repos', {})[key] = hit
            fresh = bool(_save_cache(cache))
    if not isinstance(hit, dict):
        hit = {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': ''}
        fresh = False
    return {'branch': head_branch(repo), 'dirty': hit.get('dirty', 0),
            'ahead': hit.get('ahead', 0), 'behind': hit.get('behind', 0),
            'head': hit.get('head', ''), 'stale': not fresh,
            **({'failed': True} if failed else {})}


def remember(measured):
    """Bulk-warm the cache from state the caller ALREADY measured.

    {path: {dirty, ahead, behind, head}}. It takes the numbers rather than the
    paths on purpose: the board has just run git for every repo, and re-running
    it here to populate the cache would double the cost of opening the tab.
    This is what makes the next statusline turn free.
    """
    cache = _load_cache()
    now = time.time()
    slot = cache.setdefault('repos', {})
    for repo, f in (measured or {}).items():
        slot[os.path.normcase(os.path.abspath(repo))] = {
            'dirty': f.get('dirty', 0), 'ahead': f.get('ahead', 0),
            'behind': f.get('behind', 0), 'head': f.get('head', ''),
            'at': now, 'idx': _index_stamp(repo)}
    _save_cache(cache)


def summary(root, max_age=LIST_TTL, refresh=False, max_dirs=None):
    """{repos, dirty, stale} for everything under `root`. The statusline's
    parent-directory roll-up. Defaults to never spawning git. None when a walk
    cut short by `max_dirs` could not finish: a partial count is never shown or cached."""
    key = os.path.normcase(os.path.abspath(root))
    cache = _load_cache()
    hit = (cache.get('roots') or {}).get(key)
    cut = []
    if isinstance(hit, dict) and _recent(hit.get('at'), max_age):
        paths = hit.get('list') or []
    else:
        paths = find_git_repos(root, max_dirs=max_dirs, cut_short=cut)
        if cut:
            return None
        cache.setdefault('roots', {})[key] = {'at': time.time(), 'list': paths}
        _save_cache(cache)
    dirty = stale = 0
    for p in paths:
        st = state(p, refresh=refresh)
        dirty += 1 if st['dirty'] else 0
        stale += 1 if st['stale'] else 0
    return {'repos': len(paths), 'dirty': dirty, 'stale': stale}
