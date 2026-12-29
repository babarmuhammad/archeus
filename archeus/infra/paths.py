"""`ARCHEUS_HOME` and every path derived from it (target-architecture §5.1).

Resolved at CALL time, never as a module constant: tests (and every execution
Core starts) set `ARCHEUS_HOME`, and an import-time path is a cache with no
invalidation — this codebase's recurring bug.

`~/.archeus/` is NOT the V1 home and is refused even when named explicitly: it
is already a legacy project workdir (the one for any project rooted at the home
directory), legacy code writes logs and memory there, and legacy cleanup may
delete below any `.archeus` directory. Nothing here creates, migrates or deletes
it. These functions compute paths and touch no disk, with two exceptions:
`fresh_call_dir` creates (never deletes) the empty directory an own call runs in,
and the two worktree resolvers read whether an earlier-layout directory exists.
"""

import logging
import ntpath
import os
import re
import stat
import sys

from ..core.domain import ids

log = logging.getLogger('archeus.core')


#: POSIX mode bits mean something; Windows has none, so no chmod there
_POSIX = os.name != 'nt'
LEGACY_DIRNAME = '.archeus'


def is_absolute(path):
    """Absolute, and on Windows also with a drive or UNC share. ntpath.isabs('\\x')
    is True on 3.10 and False on 3.13, and abspath binds a rootless path to the
    current drive, so the drive is required on every version."""
    if os.name != 'nt':
        return os.path.isabs(path)
    return ntpath.isabs(path) and bool(ntpath.splitdrive(path)[0])

#: What V1 owns directly under `<ARCHEUS_HOME>` (target-architecture §5.1). The
#: directory is NOT V1's alone: the legacy Qt shell names its application
#: `archeus`, so Qt's per-user locations land here too (`cache/` on Windows,
#: where NTFS makes `archeus` and `Archeus` one directory; its app-data dir on
#: Linux). V1 creates only these entries, and a reset removes only these —
#: never the directory as a whole.
V1_OWNED = ('archeus.db', 'archeus.db-wal', 'archeus.db-shm', 'artifacts', 'backups',
            'dryrun', 'logs', 'repos', 'run', 'runtime', 'worktrees')

#: Entries the legacy Qt shell (claude_sessions/gui_qt.py) may keep here. V1
#: never writes, moves or deletes them.
QT_OWNED = ('cache', 'QtWebEngine')


def _fallback_home(env, plat):
    """HOME (USERPROFILE on Windows), used only when no explicit location is set."""
    win = plat.startswith('win')
    name = 'USERPROFILE' if win else 'HOME'
    home = env.get(name) or os.path.expanduser('~')
    if not (is_absolute(home) if win else home.startswith('/') or os.path.isabs(home)):   # as ARCHEUS_HOME: abspath would bind it to the cwd
        raise ValueError('%s must be an absolute path: %.80r' % (name, home))
    return home


