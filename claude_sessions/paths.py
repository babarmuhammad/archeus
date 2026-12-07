import json
import os
import re


# ── path resolution ──────────────────────────────────────────

# Claude Code encodes each path component with /[^a-zA-Z0-9]/g -> '-'
# (verified against claude.exe). ASCII-only: dots, spaces, _, +, #, parens,
# AND non-ASCII letters (accents, CJK) all collapse to '-'. Mirror it
# exactly — Python's str.isalnum() is Unicode-aware and would wrongly keep
# accented chars, so use an explicit ASCII class instead.
_NON_ALNUM = re.compile(r'[^a-zA-Z0-9]')


def encode_component(name):
    return _NON_ALNUM.sub('-', name)


def resolve_dir(raw):
    """Absolute existing directory, or ''. The single validator for any path that
    arrives from a request body before it becomes a subprocess `cwd`."""
    raw = raw.strip() if isinstance(raw, str) else ''
    if not raw:
        return ''
    cand = os.path.abspath(os.path.expandvars(os.path.expanduser(raw)))
    return cand if os.path.isdir(cand) else ''


def _is_root(p):
    p = os.path.abspath(p)
    return os.path.dirname(p) == p


def path_from_transcripts(folder, max_files=3, max_lines=40):
    """The real path, read from what Claude Code itself recorded.

    Every transcript line carries `cwd`. Decoding the folder NAME cannot work in
    general — the encoding maps every non-alnum character to '-', so it is lossy
    — and for a UNC path it fails outright: `\\\\server\\share\\P` encodes to
    `--server-share-P`, whose leading '--' makes the drive-letter split below
    yield an empty drive. Reading the recorded value is both exact and cheaper
    than the recursive directory walk it replaces. A filesystem root is never a
    project: a known project at D:\\ would make the whole drive one."""
    from . import transcripts
    for n in transcripts.session_files(folder, limit=max_files):
        for obj in transcripts.iter_json(os.path.join(folder, n), limit=max_lines):
            cwd = obj.get('cwd')
            if isinstance(cwd, str) and os.path.isabs(cwd) and os.path.isdir(cwd) \
                    and not _is_root(cwd):
                return cwd
    return None


#: folder -> (mtime_ns, real path or None, stamped_at). `/api/state`,
#: `/api/search-index`, the usage endpoints and a `/api/dashboard` that polls
#: every 10 s each call this once PER PROJECT, and every call opens up to three
#: transcripts. The folder's mtime changes whenever a session is written, which
#: is exactly when the answer could have changed. Keyed by folder rather than by
#: (folder, mtime) so it stays bounded by the number of projects.
#:
#: A MISS IS CACHED TOO, and that is the expensive half. Storing only successes
#: meant a folder whose transcripts name a path that no longer exists paid the
#: recursive `_walk_for` guess on every single call, forever — nothing prunes a
#: dead project folder and nothing will. Measured before this: 72 folders, 30
#: resolving in 0.04 s total and 42 not resolving in 1.59 s total, ~38 ms each,
#: which was 98% of `gui.list_projects()` and therefore of the /api/memory/active
#: poll that runs every 5 seconds.
_path_cache = {}

#: A miss also expires on time, not only on mtime. The mtime key covers a new
#: transcript appearing; it cannot see the *target* directory reappearing on
#: disk (re-clone a repo to the same path and nothing under the project folder
#: changes). A minute of staleness there is the right trade against the walk.
#: ponytail: TTL on misses only; hits stay mtime-keyed and never expire
_MISS_TTL = 60


def find_actual_path(encoded, max_depth=8, folder=None):
    if folder:
        import time
        try:
            mtime = os.stat(folder).st_mtime_ns
        except OSError:
            mtime = None
        hit = _path_cache.get(folder)
        if hit and mtime is not None and hit[0] == mtime \
                and (os.path.isdir(hit[1]) if hit[1] is not None
                     else time.time() - hit[2] < _MISS_TTL):
            return hit[1]
        got = path_from_transcripts(folder) or _walk_for(encoded, max_depth)
        if mtime is not None:
            _path_cache[folder] = (mtime, got, time.time())
        return got
    return _walk_for(encoded, max_depth)


#: a wide tree with many prefix matches must not turn the fallback into a long scan
WALK_MAX_DIRS = 2000


def _walk_for(encoded, max_depth=8):
    # Fallback only — the transcript's own `cwd` above is exact, and this walk
    # is guesswork against a lossy encoding. Where it STARTS is the only
    # platform-specific part: 'D--Claude' names a drive, '-home-<user>-proj' names
    # the root.
    if os.name == 'nt':
        if '--' not in encoded:
            return None
        drive_part, rest = encoded.split('--', 1)
        if not drive_part:      # UNC (leading '--'); only the transcript knows it
            return None
        base = drive_part + ':\\'
        fold = str.lower                       # NTFS is case-insensitive
    else:
        if not encoded.startswith('-'):
            return None
        base, rest = '/', encoded[1:]
        fold = str                             # and POSIX is not
    if not os.path.exists(base):
        return None

    budget = [WALK_MAX_DIRS]

    def match(current, remaining, depth):
        if not remaining:
            return current
        if depth > max_depth or budget[0] <= 0:
            return None
        budget[0] -= 1
        try:
            subdirs = [d for d in os.listdir(current)
                       if os.path.isdir(os.path.join(current, d))]
        except (PermissionError, OSError):
            return None
        rem_l = fold(remaining)
        found = []
        for subdir in subdirs:
            enc = fold(encode_component(subdir))
            if enc == rem_l:
                found.append(os.path.join(current, subdir))
            elif rem_l.startswith(enc + '-') and len(remaining) > len(enc) + 1:
                r = match(os.path.join(current, subdir), remaining[len(enc)+1:], depth+1)
                if r:
                    found.append(r)
        # two folders that encode alike ("my app", "my-app") are the same answer
        # to the encoded name, and the walk cannot tell them apart: no answer
        return found[0] if len(found) == 1 else None

    if not rest:            # 'D--' and '-' name the filesystem root: never a project
        return None
    return match(base, rest, 0)