def archeus_home(environ=None, platform=None):
    """The V1 data directory, as an absolute path.

    1. `ARCHEUS_HOME` (non-empty)
    2. Windows: `%LOCALAPPDATA%\\Archeus`
    3. macOS: `~/Library/Application Support/Archeus`
    4. Linux/other POSIX: `$XDG_DATA_HOME/archeus` (absolute values only, per
       the XDG spec), else `~/.local/share/archeus`

    `environ`/`platform` default to the live process; tests pass their own.
    """
    env = os.environ if environ is None else environ
    plat = sys.platform if platform is None else platform
    explicit = env.get('ARCHEUS_HOME', '').strip()
    if explicit:
        path = os.path.expanduser(explicit)
        if not is_absolute(path):       # abspath below would bind it to the working directory
            raise ValueError('ARCHEUS_HOME must be an absolute path: %.80r' % (explicit,))
    elif plat.startswith('win'):
        local = env.get('LOCALAPPDATA', '').strip()
        if local and not is_absolute(local):    # as ARCHEUS_HOME: abspath would bind it to the cwd
            raise ValueError('LOCALAPPDATA must be an absolute path: %.80r' % (local,))
        path = os.path.join(local or os.path.join(_fallback_home(env, plat), 'AppData', 'Local'),
                            'Archeus')
    elif plat == 'darwin':
        path = os.path.join(_fallback_home(env, plat), 'Library', 'Application Support', 'Archeus')
    else:
        xdg = env.get('XDG_DATA_HOME', '').strip()
        base = xdg if xdg.startswith('/') or os.path.isabs(xdg) \
            else os.path.join(_fallback_home(env, plat), '.local', 'share')
        path = os.path.join(base, 'archeus')
    path = os.path.abspath(path)
    # not just ~/.archeus itself: legacy cleanup (gui_api._managed_path_ok) may
    # delete below ANY directory named .archeus, so no V1 home may sit in one.
    # Windows drops trailing spaces and dots from a name, so '.archeus ' is the same dir there.
    strip = ' .' if plat.startswith('win') else ''
    # the spelling and where it resolves: a junction names the legacy directory without its name.
    # A UNC share is not resolved: an offline share would block the call (as homes.py does).
    spellings = [path]
    if not path.startswith(('\\\\', '//')):
        try:
            spellings.append(os.path.realpath(path))
        except OSError as err:
            raise ValueError('ARCHEUS_HOME cannot be resolved, so the legacy check cannot run: %s'
                             % err) from err
    for spelling in spellings:
        parts = os.path.normcase(spelling).replace('\\', '/').split('/')
        if any(part.rstrip(strip) == LEGACY_DIRNAME for part in parts):
            raise ValueError('ARCHEUS_HOME may not be (or be inside) a legacy .archeus '
                             'directory, which holds legacy project data: %s' % path)
    return path


_LEAF = re.compile(r'[A-Za-z0-9_.-]+')
_UNSAFE = re.compile(r'[\\/:<>"|?*\x00-\x1f\x7f]')
_DEVICE = re.compile(r'(?i)(con|prn|aux|nul|conin\$|conout\$|clock\$|(com|lpt)[0-9¹²³])')


def device_name(name):
    """True when *name*'s stem (before the first dot, trailing spaces dropped) is a Windows
    device. The one device list: policy's containment check uses it too."""
    return _DEVICE.fullmatch(name.split('.')[0].rstrip(' ')) is not None


def refused_component(name):
    """True when *name* is not a plain Windows file name: Windows resolves it to another
    entry (a trailing dot or space, a `:` stream) or to a device, or git keeps it for
    itself (`.git`, its 8.3 alias). The one rule every path Core builds from outside
    text goes through."""
    return (name in ('', '.', '..') or bool(_UNSAFE.search(name)) or name[-1] in '. '
            or device_name(name)
            or name.casefold() in ('.git', 'git~1'))


def task_worktree(project_id, mission_id, key):
    """`<ARCHEUS_HOME>/worktrees/<mission ULID>/<task key>` (target-architecture
    §5.1, amendment 2026-10-14), or the earlier layout's directory when it exists."""
    if not isinstance(key, str):
        raise ValueError('not a task key: %.80r' % (key,))
    if key.casefold() == '_mission':
        raise ValueError('a task key may not name the mission worktree')
    return _worktree(project_id, mission_id, key)


def mission_worktree_path(project_id, mission_id):
    """`<ARCHEUS_HOME>/worktrees/<mission ULID>/_mission`, or the earlier layout's
    directory when it exists."""
    return _worktree(project_id, mission_id, '_mission')


def _worktree(project_id, mission_id, leaf):
    # The one resolver that reads the disk (it writes nothing). The earlier
    # `<project-id>/<mission-id>/` layout is kept and used where a worktree already
    # exists: its branch is checked out there, so Git would refuse a second path.
    if not ids.is_id(project_id, 'project') or not ids.is_id(mission_id, 'mission'):
        raise ValueError('not a project and mission id: %.80r, %.80r' % (project_id, mission_id))
    if not _LEAF.fullmatch(leaf) or refused_component(leaf):
        raise ValueError('not a worktree directory name: %.80r' % (leaf,))
    root = os.path.join(archeus_home(), 'worktrees')
    legacy = os.path.join(root, project_id, mission_id, leaf)
    try:
        _no_links(root, os.path.join(root, project_id), os.path.join(root, project_id, mission_id))
        _plain_dir(legacy)              # a link planted there would be returned as the worktree
        return legacy
    except (FileNotFoundError, NotPlainDir):
        pass
    ulid = os.path.join(root, mission_id.split('_', 1)[-1])
    # a link above the leaf, or at it, would send the worktree elsewhere
    _no_links(root, ulid, os.path.join(ulid, leaf))
    return os.path.join(ulid, leaf)


def _no_links(*dirs):
    for d in dirs:
        try:
            _plain_dir(d)
        except FileNotFoundError:
            continue


def run_dir():
    """`<ARCHEUS_HOME>/run` — liveness and e-stop files that work without Core."""
    return os.path.join(archeus_home(), 'run')


def runtime_dir():
    """`<ARCHEUS_HOME>/runtime` — Core-staged copies of the hook's runtime, one
    directory per content digest, kept (PV-20 C4a, node/staging.py)."""
    return os.path.join(archeus_home(), 'runtime')


def repos_dir():
    """`<ARCHEUS_HOME>/repos` — Core's own Git stores, one bare repository per
    project, and the pin files they run under (PV-20 K1, node/local.py); kept."""
    return os.path.join(archeus_home(), 'repos')


def repo_store(project_id):
    """`<ARCHEUS_HOME>/repos/<project_id>.git` — one project's Core-owned store."""
    if not ids.is_id(project_id, 'project'):
        raise ValueError('not a project id: %.80r' % (project_id,))
    return os.path.join(repos_dir(), '%s.git' % project_id)


def seed_staging(execution_id):
    """`<ARCHEUS_HOME>/repos/.seed/<execution_id>` — where Core builds an
    execution's seeded repository before renaming it into the execution's
    workspace (PV-20 K2, T-049 §4): Core's, never an execution's; kept."""
    if not ids.is_id(execution_id, 'execution'):
        raise ValueError('not an execution id: %.80r' % (execution_id,))
    return os.path.join(repos_dir(), '.seed', execution_id)


def dryrun_dir():
    """`<ARCHEUS_HOME>/dryrun` — one folder per running `migrate dry-run`, removed after it."""
    return os.path.join(archeus_home(), 'dryrun')


def stop_sentinel():
    """`<ARCHEUS_HOME>/run/STOP` — the e-stop sentinel (execution-architecture
    §10). P9 only reads whether it exists (every policy decision is DENY while
    it does); writing and clearing it is the e-stop's (P11)."""
    return os.path.join(run_dir(), 'STOP')


def sentinel_present(path):
    """Whether the e-stop sentinel at *path* exists. os.path.lexists reads a denied
    lookup as absent, so a lookup error other than a missing name fails closed here."""
    if os.path.lexists(path):
        return True
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as e:
        log.warning('e-stop sentinel %s unreadable, read as present: %s', path, e)
    return True


def processes_registry():
    """`<ARCHEUS_HOME>/run/processes.jsonl` — every spawned process, for e-stop
    and boot reconciliation without the database."""
    return os.path.join(run_dir(), 'processes.jsonl')


# ── PV-20 S1: Core's isolation state (pv20-execution-isolation-design §3.3, §3.7) ──
#
# Deliberately NOT under `run/exec/<id>/`: an isolation record is Core-owned state,
# and Core-owned state is what an execution's directory must not be able to author.


def isolation_dir():
    """`<ARCHEUS_HOME>/run/isolation` — Core's own record of which execution holds
    which identity, grants and Job (PV-20 §3.7). Core writes it, Core reads it."""
    return os.path.join(run_dir(), 'isolation')


#: A6 (T-054): a verifier attempt's key is `verify/<verification_id>.<attempt>`. An
#: execution's key is its own id, so every execution record path stays as it was.
VERIFY_KEY = 'verify/'
#: bounds the attempt so a verifier's profile name never reaches the 127-character cut
MAX_ATTEMPT = 10 ** 6


def verify_key_parts(key):
    """`(verification_id, attempt)` of a verifier key, or ValueError. The attempt is
    canonical decimal, so one attempt has one key."""
    rest = key[len(VERIFY_KEY):] if isinstance(key, str) and key.startswith(VERIFY_KEY) else ''
    vid, _, n = rest.rpartition('.')
    if not (ids.is_id(vid, 'verification') and n.isascii() and n.isdigit()
            and n == str(int(n)) and int(n) < MAX_ATTEMPT):
        raise ValueError('not a verifier key: %.80r' % (key,))
    return vid, int(n)


def isolation_state(key):
    """`<ARCHEUS_HOME>/run/isolation/<execution_id>.json` — one execution's isolation
    record: the state a restarted Core reconciles against (PV-20 §3.7). A verifier
    attempt's is `run/isolation/verify/<verification_id>.<attempt>.json`."""
    if isinstance(key, str) and key.startswith(VERIFY_KEY):
        vid, n = verify_key_parts(key)
        return os.path.join(isolation_dir(), 'verify', '%s.%d.json' % (vid, n))
    if not ids.is_id(key, 'execution'):
        raise ValueError('not an execution id: %.80r' % (key,))
    return os.path.join(isolation_dir(), '%s.json' % key)


def verify_consumed(key):
    """`run/isolation/verify/<verification_id>.<attempt>.consumed` — the marker that a
    verifier attempt was admitted once (A6). Created exclusively before anything else
    about the attempt, and never removed: teardown and reclaim delete the record, and
    the attempt must still never start again, under this Core or a restarted one."""
    vid, n = verify_key_parts(key)
    return os.path.join(isolation_dir(), 'verify', '%s.%d.consumed' % (vid, n))


def quarantine_log():
    """`<ARCHEUS_HOME>/run/isolation/quarantine.jsonl` — the grants and profiles Core
    could not remove, retried on boot (PV-20 §3.7)."""
    return os.path.join(isolation_dir(), 'quarantine.jsonl')


def call_dir(route_decision_id):
    """`<ARCHEUS_HOME>/run/calls/<route_decision_id>` — the working directory of
    one own call (K-O2), named after the RouteDecision that made it."""
    if not ids.is_id(route_decision_id, 'route_decision'):
        raise ValueError('not a route decision id: %.80r' % (route_decision_id,))
    return os.path.join(run_dir(), 'calls', route_decision_id)


class NotPlainDir(OSError):
    """A link, junction or file where a plain directory belongs."""


def _plain_dir(path):
    st = os.lstat(path)
    if (getattr(st, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not stat.S_ISDIR(st.st_mode)):
        raise NotPlainDir('not a plain directory (a link, junction or file): %s' % path)


def fresh_call_dir(route_decision_id):
    """Create `call_dir(route_decision_id)` and return it, only if it did not exist
    and is empty, and it and every directory from ARCHEUS_HOME down to it is plain.
    Raises OSError otherwise. Kept: nothing ever deletes it (keep-all)."""
    leaf = call_dir(route_decision_id)
    chain = [archeus_home(), run_dir(), os.path.dirname(leaf)]
    _plain_dir(chain[0])
    for d in chain[1:]:
        os.makedirs(d, mode=0o700, exist_ok=True)
        _plain_dir(d)
    os.mkdir(leaf, 0o700)               # fresh only: an existing one is refused
    for d in chain + [leaf]:
        _plain_dir(d)
    if os.listdir(leaf):
        raise OSError('the call directory is not empty: %s' % leaf)
    return leaf


#: PV-20 §7.5 (R2): the directories inside an execution's own one, one per resource
#: class, so that what the execution may write is never where Core answers it. The
#: execution hook mirrors these names (it imports nothing from this package).
REQUEST_DIR = 'req'         # class 1: the execution's requests and reports, untrusted
RESPONSE_DIR = 'res'        # class 2: Core's answers and the spawn configuration it wrote
SENTINEL_DIR = 'ctl'        # class 3: the STOP / PAUSE / HANDOFF flags Core sets
PRIVATE_DIR = 'own'         # class 7: the execution's own workspace and state
MCP_CONFIG = 'mcp.json'     # in class 2: the opted-in MCP servers, keys included (T-099)


class ExecPaths:
    """The per-execution files of the process I/O contract
    (execution-architecture §3.1), all in `<ARCHEUS_HOME>/run/exec/<execution_id>/`.
    That directory and the contract files in it are Core's (PV-20 class 4); the
    class 1, 2, 3 and 7 directories inside it are the execution's interface."""

    __slots__ = ('execution_id', 'dir', 'spawning', 'prompt', 'stream', 'pid', 'ended',
                 'req', 'res', 'ctl', 'mcp', 'work', 'state', 'config', 'tmp', 'home')

    def __init__(self, execution_id, run=None):
        # the id becomes a directory name: only a well-formed id may, so no
        # caller can walk out of run/exec with `..` or a separator
        if not ids.is_id(execution_id, 'execution'):
            raise ValueError('not an execution id: %.80r' % (execution_id,))
        self.execution_id = execution_id
        self.dir = os.path.join(run or run_dir(), 'exec', execution_id)
        self.spawning = os.path.join(self.dir, 'spawning')     # marker, before spawn
        self.prompt = os.path.join(self.dir, 'prompt.txt')     # the process's stdin
        self.stream = os.path.join(self.dir, 'stream.jsonl')   # stdout+stderr, tailed
        self.pid = os.path.join(self.dir, 'pid.json')          # {pid, create_time}
        self.ended = os.path.join(self.dir, 'ended')           # {exit_code, at}
        self.req = os.path.join(self.dir, REQUEST_DIR)
        self.res = os.path.join(self.dir, RESPONSE_DIR)
        self.ctl = os.path.join(self.dir, SENTINEL_DIR)
        # the opted-in servers' env and headers are third-party keys: the file lives only
        # while a process runs (T-099; base.mark_ended and the boot sweep remove it)
        self.mcp = os.path.join(self.res, MCP_CONFIG)
        self.work = os.path.join(self.dir, PRIVATE_DIR, 'work')   # a project-less workspace
        self.state = os.path.join(self.dir, PRIVATE_DIR, 'state')
        self.config = os.path.join(self.state, 'config')   # isolated CLAUDE_CONFIG_DIR (A2)
        self.tmp = os.path.join(self.state, 'tmp')          # isolated TEMP and TMP
        self.home = os.path.join(self.state, 'home')        # isolated profile (USERPROFILE...)


def exec_paths(execution_id):
    return ExecPaths(execution_id)


class VerifyPaths:
    """One verifier attempt's files (A6, T-054 §4), in
    `<ARCHEUS_HOME>/run/verify/<verification_id>/<attempt>/`. That directory and `out`
    are Core's; `own/` is the verifier's class 7, its checkout and scratch."""

    __slots__ = ('dir', 'out', 'checkout', 'home', 'tmp', 'config')

    def __init__(self, verification_id, attempt, run=None):
        vid, n = verify_key_parts('%s%s.%s' % (VERIFY_KEY, verification_id, attempt))
        self.dir = os.path.join(run or run_dir(), 'verify', vid, str(n))
        self.out = os.path.join(self.dir, 'out.log')
        own = os.path.join(self.dir, PRIVATE_DIR)
        self.checkout = os.path.join(own, 'checkout')
        self.home = os.path.join(own, 'home')
        self.tmp = os.path.join(own, 'tmp')
        self.config = os.path.join(own, 'config')
