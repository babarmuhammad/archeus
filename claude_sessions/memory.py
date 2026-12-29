"""Claude-powered persistent project memory (native cognee-style ECL).

Builds and stores a semantic knowledge graph of a project — entities and
relationships extracted by Claude (claude.exe) from source files, CLAUDE.md,
and session summaries — under <project>/.archeus/memory/. Updated
incrementally via file hashes. Powers the semantic layer of the connections
graph and a grounded "ask the project" query. No third-party deps, no separate
API key (reuses Claude Code's auth). Best-effort: failures never corrupt the
stored graph.

Inspired by cognee (Apache-2.0); implemented from scratch.
"""

import calendar
import glob
import os
import re
import json
import math
import tempfile
import threading
import time

from archeus.core.domain.values import finite_number
from . import config as _c
from . import jsonstore
from . import store as _store
from .render import clean as _clean

# background-refresh coordination: a thread sets _tls.silent so its Claude calls
# run headless (no progress UI / keyboard) and never touch the live TUI.
_tls = threading.local()
_bg_lock = threading.Lock()
_bg_active = set()          # project paths currently refreshing in the background
_bg_spawned = {}            # project path -> when a detached worker was last spawned
_BG_SPAWN_COOLDOWN = 60

SCHEMA_VERSION = 3
MEM_SUBDIR = os.path.join(_store.WORKDIR, 'memory')
GRAPH_NAME = 'graph.json'
PER_FILE_CHARS = 4000    # cap content per file
PER_BATCH_CHARS = 40000  # cap corpus per repo/module Claude call
MODULE_MAX_FILES = 24    # representative files per module
MIN_UNIT_FILES = 3       # below this a nested directory folds into its parent
EXTRACT_TIMEOUT = 300
#: max invalidated (superseded) facts kept as history.
#:
#: 40, down from 150. Measured on this project the ring was FULL at 150 and
#: spanned four days — that is churn, not history. It was 27% of the graph, and
#: although `recall` never injects an invalid fact, `build_index` still
#: tokenises every one of them on every prompt. Real history lives in
#: `.archeus/snapshots/`, which `_snapshot_if_shrinking` writes precisely when
#: entities are lost.
_INVALID_CAP = 40
#: and a fact invalidated longer ago than this is not history either
_INVALID_TTL_DAYS = 30
#: a fact nobody has re-confirmed in this long is FLAGGED, never evicted — the
#: audit reports, and a heuristic is not allowed to reshape retrieval silently
_STALE_DAYS = 90


# ── persistence ──────────────────────────────────────────────

def _mem_dirs(project_path, proj_folder):
    out = []
    if project_path:
        out.append(os.path.join(project_path, MEM_SUBDIR))
    if proj_folder:
        out.append(os.path.join(proj_folder, MEM_SUBDIR))
    return out


def _empty():
    return {'schema_version': SCHEMA_VERSION, 'generated_at': '',
            'entities': [], 'relations': [], 'summaries': {}, 'provenance': {},
            'module_edges': [], 'lessons_scanned': {}, 'session_counter': 0,
            # names whose two descriptions disagree; see _consolidate
            'conflicts': [], 'stale_count': 0,
            'pending_units': 0, 'repo_summaries': {},
            # lifetime spend. No SCHEMA_VERSION bump needed: _migrate
            # setdefaults every _empty() key onto whatever it loads.
            'cost_usd_total': 0.0, 'cost_history': []}


def _migrate(m):
    base = _empty()
    for k, v in base.items():
        m.setdefault(k, v)
    if not isinstance(m['entities'], list):
        m['entities'] = []
    m['entities'] = [e for e in m['entities'] if isinstance(e, dict)]
    # a hand-edited name or summary that is not text would crash the tokenizer on every
    # recall; coerce it rather than drop the entity, which the next save would lose for good
    for e in m['entities']:
        for k in ('name', 'summary'):
            if not isinstance(e.get(k, ''), str):
                e[k] = '' if e.get(k) is None else str(e[k])
    # a hand-edited or older graph must not make a read path fail on its shape
    for key in ('relations', 'module_edges'):
        if not isinstance(m[key], list):
            m[key] = []
        m[key] = [x for x in m[key] if isinstance(x, dict)]
    for key in ('summaries', 'repo_summaries'):
        if not isinstance(m[key], dict):
            m[key] = {}
        m[key] = {k: v for k, v in m[key].items() if isinstance(v, str)}
    if not isinstance(m['session_counter'], int):
        m['session_counter'] = 0
    if not isinstance(m['provenance'], dict):
        m['provenance'] = {}
    if not isinstance(m['lessons_scanned'], dict):
        m['lessons_scanned'] = {}
    version = m['schema_version']
    if not isinstance(version, int) or version < SCHEMA_VERSION:
        for e in m['entities']:                  # temporal fields on existing facts
            e.setdefault('valid', True)
            e.setdefault('hits', 0)
        m['schema_version'] = SCHEMA_VERSION
    return m


#: repo key -> whether git tracks the project's working-copy graph. Kept for the
#: process lifetime: the GUI and TUI read the graph on every render, and the one
#: git call per project is the whole cost of the check.
_repo_tracked = {}


def _repo_key(path):
    return os.path.normcase(os.path.realpath(path))


def _repo_graph_tracked(project_path):
    """True when git tracks the project's working-copy graph: the repository ships it,
    so refreshes must not write it. When git cannot say, it counts as tracked (fail
    closed) and is not cached, so the next call asks again."""
    if not project_path:
        return False
    key = _repo_key(project_path)
    tracked = _repo_tracked.get(key)
    if tracked is None:
        rel = os.path.join(MEM_SUBDIR, GRAPH_NAME).replace('\\', '/')
        tracked = _c.git_tracks(project_path, rel, unknown=None)
        if tracked is None:
            return True
        _repo_tracked[key] = tracked
    return tracked


def _repo_graph_blocked(project_path):
    """True when git tracks the project's working-copy graph (the repository ships
    it) and the owner has not approved that repo. Such a graph is skipped, so
    it never reaches the injected context."""
    if not _repo_graph_tracked(project_path):
        return False
    key = _repo_key(project_path)
    return key not in {t for t in _c.load_settings().get('repo_graphs_approved') or [] if isinstance(t, str)}


def approve_repo_graph(project_path):
    """The owner's approval of a repo whose shipped graph may be read into the
    injected context. Keyed by the normalised real path; a later edit to that
    file is read without a new approval."""
    if not isinstance(project_path, str) or not project_path.strip():
        return False
    key = _repo_key(project_path)
    with _c.SETTINGS_EDIT:
        s = _c.load_settings()
        cur = [t for t in s.get('repo_graphs_approved') or [] if isinstance(t, str)]
        if key not in cur:
            cur.append(key)
        s['repo_graphs_approved'] = cur
        return bool(_c.save_settings(s))


def _read_dirs(project_path, proj_folder):
    """The graph copies a read may use, live copy first. A shipped (git-tracked) copy is
    never the live one: refreshes write the account copy, which wins whenever it exists.
    An unapproved shipped copy is dropped altogether."""
    dirs = _mem_dirs(project_path, proj_folder)
    own = os.path.join(project_path, MEM_SUBDIR) if project_path else None
    if own in dirs and _repo_graph_tracked(project_path):
        dirs = [d for d in dirs if d != own] + [own]
        if _repo_graph_blocked(project_path):
            dirs.remove(own)
    return dirs


def _write_dirs(project_path, proj_folder):
    own = os.path.join(project_path, MEM_SUBDIR) if project_path else None
    dirs = _mem_dirs(project_path, proj_folder)
    if own not in dirs or not _repo_graph_tracked(project_path):
        return dirs
    dirs = [d for d in dirs if d != own]
    # an unapproved shipped graph reads as empty: seeding an account copy from that would
    # shadow the shipped graph for good once it is approved, so the save is refused
    if _repo_graph_blocked(project_path) and not any(
            os.path.isfile(os.path.join(d, GRAPH_NAME)) for d in dirs):
        return []
    return dirs


def load_memory(project_path, proj_folder=None):
    for d in _read_dirs(project_path, proj_folder):
        p = os.path.join(d, GRAPH_NAME)
        if os.path.isfile(p):
            # A corrupt graph is moved aside rather than treated as an empty
            # one: `save_memory` writes straight back, so silently defaulting
            # here is what would destroy it.
            data = jsonstore.load(p, default=None, expect=dict)
            key = os.path.abspath(p)
            if key in jsonstore.last_corruption or key in jsonstore.unreadable:
                continue                    # a corrupt copy never hides a healthy mirror
            return _migrate(data) if data else _empty()
    return _empty()


def _snapshot_if_shrinking(project_path, proj_folder, new):
    """Snapshot the graph before a save that LOSES entities.

    Only on shrink: every refresh saves, and versioning every one of them would
    push the interesting snapshot out of the ring within an hour. Eviction and
    decay are the operations a user needs to be able to walk back, and they are
    exactly the ones that shrink it. Best-effort, never blocks the save."""
    try:
        from . import diffview
        for d in _read_dirs(project_path, proj_folder):
            p = os.path.join(d, GRAPH_NAME)
            if not os.path.isfile(p):
                continue
            # the bytes as diffview's restore reader sees them, so the snapshot and the live file compare equal
            old_text = diffview._read_exact(p)
            if old_text is None:
                continue
            try:
                try:
                    old = jsonstore.parse(old_text.encode('utf-8', 'surrogateescape'))
                except UnicodeDecodeError:       # not UTF-8: keep the surrogate text, as before
                    old = json.loads(old_text.lstrip('\ufeff'))
                old = old.get('entities') or []
                old_keys = {(e.get('repo'), e.get('name')) for e in old}
            except Exception:
                continue
            new_keys = {(e.get('repo'), e.get('name'))
                        for e in new.get('entities') or []}
            if old_keys <= new_keys and len(old) <= len(new.get('entities') or []):
                continue
            diffview.record(project_path, proj_folder, 'memory_graph',
                            old_text, json.dumps(new, indent=1))
            return
    except Exception:
        pass


def save_scan(project_path, proj_folder, m):
    """save_memory for a scan, whose copy was loaded before the scan started:
    lesson statuses written since (a pin from the review screen) win over it, and
    a pinned lesson that the scan's decay evicted from its stale copy comes back."""
    lessons = [e for e in load_memory(project_path, proj_folder).get('entities') or []
               if isinstance(e, dict) and e.get('type') == 'lesson'
               and isinstance(e.get('id'), str)]
    persisted = {e['id']: e.get('status') for e in lessons}
    ents = m.setdefault('entities', [])
    for e in ents:
        st = persisted.get(e.get('id'))
        if e.get('type') == 'lesson' and st:
            e['status'] = st
    seen = {e.get('id') for e in ents}
    for e in lessons:
        if e.get('status') == 'pinned' and e['id'] not in seen:
            seen.add(e['id'])
            ents.append(e)
    return save_memory(project_path, proj_folder, m)


def save_memory(project_path, proj_folder, m):
    # Write to BOTH the working-dir and encoded-folder locations so the graph
    # is discoverable for cross-project scanning (conventions) regardless of
    # which one a caller resolves. Success if at least one write lands.
    dirs = _write_dirs(project_path, proj_folder)
    if any(jsonstore.refused(os.path.join(d, GRAPH_NAME)) for d in dirs):
        return False
    _snapshot_if_shrinking(project_path, proj_folder, m)
    ok = False
    for d in dirs:
        try:
            os.makedirs(d, exist_ok=True)
            # atomic: a killed process (the detached bg worker, or archeus
            # exiting to launch claude) must never leave torn JSON here —
            # load_memory would silently reset it to _empty().
            if not _c.write_json_atomic(os.path.join(d, GRAPH_NAME), m):
                continue
            ok = True
        except Exception:
            continue
    return ok


# ── cross-process scan lock ──────────────────────────────────
# The background memory update runs in a DETACHED worker process (see
# spawn_background_worker) so it survives the TUI exiting to launch claude.
# A marker file makes its status visible to any archeus process: dedup
# guard for spawners, live progress for the sessions-menu badge.

SCAN_LOCK = 'scan.lock'
SCAN_LOCK_STALE_SEC = 900
#: a lock whose holder is alive is reaped only after this long without progress:
#: a live scan can sit in one long model call past SCAN_LOCK_STALE_SEC, and
#: deleting its lock let a second scan start on the same graph. The bound stays
#: as the backstop for a pid the OS has since reused by another process.
SCAN_LOCK_HUNG_SEC = 6 * 3600
#: an empty lock file this young is a claim whose JSON is not written yet, not a stale lock
SCAN_LOCK_CLAIM_SEC = 5
#: projects THIS process currently holds a lock for. A single global root meant
#: two concurrent refreshes (the on-open async one can overlap a scheduler pass)
#: shared one slot: the second acquirer overwrote it, so one project's progress
#: was written into the other's lock file and whichever finished first cleared
#: reporting for both.
_scan_lock_roots = set()
#: root -> thread ident that acquired it. Reentrancy is per thread: a second
#: thread in this process must be refused, not waved through.
_scan_lock_owner = {}
_scan_lock_root = None      # deprecated alias, kept for tests that monkeypatch it


def _lock_root(project_path):
    # normcase: on Windows the same folder can arrive as D:\X and d:\x, and the
    # in-process owner map must see those as one project
    return os.path.normcase(os.path.abspath(project_path))


def _scan_lock_path(project_path):
    if not project_path:
        return None
    return os.path.join(os.path.abspath(project_path), MEM_SUBDIR, SCAN_LOCK)


def _pid_alive(pid):
    from . import proc
    return proc.pid_alive(pid)


def _lock_age(p):
    """Seconds since the lock file was written; 0 when it cannot be stat'ed (then it is kept)."""
    try:
        return time.time() - os.path.getmtime(p)
    except OSError:
        return 0.0


def _claim_in_progress(p):
    """An empty lock file a few seconds old: an O_EXCL claim whose JSON is not written yet."""
    try:
        return os.path.getsize(p) == 0 and time.time() - os.path.getmtime(p) < SCAN_LOCK_CLAIM_SEC
    except OSError:
        return False


def _read_scan_lock(project_path):
    """Live lock dict, or None (missing / unreadable / stale — stale removed)."""
    p = _scan_lock_path(project_path)
    if not p or not os.path.isfile(p):
        return None
    try:
        with open(p, encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = None
    if data is None and (_claim_in_progress(p) or _lock_age(p) < SCAN_LOCK_STALE_SEC):
        return {}                       # another worker's O_EXCL claim, or a young unreadable lock: busy
    stale = True
    if isinstance(data, dict):
        alive = _pid_alive(data.get('pid'))
        limit = SCAN_LOCK_HUNG_SEC if alive else SCAN_LOCK_STALE_SEC
        try:
            fresh = time.time() - data.get('updated', 0) < limit
        except (TypeError, OverflowError):
            fresh = False
        stale = (alive is False) or not fresh
    if stale:
        try:
            os.remove(p)
        except Exception:
            pass
        return None
    return data


def scan_lock_status(project_path):
    """None if no live worker, else its progress string (may be '')."""
    data = _read_scan_lock(project_path)
    return None if data is None else str(data.get('progress', ''))


def acquire_scan_lock(project_path):
    """Claim the scan lock for THIS process. False if a live worker holds it.

    O_CREAT|O_EXCL, so the claim is the same syscall as the test. The old
    read-then-write left a window in which the GUI and a detached worker could
    both see 'free' and both proceed to read-modify-write the same graph."""
    global _scan_lock_root
    import time
    p = _scan_lock_path(project_path)
    if not p:
        return False
    _read_scan_lock(project_path)       # reclaims a dead worker's lock, if any
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        _write_lock_file(p, {'pid': os.getpid(), 'started': _iso(),
                             'updated': time.time(), 'progress': ''}, exclusive=True)
    except Exception:
        return False                    # a live worker holds it, or no write
    root = _lock_root(project_path)
    _scan_lock_roots.add(root)
    _scan_lock_owner[root] = threading.get_ident()
    _scan_lock_root = root
    return True


# a finally in a process that never acquired the lock (the worker's spawner, a second GUI
# thread) must leave a live owner's claim alone, or two writers share one graph.json
def clear_scan_lock(project_path):
    global _scan_lock_root
    p = _scan_lock_path(project_path)
    root = _lock_root(project_path or '')
    me = threading.get_ident()
    removable = True                          # no file: nothing of a live owner's to protect
    if p and os.path.isfile(p):
        try:
            with open(p, encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            data = None                       # unparsable / truncated: no pid to judge by
        pid = data.get('pid') if isinstance(data, dict) else None
        if pid is None:
            # no pid to judge by: an O_EXCL claim whose JSON is not written yet stays; otherwise only
            # the thread that won the lock may clear it, or the lock is old enough to be dead
            removable = (not _claim_in_progress(p)
                         and (_scan_lock_owner.get(root) == me
                              or _lock_age(p) > SCAN_LOCK_STALE_SEC))
        else:
            # our own pid counts only if this process acquired the lock: a second thread here
            # must not delete a claim it never won
            removable = _pid_alive(pid) is False or (
                pid == os.getpid() and _scan_lock_owner.get(root) == threading.get_ident())
        if removable:
            try:
                os.remove(p)
            except Exception:
                pass                          # the real owner may have removed it first
    owner = _scan_lock_owner.get(root)
    if owner is not None and owner != me:
        return                                # another thread of this process owns the record: keep it
    if not removable and owner != me:
        return                                # a declined clear leaves another thread's claim alone
    _scan_lock_roots.discard(root)
    _scan_lock_owner.pop(root, None)
    if _scan_lock_root == root:
        _scan_lock_root = next(iter(_scan_lock_roots), None)


class MemoryBusy(RuntimeError):
    """Another process is already scanning this project."""


class scan_guard:
    """Hold the scan lock for one refresh — unless this process already holds it.

    The lock lived at the CALLERS: the GUI job, the scheduler and the detached
    worker each acquired it, while the three manual TUI builds
    (`connections` 'm', `memhub` 'b', `session_menu` '!') took no lock at all
    and read-modify-wrote the same graph.json as a running worker, last writer
    winning whole-file. Guarding the function every one of them calls is one
    place instead of four, and it stays correct for the next caller.

    Re-entrant by design: `auto_cycle`'s callers legitimately hold the lock
    around the whole cycle, so a nested acquire must be a no-op, not a failure.
    """

    def __init__(self, project_path):
        # resolved now: acquire and clear must hit the same file even if the cwd changes in between
        self.path = os.path.abspath(project_path) if project_path else project_path
        self.root = _lock_root(project_path) if project_path else ''
        self.mine = False

    def __enter__(self):
        if not self.root or _scan_lock_owner.get(self.root) == threading.get_ident():
            return self
        # the lock file goes under the path as given; the normcased root is only the owner key
        if not acquire_scan_lock(self.path):
            raise MemoryBusy('a memory scan is already running for this project'
                             if scan_lock_status(self.path) is not None else
                             'the memory scan did not start: its folder cannot be written')
        self.mine = True
        return self

    def __exit__(self, *exc):
        if self.mine:
            clear_scan_lock(self.path)
        return False


def _durable(fd):
    """Push the bytes out before the name that names them: `os.link`/`os.replace`
    are atomic, not durable (claude_sessions.config.write_atomic does the same)."""
    try:
        os.fsync(fd)
    except OSError:
        pass          # a share that cannot fsync must not refuse a lock it can still take


def _write_lock_file(p, data, exclusive=False):
    """Publish the lock file whole: JSON goes to a temp file first, then is linked
    (exclusive: fails if a lock exists) or swapped in. A reader never sees a
    truncated or half-written lock, which it would read as stale and remove."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(p), suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f)
            f.flush()
            _durable(f.fileno())      # the link/replace below must not outlive the data it names
        if exclusive:
            try:
                os.link(tmp, p)
            except FileExistsError:
                raise
            except OSError:
                # no hardlinks here (FAT/exFAT, some network shares): claim with O_EXCL. The
                # file stays empty until this write, which _read_scan_lock takes as a claim
                # in progress; a failed write removes it, so no lock is left undescribed
                fd2 = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                try:
                    buf = json.dumps(data).encode('utf-8')
                    while buf:
                        buf = buf[os.write(fd2, buf):]
                except BaseException:
                    os.close(fd2)
                    os.remove(p)
                    raise
                _durable(fd2)         # the claim's bytes must survive a crash before we drop the fd
                os.close(fd2)
        else:
            os.replace(tmp, p)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _report_progress(text, project_path=None):
    """Update the scan-lock progress line — no-op unless this process holds a
    lock (foreground refresh/scan calls this too; it must stay silent there)."""
    if project_path:
        root = _lock_root(project_path)
    else:
        # no path: only unambiguous while this process holds exactly one scan
        roots = list(_scan_lock_roots)     # one read: another thread may end the scan between two reads
        root = roots[0] if len(roots) == 1 else None
    if not root or root not in _scan_lock_roots:
        return
    p = _scan_lock_path(root)
    try:
        _write_lock_file(p, {'pid': os.getpid(), 'started': _iso(),
                             'updated': time.time(), 'progress': str(text)})
    except Exception:
        pass


def spawn_background_worker(project_path, proj_folder):
    """Run the memory update (lessons scan, then refresh) in a DETACHED child
    process so it survives archeus exiting to launch claude.exe — on the .bat
    path the TUI process dies the moment a session is picked, which used to
    kill the daemon-thread scan mid-flight. Dedup via scan.lock. Returns the
    Popen or None."""
    import sys
    import subprocess
    root = os.path.abspath(project_path or '')
    if not root or not os.path.isdir(root):
        return None
    if scan_lock_status(project_path) is not None:
        return None
    # Claim under the lock. The check used to be an unsynchronised read of
    # _bg_active that nothing ever wrote here, so two callers arriving together
    # both passed it and both spawned a detached worker — and the child only
    # takes scan.lock some milliseconds later. The claim is time-boxed because
    # the child, not this process, decides when the work is done.
    key = _lock_root(root)              # one folder, one cooldown, whatever the spelling
    with _bg_lock:
        # -inf, not 0: time.monotonic() is seconds since BOOT on every platform,
        # so 0 as the "never spawned" sentinel put the whole first minute of
        # uptime inside the cooldown and suppressed every spawn. Invisible in
        # development (uptime is hours) and on the Windows CI runners (minutes
        # to reach the job); deterministic on a Linux runner, which starts the
        # job ~30s after boot, and on archeus launched from a login shortcut.
        if time.monotonic() - _bg_spawned.get(key, float('-inf')) < _BG_SPAWN_COOLDOWN:
            return None
        _bg_spawned[key] = time.monotonic()
    pkg_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = os.environ.copy()
    env['PYTHONPATH'] = pkg_parent + (
        os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    flags = (getattr(subprocess, 'DETACHED_PROCESS', 0)
             | getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    from . import proc
    try:
        return subprocess.Popen(
            [sys.executable, '-m', 'claude_sessions', '--bg-scan',
             root, proj_folder or ''],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=flags, cwd=pkg_parent, env=env,
            start_new_session=not proc.WINDOWS)
    except Exception:
        _c.log.exception('memory: bg worker spawn failed')
        with _bg_lock:
            _bg_spawned.pop(key, None)
        return None


# ── Claude calls (monkeypatched in tests) ────────────────────

def extract_model():
    """Economy model for archeus's OWN internal generation calls (memory,
    lessons, CLAUDE.md, agent/hook/skill gen). '' = leave the account default."""
    try:
        from .config import load_settings
        return (load_settings().get('extract_model') or '').strip()
    except Exception:
        return ''


def _budget_args():
    """`--max-budget-usd`, when the user has set a cap (moved to llmcall, P6)."""
    from .llmcall import budget_args
    return budget_args()


def _provider_headless(model):
    """(env, model) for one of archeus's OWN headless calls when the user has
    named a provider profile for them, else (None, model).

    Its own setting (`headless_provider_id`) rather than whatever a session was
    last launched on: these run unattended, from a hook and from background
    threads, so the backend they spend has to be chosen once and deliberately.

    Routed through `omniroute.prepare_launch`, the same seam an interactive
    launch uses — so the gateway gets started, the failover proxy gets started,
    and an unreachable backend fails here with a reason instead of returning an
    empty answer that reads as "the model said nothing".

    The model is replaced, not kept: `extract_model()` names an Anthropic model
    that a local backend cannot resolve, so a routed call has to ask for the
    profile's own model id.  Raises whatever prepare_launch raises."""
    from .config import load_settings, provider_profile
    s = load_settings()
    prof = provider_profile(s.get('headless_provider_id') or '', s)
    if not prof:
        return None, model
    pm = (prof.get('model') or '').strip()
    if not pm:
        return None, model
    from . import omniroute
    # On top of the thread's account env, not os.environ: the account still
    # decides CLAUDE_CONFIG_DIR (where the transcript lands, which MCP servers
    # load), and only the model endpoint moves.
    env = dict(getattr(_tls, 'env', None) or os.environ)
    env.update(omniroute.prepare_launch(pm, prof)[0])
    return env, pm


#: True when the LAST _claude_stdin call ended because the user pressed ESC,
#: rather than because the model returned nothing. Same shape as
#: `last_call_cost` below and for the same reason: the callers that care about
#: the distinction are few, and widening the return type would touch every
#: caller that does not.
last_call_cancelled = False


def use_account(env):
    """Context manager: every headless Claude call on THIS thread spends the
    account described by *env*, until the block ends.

    Thread-local for the same reason `_tls.silent` is: it is a property of the
    work running on this thread, and the call that needs it sits five frames
    below the code that knows the answer (the build queue picks the account, and
    `_claude_stdin` is what spawns). The alternative was an `env=` parameter on
    auto_cycle, refresh_memory, _extract and _claude_json — four signatures to
    keep in step for one value that never varies within a project.

    Until this existed, every build spent whichever account the archeus PROCESS
    resolved, whatever the project belonged to. It is also what makes quota
    attribution right: quota.preflight reads CLAUDE_CONFIG_DIR out of this dict
    to decide which account's headroom it is about to use.
    """
    import contextlib

    @contextlib.contextmanager
    def _held():
        prev = getattr(_tls, 'env', None)
        _tls.env = env or None
        try:
            yield
        finally:
            _tls.env = prev
    return _held()


def headless_harness():
    """Which CLI runs archeus's own calls: the setting when it names one that
    can, else Claude Code when it is installed, else the first installed
    harness that can — a machine with only pi builds memory unconfigured."""
    from . import harnesses as _h
    from .config import load_settings, get_claude_exe
    off = _h.disabled()
    able = [h for h in _h.ids() if h == _h.DEFAULT
            or (_h.descriptor(h).get('headless_argv') and h not in off)]
    want = (load_settings().get('headless_harness') or '').strip()
    if want in able:
        return want
    if get_claude_exe():
        return _h.DEFAULT
    return next((h for h in able if h != _h.DEFAULT and _h.exe(h)), _h.DEFAULT)


def _claude_stdin(prompt, cwd, timeout=EXTRACT_TIMEOUT,
                  crumbs=('ARCHEUS', 'MEMORY'), label='Working with Claude...',
                  model=None, extra_args=()):
    """Run `claude -p` reading the prompt from stdin (avoids the Windows
    command-line length limit). Foreground: visible progress bar (ESC cancels).
    Background threads (_tls.silent): headless subprocess, no UI/keyboard.
    `model` overrides the economy extract_model; '' forces the account default.
    `extra_args` is how _claude_json adds the structured-output flags without
    becoming a second spawn site.
    Returns stdout text or ''.

    Every prompt leaves with `sessions.HEADLESS_MARK`. `claude -p` writes a
    transcript into ~/.claude/projects exactly like a session you had, so
    archeus's own calls — extract a module, distil lessons, compress
    CLAUDE.md — were being listed back to you as "session topics" and costing
    always-on CLAUDE.md tokens to describe archeus talking to itself. This is
    the one seam every headless call passes through, so marking here is both
    complete and impossible to forget at a new call site."""
    global last_call_error, last_call_cancelled
    last_call_cancelled = False
    from .config import get_claude_exe
    from .llmcall import build_headless_args
    last_call_error = ''
    from . import harnesses as _h
    hid = headless_harness()
    if hid != _h.DEFAULT:
        # Another CLI. `model` and `extra_args` are Claude Code's vocabulary
        # (an Anthropic id, the JSON-schema flags), so neither is passed on —
        # the model is the one chosen for this CLI, and `_claude_json` asks for
        # its shape in the prompt instead.
        d = _h.descriptor(hid)
        exe = _h.exe(hid)
        if not exe:
            last_call_error = '%s was not found' % d['label']
            from . import events
            events.record('memory', last_call_error)
            return ''
        from .config import load_settings, account_env
        m = (load_settings().get('headless_harness_model') or '').strip()
        try:
            args, prompt = build_headless_args(exe, prompt, m, harness=hid)
        except RuntimeError as e:
            last_call_error = str(e)
            from . import events
            events.record('memory', last_call_error)
            return ''
        env = account_env(_h.home_dir(hid))
    else:
        exe = get_claude_exe()
        if not exe:
            last_call_error = ('the claude executable was not found — install '
                               'Claude Code or pi, or pick the CLI for '
                               "archeus's own calls in Settings")
            from . import events
            events.record('memory', last_call_error)
            return ''
        m = extract_model() if model is None else (model or '').strip()
        try:
            env, m = _provider_headless(m)
        except Exception as e:
            # backend down, gateway refused to start, model not in the catalogue —
            # all of which are the user's setting being wrong, so say so instead of
            # silently spending the Anthropic account they routed away from.
            if not getattr(_tls, 'silent', False):
                try:
                    from .ui import flash
                    flash(f'Provider unavailable: {e}', ok=False, secs=1.8)
                except Exception:
                    pass
            return ''
        # Not routed: fall back to the account this thread was told to spend. Both
        # branches below take the same `env`, which is also what gives the
        # FOREGROUND path an account at all — it used to pass none.
        if env is None:
            env = getattr(_tls, 'env', None)
        args, prompt = build_headless_args(exe, prompt, m, _budget_args(), extra_args)
    if getattr(_tls, 'silent', False):
        from .gui_api import _run_cancellable
        try:
            return _run_cancellable(args, input_text=prompt, cwd=cwd, timeout=timeout, env=env)
        except Exception:
            return ''
    from .ui import run_with_progress_stdin
    out, cancelled = run_with_progress_stdin(
        args, prompt, crumbs, label, timeout=timeout, cwd=cwd, env=env)
    last_call_cancelled = bool(cancelled)
    return out or ''


# Moved to the UI-free `llmcall` (P6 seam): V1's claude_code adapter parses its
# call results with the same two functions.
from .llmcall import parse_json as _parse_json, unwrap_structured  # noqa: E402,F401


#: why the last headless call failed, or ''. Same module-level-latch idiom as
#: `last_call_cost` below, and for the same reason: the failure happens three
#: frames below the code that has to report it. Set by gui_api._run_cancellable
#: on a nonzero exit, cleared at the start of each call.
last_call_error = ''

def why_failed(default='No output from Claude'):
    """What the last headless call actually said, for a caller that would
    otherwise report "No output from Claude" — which, for a rate-limited
    account, was every one of them."""
    return last_call_error or default


def last_call_cost():
    """`total_cost_usd` of the last _claude_json envelope on THIS thread, or None.
    Thread-local, so a background thread's call cannot overwrite the figure a
    caller on another thread is about to book. The JSON output format carries
    the real figure, which is strictly better than the COST_PER_MTOK estimate
    archeus otherwise has to make about its own calls."""
    cost = getattr(_tls, 'last_call_cost', None)
    _tls.last_call_cost = None      # booked once: a caller that made no call books nothing
    return cost


def _claude_json(prompt, cwd, schema, **kw):
    """`claude -p --output-format json --json-schema <schema>` → the validated
    object, or None.

    This replaces recovering JSON from prose. `_parse_json` strips code fences
    and slices between the first '{' and the last '}' — a heuristic that returns
    None the moment the model wraps its answer in a sentence, and one that has
    no way to notice it got a DIFFERENT shape than asked for.

    The fallback is load-bearing, not defensive padding: Claude Code before
    v2.1.205 silently ignored a schema it considered invalid and returned
    unstructured text, so an older CLI lands on exactly the old behaviour rather
    than on nothing.
    """
    _tls.last_call_cost = None
    from .harnesses import DEFAULT
    if headless_harness() != DEFAULT:
        # no schema flag outside Claude Code: ask for the shape in words and
        # take the prose-recovery path that was already the fallback
        raw = _claude_stdin(
            prompt + '\n\nAnswer with ONLY one JSON object, no prose and no '
            'code fence, matching this JSON Schema:\n' + json.dumps(schema),
            cwd, **kw)
        return _parse_json(raw) if raw else None
    raw = _claude_stdin(prompt, cwd, extra_args=(
        '--output-format', 'json', '--json-schema', json.dumps(schema)), **kw)
    if not raw:
        return None
    parsed, _tls.last_call_cost = unwrap_structured(raw)
    return parsed


#: The shape _extract asks for, as a JSON Schema Claude Code enforces. The
#: prompt still SPELLS OUT the shape below, deliberately: that text is what the
#: fallback path (an older CLI, or a rejected schema) relies on.
GRAPH_SCHEMA = {
    'type': 'object',
    'properties': {
        'summary': {'type': 'string'},
        'entities': {'type': 'array', 'items': {
            'type': 'object',
            'properties': {'name': {'type': 'string'},
                           'type': {'type': 'string',
                                    'enum': ['module', 'component', 'concept',
                                             'service', 'model']},
                           'summary': {'type': 'string'}},
            'required': ['name', 'type', 'summary']}},
        'relations': {'type': 'array', 'items': {
            'type': 'object',
            'properties': {'source': {'type': 'string'},
                           'target': {'type': 'string'},
                           'rel': {'type': 'string',
                                   'enum': ['uses', 'calls', 'depends_on',
                                            'contains', 'implements']}},
            'required': ['source', 'target', 'rel']}},
    },
    'required': ['summary', 'entities', 'relations'],
}


def _extract(corpus_text, cwd, unit='', progress=''):
    """Claude → {summary, entities:[{name,type,summary}], relations:[{source,target,rel}]}
    for one repo/module unit."""
    prompt = (
        "You are building a knowledge graph for a software project module. From "
        "the MODULE CONTENT below, extract: a one-sentence summary of what this "
        f"module ({unit or 'module'}) does, its key entities (components, "
        "services, data models, concepts), and relationships between them.\n\n"
        "Output ONLY valid JSON, no prose, no code fences:\n"
        '{"summary":"one sentence","entities":[{"name":"...",'
        '"type":"module|component|concept|service|model","summary":"one concise sentence"}],'
        '"relations":[{"source":"EntityName","target":"EntityName","rel":"uses|calls|depends_on|contains|implements"}]}\n\n'
        "At most ~15 entities. Use entity NAMES (not ids) in relations.\n\n"
        f"MODULE CONTENT:\n{corpus_text}"
    )
    label = f"Analyzing {unit} with Claude...  {progress}".strip()
    data = _claude_json(prompt, cwd, GRAPH_SCHEMA,
                        crumbs=('ARCHEUS', 'MEMORY', unit or 'EXTRACT'), label=label)
    # None means the CALL failed (timeout, budget, unparseable) — which is a
    # different fact from "this module has no entities", and the caller must be
    # able to tell them apart. Returning an empty result for a failure made the
    # loop invalidate every fact it already knew about the module AND record its
    # hashes as current, so the module's memory was wiped and never retried.
    # an answer without an entities list is a malformed answer, not an empty one
    if not isinstance(data, dict) or not isinstance(data.get('entities'), list):
        return None

    def _dicts(v):
        return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []

    def _text(v):
        return v if isinstance(v, str) else ''
    # the prose fallback is not schema-checked: a name or endpoint that is not a
    # string would reach _consolidate and fail every later refresh
    entities = [dict(e, summary=_text(e.get('summary')))
                for e in _dicts(data['entities'])
                if isinstance(e.get('name'), str) and e['name'].strip()]
    relations = [r for r in _dicts(data.get('relations'))
                 if isinstance(r.get('source'), str) and isinstance(r.get('target'), str)]
    return {'summary': _text(data.get('summary')),
            'entities': entities, 'relations': relations}


def _answer(context, question, cwd):
    prompt = (
        "Answer the QUESTION about this project using ONLY the knowledge-graph "
        "CONTEXT below (entities, relationships, file summaries). Be concise and "
        "specific; if the context is insufficient, say so.\n\n"
        f"CONTEXT:\n{context}\n\nQUESTION: {question}\n"
    )
    return _claude_stdin(prompt, cwd, timeout=120,
                         crumbs=('ARCHEUS', 'ASK'),
                         label='Asking Claude about the project...').strip()


# ── corpus / units (whole-project coverage) ──────────────────

_EXCLUDE_NAMES = {'claude.md', 'claude.local.md'}
_INTERFACE_HINTS = ('interface', 'api', 'service', 'controller', 'main', 'program',
                    'index', '__init__', 'module', 'core', 'manager', 'model', 'repository')


def _rel(root, f):
    try:
        # Only the host separator is a separator: on POSIX 'a\b.md' is a literal name
        # and must not collapse into the key of 'a/b.md'.
        return os.path.relpath(f, root).replace(os.sep, '/')
    except Exception:
        return os.path.basename(f)


def _module_of(root, rsorted, f, repo_label='', depth=2):
    """Module key = the file's dirname relative to its OWNING REPO (not the
    project root), capped at `depth` segments. Fixes the old parts[1] scheme
    that collapsed single-package repos into one '(root)' unit."""
    ap = os.path.normcase(os.path.abspath(f))
    base = root
    for rp in rsorted:
        nrp = os.path.normcase(rp)
        if ap == nrp or ap.startswith(nrp + os.sep):
            base = rp
            break
    rel = _rel(base, f)
    dirs = rel.split('/')[:-1]
    # non-git fallback: cluster label is the top-level dir itself — drop the
    # duplicate leading segment so the module is relative to the cluster
    if dirs and base == root and dirs[0] == repo_label:
        dirs = dirs[1:]
    return '/'.join(dirs[:depth]) or '(root)'


def _units(project_path, proj_folder):
    """Whole project split into (repo, module, [abs files]) units — every repo
    and its modules, ordered most-important (most files) first."""
    from . import connections
    root = os.path.abspath(project_path)
    files, _ = connections._walk_source_files(root, connections.GROUP_MAX_FILES)
    files = [f for f in files if os.path.basename(f).lower() not in _EXCLUDE_NAMES]
    repos = connections._discover_repos(root, proj_folder)
    rsorted = sorted((os.path.abspath(p) for p in repos), key=len, reverse=True)
    groups = {}
    for f in files:
        repo = connections._cluster_of(f, root, rsorted)
        module = _module_of(root, rsorted, f, repo_label=repo)
        groups.setdefault((repo, module), []).append(f)
    # A nested directory holding a file or two is part of its parent, not a
    # module: a unit costs a Claude call and a rule file, and an app-router tree
    # is one directory per page. Once a subproject became its own cluster the
    # module keys turned relative to IT, so `www/app` split into twenty units of
    # one file each — this folds them back and leaves the real modules alone.
    for (repo, module), fs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if '/' in module and len(fs) < MIN_UNIT_FILES:
            groups.setdefault((repo, module.rsplit('/', 1)[0]), []).extend(fs)
            del groups[(repo, module)]
    units = sorted(groups.items(), key=lambda kv: len(kv[1]), reverse=True)
    return [(r, m, fs) for (r, m), fs in units]


def _representative(files):
    """Pick the most informative files of a module (interfaces/headers/entry +
    largest), capped, so a module is covered without sending everything."""
    def score(f):
        b = os.path.basename(f).lower()
        s = 5 if any(k in b for k in _INTERFACE_HINTS) else 0
        if os.path.splitext(b)[1] in ('.h', '.hpp', '.cs', '.ts', '.py', '.go'):
            s += 2
        try:
            s += min(os.path.getsize(f) // 2500, 6)
        except OSError:
            pass
        return s
    return sorted(files, key=score, reverse=True)[:MODULE_MAX_FILES]


def _unit_corpus(root, files):
    parts, total = [], 0
    for f in files:
        rel = _rel(root, f)
        piece = f"### FILE: {rel}\n{_read(f, PER_FILE_CHARS)}"
        if total + len(piece) > PER_BATCH_CHARS:
            break
        parts.append(piece)
        total += len(piece)
    return '\n\n'.join(parts)


def _read(f, limit=-1):
    try:
        with open(f, encoding='utf-8', errors='ignore') as fh:
            return fh.read(limit)
    except Exception:
        return ''


# ── refresh (cognify) — per repo/module, whole project ───────

def _project_opts(project_path, encoded=None):
    from .config import load_settings
    st = load_settings()
    if encoded is None:
        try:
            from .paths import encode_component
            encoded = encode_component(os.path.abspath(project_path or ''))
        except Exception:
            encoded = ''
    proj = (st.get('project_defaults') or {}).get(encoded)
    return st, proj if isinstance(proj, dict) else {}


def auto_enabled(project_path, encoded=None):
    """Is this project opted into BACKGROUND auto-memory?

    One answer for every runner that schedules work on its own: the GUI's
    periodic pass, the TUI's, and the detached worker. The flag it reads is the
    same `project_defaults[enc].auto_memory` the GUI checkbox writes — which
    previously only the GUI scheduler consulted, so ticking the box did nothing
    outside a running GUI window and the TUI had no way to set it at all.

    Explicit opt-in, deliberately: a machine-wide default here would mean an
    hourly Claude spend on every project archeus can see."""
    _st, proj = _project_opts(project_path, encoded)
    return proj.get('auto_memory') is True


def refresh_on_open(project_path, encoded=None):
    """Should opening this project kick off a refresh?

    A different question from `auto_enabled` — this one is scoped to something
    you just did, so for a project with no opinion the global
    `memory_auto_refresh` decides and the long-standing behaviour is unchanged.

    Opting a project into background auto-memory used to imply this too, and
    that is exactly what made the configured cadence not mean anything: the
    scheduler waited the interval, and then opening the project spent a cycle
    anyway. Background auto-memory now means the scheduler OWNS the spend —
    launch, then the interval, and nothing else. Pressing Build with Claude
    still refreshes on demand; that is a decision, not a side effect of
    navigating."""
    st, proj = _project_opts(project_path, encoded)
    if 'auto_memory' in proj:
        # True  -> the scheduler owns it, so opening must not add a cycle
        # False -> explicitly turned off; an explicit no beats the global default
        return False
    return st.get('memory_auto_refresh') == 'open'


#: sidecar the stale-on-edit hook appends to. Owned HERE, not in the hook: a
#: hook script is an entry point, and it reconfigures stdout at import because
#: Claude Code hands it a pipe. Importing one as a library ran that line in a
#: process that has no stdout at all — a windowed pythonw, i.e. the GUI — and
#: `AttributeError: 'NoneType' object has no attribute 'reconfigure'` took down
#: the whole auto-memory cycle. The dependency now points the other way.
DIRTY_LOG = 'dirty.log'


def dirty_log_path(project_path):
    return os.path.join(os.path.abspath(project_path or ''), MEM_SUBDIR, DIRTY_LOG)


def drain_dirty(project_path):
    """Paths the stale-on-edit hook recorded since the last cycle, and clear it.

    Take-read-remove, like `recall.fold_hits`: the log is a hint that work is
    owed, and a hint consumed twice is a wasted call. Returns a set of absolute
    paths (empty when the hook is not installed, which is the normal case)."""
    p = dirty_log_path(project_path)
    out = set()
    try:
        # take the log out of circulation first: the hook appends from another
        # process, so a line landing between a read and an in-place remove is lost
        taken = '%s.%d.draining' % (p, os.getpid())
        os.replace(p, taken)                 # no log yet, or another drain took it
        try:
            out |= _read_dirty(taken)
        except OSError:
            _put_back(taken, p)              # unreadable: the work is still owed
            return set()
        os.remove(taken)
    except Exception:
        pass
    # a drain that died mid-way (crash, kill) leaves its copy behind: take those too
    for orphan in _orphan_drains(p):
        try:
            out |= _read_dirty(orphan)
            os.remove(orphan)
        except OSError:
            pass
    return out


def _orphan_drains(p):
    # only the `<log>.<pid>.draining` names drain_dirty mints: a user's own
    # `dirty.log.<anything>.draining` file is neither read nor removed
    rx = re.compile(re.escape(os.path.basename(p)) + r'\.\d+\.draining\Z')
    return [f for f in glob.glob(glob.escape(p) + '.*.draining')
            if rx.match(os.path.basename(f))]


def _read_dirty(path):
    with open(path, encoding='utf-8', errors='ignore') as f:
        return {os.path.abspath(line.strip()) for line in f if line.strip()}


def _put_back(taken, p):
    # never os.replace over p: the hook may have written a fresh log meanwhile.
    # link fails if p exists (no clobber); then append the raw bytes instead.
    try:
        os.link(taken, p)
        os.remove(taken)
        return
    except OSError:
        pass
    try:
        with open(taken, 'rb') as src:
            data = src.read()
        with open(p, 'ab') as dst:
            dst.write(data)
        os.remove(taken)
    except OSError:
        pass                                 # leave the .draining file for the next drain


def has_dirty(project_path):
    """True if the edit hook recorded anything — checked WITHOUT draining, so a
    staleness probe never eats the signal a refresh still needs."""
    try:
        p = dirty_log_path(project_path)
        return (os.path.isfile(p) and os.path.getsize(p) > 0) or bool(_orphan_drains(p))
    except OSError:
        return False


def dirty_count(project_path):
    """How many edits are queued. Same no-drain contract as has_dirty —
    `drain_dirty` stays the only remover, or a display would eat the work."""
    try:
        p = dirty_log_path(project_path)
        n = 0
        for q in [p] + _orphan_drains(p):
            try:
                with open(q, encoding='utf-8', errors='replace') as f:
                    n += sum(1 for line in f if line.strip())
            except OSError:
                pass
        return n
    except OSError:
        return 0


COST_HISTORY = 24


def charge(mem, cost):
    """Fold *cost* (the figure of the Claude call that just returned, passed by
    the caller from `last_call_cost()` on the same thread) into the graph's
    running total, and return it.

    `last_cost_usd` only ever held the MOST RECENT cycle, so what memory has
    cost over its lifetime was unmeasurable — the number was overwritten by the
    next cycle before anything could add it up. One writer, called wherever a
    memory call is paid for; `ask_memory` deliberately does not call it, because
    a query is not memory being built.
    """
    c = cost
    if not c or not isinstance(c, (int, float)) or not math.isfinite(c):
        return 0.0
    prev = mem.get('cost_usd_total')
    if not finite_number(prev):
        prev = 0
    mem['cost_usd_total'] = round(prev + c, 4)
    history = mem.get('cost_history')
    if not isinstance(history, list):
        history = []
    mem['cost_history'] = (history + [round(c, 4)])[-COST_HISTORY:]
    return c


def _file_sig(path):
    """(mtime_ns, size) — the cheap half of the change check."""
    try:
        st = os.stat(path)
        return [st.st_mtime_ns, st.st_size]
    except OSError:
        return None


def _changed_units(root, units, mem):
    """(todo, deleted, cur_hashes): units whose representative files changed or
    that the current graph doesn't cover yet, plus tracked files now gone.
    No Claude calls. Shared by refresh_memory and is_stale.

    A file is re-hashed only when its (mtime, size) differs from the recorded
    signature. Content hash stays the source of truth — a file touched but not
    changed must not cost a Claude call — but an unchanged tree now costs one
    `stat` per file instead of a full SHA-256 read of the whole project, which
    is what this paid on every scheduler tick and every project open. Same idea
    as the hash tree Cursor walks: compare cheaply, descend only where it
    differs. Records with no signature (written before this existed) hash once
    and gain one.
    """
    from .workspace import _sha256_file
    prov = mem.get('provenance', {})
    cur_hashes = {}
    cur_sigs = {}
    todo = []
    for repo, module, fs in units:
        changed = False
        for f in fs:
            rel = _rel(root, f)
            old = prov.get(rel) or {}
            sig = _file_sig(f)
            cur_sigs[rel] = sig
            if sig is not None and old.get('sig') == sig and old.get('hash'):
                cur_hashes[rel] = old['hash']       # unchanged on disk
                continue
            hv = _sha256_file(f)
            cur_hashes[rel] = hv
            if old.get('hash') != hv:
                changed = True
        if changed:
            todo.append((repo, module, fs))
    # key-scheme drift (e.g. v1→v2 module remap): units with unchanged hashes
    # but no entities under the current key must still be (re)extracted
    covered = {(e.get('repo'), e.get('module')) for e in mem.get('entities', [])}
    todo_keys = {(r, m) for r, m, _ in todo}
    if mem.get('entities'):
        for repo, module, fs in units:
            if (repo, module) not in covered and (repo, module) not in todo_keys:
                todo.append((repo, module, fs))
                todo_keys.add((repo, module))
    deleted = [rel for rel in prov if rel not in cur_hashes]
    cur = {rel: {'hash': h, 'sig': cur_sigs.get(rel)} for rel, h in cur_hashes.items()}
    return todo, deleted, cur


def _stamp_fresh(project_path, proj_folder):
    """Re-baseline workspace freshness against the CURRENT repo state.

    Called whenever memory is confirmed to match the code — after a refresh, and
    after a check that found nothing to do. Both mean the same thing to the
    freshness score, and only the first one used to say so."""
    try:
        from . import workspace
        workspace.update_manifest(project_path, proj_folder, 'memory')
    except Exception:
        _c.log.exception('memory: freshness stamp failed')


def _prioritise(todo, mem, edited=(), sigs=None, root=''):
    """Order the units a cycle will extract, most valuable first.

    Two problems with taking them in `_units` order, which is by file COUNT:
    the budget then keeps the biggest modules and drops the important small
    ones (a repo's entry point is rarely its largest directory), and the
    coverage-repair units appended by `_changed_units` land at the very end,
    making them the first casualties of the cap that was meant to catch up on
    them. Rank by dependency degree — the measure the graph already computes,
    and the same signal Aider's repo map ranks on — with never-covered units
    first because a unit with no entities at all contributes nothing until it
    is extracted once.

    Recency breaks the remaining tie, ahead of size: a module written this
    afternoon is what a session is about, and file count is not a proxy for it.
    The mtimes come from the signatures `_changed_units` already stat'ed, so
    this costs no syscall; an unknown file sorts as oldest.
    """
    rank = {}
    covered = set()
    for e in mem.get('entities', []):
        key = (e.get('repo'), e.get('module'))
        covered.add(key)
        rank[key] = max(rank.get(key, 0), _number(e.get('rank')))
    edited = {os.path.normcase(os.path.abspath(p)) for p in (edited or ())}
    sigs = sigs or {}

    def _mtime(f):
        sig = (sigs.get(_rel(root, f)) or {}).get('sig') or ()
        return sig[0] if sig else 0

    def _key(u):
        repo, module, fs = u
        just_edited = bool(edited) and any(
            os.path.normcase(os.path.abspath(f)) in edited for f in fs)
        return (not just_edited,                          # what you just touched
                (repo, module) in covered,                # then never-covered
                -rank.get((repo, module), 0),             # then most-depended-on
                -max((_mtime(f) for f in fs), default=0),  # then most recent
                -len(fs))                                 # then biggest

    return sorted(todo, key=_key)


def _reserve_for_new(todo, budget, mem):
    """Move up to half a cycle's budget worth of never-covered units to the front.

    `_prioritise` puts them ahead of covered units, but BEHIND what you just
    edited — and the edit log is refilled by every turn you work. So a project
    under active development spent all six calls an hour on units it already
    knew, and a subproject added to it stayed absent from the graph indefinitely
    while auto-memory reported itself as working. Half the budget is reserved so
    the new thing lands and the thing you are editing still stays current.
    """
    covered = {(e.get('repo'), e.get('module')) for e in mem.get('entities', [])}
    keep = max(1, budget // 2)
    head, rest = [], []
    for u in todo:
        (head if (u[0], u[1]) not in covered and len(head) < keep else rest).append(u)
    return head + rest


def is_stale(project_path, proj_folder):
    """True if the project's source changed since its memory graph was built —
    a cheap hash-only check (no Claude). Used to decide whether an auto-refresh
    is worth running.

    An empty graph counts as stale. It used to return False, which meant
    auto-memory could never BOOTSTRAP: a project you had opted in stayed at zero
    entities forever, and the only way to start was a manual build. That guard
    existed because a first build was all-or-nothing and expensive; now a cycle
    takes `auto_cap` units at a time and the rest wait for the next one, so a
    first build is just a longer sequence of budgeted cycles."""
    try:
        # the edit hook already said so — no walk, no stat, no hashing
        if has_dirty(project_path):
            return True
        mem = load_memory(project_path, proj_folder)
        if not mem.get('entities'):
            return bool(_units(project_path, proj_folder))
        root = os.path.abspath(project_path)
        units = _units(project_path, proj_folder)
        todo, deleted, _ = _changed_units(root, units, mem)
        return bool(todo or deleted)
    except Exception:
        _c.log.exception('memory: is_stale check failed')
        return False


def refresh_memory(project_path, proj_folder, project_name, auto_cap=None):
    """(Re)extract the semantic graph across EVERY repo and its important
    modules. Incremental by file hash; only changed modules are re-analyzed.

    `auto_cap`: how many changed units one cycle may extract. The rest are left
    in `pending_units` for the next cycle rather than abandoning the run — see
    the note in the body.

    Raises MemoryBusy if another process is already scanning this project."""
    with scan_guard(project_path):
        return _refresh_locked(project_path, proj_folder, project_name, auto_cap)


def _refresh_locked(project_path, proj_folder, project_name, auto_cap=None):
    from .config import load_settings
    root = os.path.abspath(project_path)
    mem = load_memory(project_path, proj_folder)
    prov = mem.get('provenance', {})
    units = _units(project_path, proj_folder)

    # consumed here rather than in is_stale: a probe must not eat the signal a
    # refresh still needs. The paths only reorder work — the hash gate below is
    # still what decides whether a unit is genuinely changed.
    edited = drain_dirty(project_path)

    todo, deleted, cur_hashes = _changed_units(root, units, mem)
    if not todo and not deleted and mem.get('entities'):
        mem['last_extracted'] = 0        # nothing to do is not "we did work"
        # …and nothing to do also means nothing is queued. This never cleared
        # the counters, so one failed cycle left "6 module(s) still queued" on
        # screen indefinitely, long after the work had actually completed.
        mem['pending_units'] = mem['last_failed'] = mem['last_skipped'] = 0
        mem['last_error'] = ''
        # Reinforcement still has to land. fold_hits ran ONLY in the full path
        # below, and this early return is the common case on a settled repo —
        # so on this very project the sidecar held 807 recorded hits while the
        # highest `hits` value in the graph was 1. The counter that decides
        # what eviction keeps was, in practice, never incremented.
        try:
            from .recall import fold_hits, drop_folds
            if not fold_hits(project_path, proj_folder, mem, defer=True):
                drop_folds(project_path, proj_folder, mem)
            elif save_scan(project_path, proj_folder, mem):
                drop_folds(project_path, proj_folder, mem)
        except Exception:
            _c.log.exception('memory: folding recall hits failed')
        # …but it IS a verification that the memory matches the code right now,
        # which is a stronger statement than "we did work" and the one the
        # freshness score asks for. Without it, a commit that touched no source
        # file (docs, a README) moved HEAD, nothing needed re-extracting, and
        # the workspace screen reported the project stale while auto-memory was
        # switched on and working perfectly. Costs no Claude call.
        _stamp_fresh(project_path, proj_folder)
        return mem
    todo = _prioritise(todo, mem, edited, cur_hashes, root)

    # How much this cycle may do. `auto_cap` used to be all-or-nothing: more
    # changed units than the cap and the whole run returned having done NOTHING,
    # so the harder you worked the less memory updated — and because provenance
    # is now only advanced for units actually extracted, the remainder is simply
    # picked up by the next cycle. A busy repo converges instead of stalling.
    max_calls = load_settings().get('memory_max_calls') or None
    budget = min(x for x in (auto_cap, max_calls) if x) if (auto_cap or max_calls) else None
    skipped_units = 0
    if budget:
        skipped_units = max(0, len(todo) - budget)
        todo = _reserve_for_new(todo, budget, mem)[:budget]

    touched_units = {(r, m) for r, m, _ in todo}
    current_units = {(r, m) for r, m, _ in units}          # units that still exist
    current_strs = {f"{r}/{m}" for r, m in current_units}
    now = _iso()

    prev = mem.get('entities', [])
    # entities of untouched units: carry as-is, but INVALIDATE (not delete) any
    # whose unit no longer exists — temporal history is preserved
    kept = []
    for e in prev:
        if (e.get('repo'), e.get('module')) in touched_units:
            continue                                       # reconciled below
        if (e.get('type') != 'lesson'
                and (e.get('repo'), e.get('module')) not in current_units
                and e.get('valid', True)):
            e['valid'] = False
            e['invalidated_at'] = now
        kept.append(e)

    # index prior entities of touched units so re-extraction UPDATES them in
    # place (keeping hits/created_at) and DISAPPEARED ones get invalidated
    prev_touched = {}
    for e in prev:
        if (e.get('repo'), e.get('module')) in touched_units:
            prev_touched[(f"{e.get('repo')}/{e.get('module')}", e.get('name'))] = e

    summaries = {u: s for u, s in mem.get('summaries', {}).items() if u in current_strs}
    relations = [r for r in mem.get('relations', []) if r.get('unit') in current_strs]

    n = len(todo)
    done_hashes = {}
    done_units = []
    failed_units = 0
    last_error = ''
    spent = 0.0
    for i, (repo, module, fs) in enumerate(todo):
        unit = f"{repo}/{module}"
        corpus = _unit_corpus(root, _representative(fs))
        if not corpus.strip():
            continue
        # Extract BEFORE discarding what we already know. The old order popped
        # the unit's summary and relations first, so a failed or empty call left
        # the module stripped of everything and nothing to put back.
        last_call_cost()    # discard a figure an earlier call on this thread left unbooked
        ex = _extract(corpus, root, unit=unit, progress=f"({i + 1}/{n})")
        # the real figure from the headless JSON envelope, which was recorded
        # and then read by nothing outside the tests — so what a cycle costs
        # has never been visible anywhere in the product
        spent += charge(mem, last_call_cost())
        if ex is None:
            # the call failed: keep the old facts, do NOT record these hashes,
            # and count the unit so the next cycle picks it up again
            failed_units += 1
            if last_call_error:
                last_error = last_call_error
            _report_progress(f"memory {i + 1}/{n}", project_path)
            continue
        summaries.pop(unit, None)
        relations = [r for r in relations if r.get('unit') != unit]
        if ex.get('summary'):
            summaries[unit] = ex['summary']
        rel0 = _rel(root, fs[0])
        fresh_names = set()
        for e in ex['entities']:
            name = e.get('name')
            if not name:
                continue
            fresh_names.add(name)
            old = prev_touched.pop((unit, name), None)
            if old is not None:                            # fact still true → update
                # `confirmed_at` is the LAST time a re-read of this unit still
                # emitted the fact, which is the only thing that can answer "is
                # this still true". `created_at` cannot: it is the FIRST
                # sighting and never moves, so a fact confirmed daily for a year
                # looks exactly as old as one seen once.
                old.update({'type': _enum(e.get('type'),
                                          _TYPES, old.get('type', 'concept')),
                            'summary': e.get('summary', old.get('summary', '')),
                            'source_files': [rel0], 'valid': True,
                            'confirmed_at': now})
                old.pop('stale', None)
                old.pop('invalidated_at', None)
                kept.append(old)
            else:
                kept.append({'id': f"entity:{repo}:{module}:{name}", 'name': name,
                             'type': _enum(e.get('type'), _TYPES, 'concept'),
                             'summary': e.get('summary', ''),
                             'repo': repo, 'module': module, 'source_files': [rel0],
                             'valid': True, 'created_at': now,
                             'confirmed_at': now, 'hits': 0})
        # prior entities of this unit not re-emitted → invalidated (kept as history)
        for (u, _nm), old in list(prev_touched.items()):
            if u == unit:
                if old.get('valid', True):
                    old['valid'] = False
                    old['invalidated_at'] = now
                kept.append(old)
                prev_touched.pop((u, _nm), None)
        names = fresh_names
        for r in ex['relations']:
            if r.get('source') in names and r.get('target') in names:
                relations.append({'source': r['source'], 'target': r['target'],
                                  'rel': _enum(r.get('rel'), _RELS, 'relates'),
                                  'unit': unit})

        # checkpoint: persist after EVERY unit (each one cost a Claude call),
        # so an interruption keeps completed work. Entities of touched units
        # not yet re-extracted ride along unchanged, and provenance advances
        # only for processed units so the rest re-extract on the next run.
        done_units.append(unit)
        for f in fs:
            rel = _rel(root, f)
            if rel in cur_hashes:
                done_hashes[rel] = cur_hashes[rel]
        if i < n - 1:                        # last unit → the full save below
            snap = dict(mem)
            snap['entities'] = kept + list(prev_touched.values())
            snap['relations'] = relations
            snap['summaries'] = summaries
            snap['provenance'] = {**prov, **done_hashes}
            snap['generated_at'] = _iso()
            save_scan(project_path, proj_folder, snap)
        _report_progress(f"memory {i + 1}/{n}", project_path)
        from .gui_api import JobCancelled, _JOBCTX
        _job = getattr(_JOBCTX, 'job', None)
        if _job and _job.get('cancel_event', threading.Event()).is_set():
            raise JobCancelled

    # Entities of touched units that were never reached — an empty corpus or a
    # failed call — ride along unchanged. The checkpoint at the top of the loop
    # already did this; the final write did not, so anything skipped on the LAST
    # pass was silently dropped.
    kept = kept + list(prev_touched.values())

    module_edges, unit_rank = _module_graph(project_path, proj_folder, units)
    for e in kept:
        e['rank'] = unit_rank.get((e.get('repo'), e.get('module')), 0)

    # Provenance advances ONLY for units actually extracted, exactly as the
    # per-unit checkpoint does. Writing every hash here is what let a truncated
    # or failed run mark unprocessed units current: the hash gate then said
    # "unchanged" forever and the stale facts were never revisited.
    new_prov = {rel: v for rel, v in prov.items() if rel in cur_hashes}
    new_prov.update(done_hashes)

    mem.update({'entities': kept, 'relations': relations, 'summaries': summaries,
                'provenance': new_prov,
                'module_edges': module_edges,
                'last_extracted': len(done_units),
                'last_cost_usd': round(spent, 4),
                'pending_units': skipped_units + failed_units,
                # A unit that FAILED and a unit that was capped are not the same
                # thing, and fusing them into one number is why six rate-limited
                # calls an hour read as a calm "queued — the next cycle takes
                # them". Both terms are kept so the difference can be said out
                # loud, along with what the failure actually was.
                'last_failed': failed_units,
                'last_skipped': skipped_units,
                'last_error': last_error if failed_units else '',
                'repo_summaries': _rollup_summaries(units, summaries, unit_rank),
                'generated_at': _iso()})
    # Reinforcement counts recorded by the per-prompt recall hook. Folded in
    # HERE, before consolidation reads `hits` to decide what to evict, and at
    # no extra cost — this function is already rewriting the graph.
    try:
        from .recall import fold_hits
        fold_hits(project_path, proj_folder, mem, defer=True)
    except Exception:
        _c.log.exception('memory: folding recall hits failed')
    _consolidate(mem)
    # This run paid for one Claude call per unit. Losing it quietly is the one
    # outcome worse than not running at all, and save_memory's False return had
    # no reader anywhere.
    if not save_scan(project_path, proj_folder, mem):
        raise OSError('memory: could not write graph.json to either location')
    from .recall import drop_folds
    drop_folds(project_path, proj_folder, mem)
    sync_to_claudemd(project_path, proj_folder, mem)
    try:
        from .memrules import sync_rules
        sync_rules(project_path, proj_folder, mem)
    except Exception:
        _c.log.exception('memory: rules sync failed')
    _stamp_fresh(project_path, proj_folder)
    return mem


#: the enums GRAPH_SCHEMA already declares. `_claude_json` falls back to
#: `_parse_json(raw)` when the CLI returns no structured output — a documented,
#: load-bearing path for an older binary — and that path validates nothing, so
#: `type` and `rel` accepted whatever the model wrote. Clamping costs two `in`
#: tests and guarantees the digest's type grouping and the graph renderer's
#: filters never see a value they have no case for.
_TYPES = frozenset(GRAPH_SCHEMA['properties']['entities']['items']
                   ['properties']['type']['enum'])
_RELS = frozenset(GRAPH_SCHEMA['properties']['relations']['items']
                  ['properties']['rel']['enum'])


def _enum(v, allowed, default):
    v = (v or '').strip()
    return v if v in allowed else default


def _age_days(iso):
    """Days since an ISO stamp (UTC, as `_iso()` writes it), or None when it cannot be read."""
    if not iso:
        return None
    try:
        t = time.strptime(str(iso)[:19], '%Y-%m-%dT%H:%M:%S')
    except (ValueError, TypeError):
        return None
    return max(0.0, (time.time() - calendar.timegm(t)) / 86400.0)


def forget_pass(project_path, proj_folder=None):
    with scan_guard(project_path):
        return _forget_locked(project_path, proj_folder)


def _forget_locked(project_path, proj_folder=None):
    """Expire, supersede and flag — the three forgetting operations, on a
    project that did NOT change. Returns a small report.

    This spends no tokens and makes no Claude call, which is what lets it run
    on every scheduler pass for every opted-in project. That is the whole
    point: everything else that expires anything hangs off a refresh, so a
    settled project never forgot anything — and a settled project is precisely
    where facts go stale.

    It does not evict on staleness. `stale` feeds a counter and the Memory tab;
    letting a heuristic quietly reshape what recall returns is how a memory
    system starts lying confidently.
    """
    from . import worklog
    out = {'episodes': 0, 'lessons': 0, 'invalid': 0, 'stale': 0}
    try:
        out['episodes'] = worklog.apply_ttl(project_path)
    except Exception:
        pass
    mem = load_memory(project_path, proj_folder)
    if not mem.get('entities'):
        return out
    before = len(mem['entities'])
    from . import lessons as _lessons
    try:
        out['lessons'] = _lessons.apply_decay(mem) or 0
    except Exception:
        pass
    kept, dropped, stale, flipped = [], 0, 0, 0
    for e in mem.get('entities', []):
        if not e.get('valid', True) and e.get('type') != 'lesson':
            age = _age_days(e.get('invalidated_at'))
            if age is not None and age > _INVALID_TTL_DAYS:
                dropped += 1
                continue
        elif e.get('type') != 'lesson':
            age = _age_days(e.get('confirmed_at') or e.get('created_at'))
            if age is not None and age > _STALE_DAYS:
                flipped += not e.get('stale')
                e['stale'] = True
                stale += 1
            else:
                flipped += e.pop('stale', None) is not None
        kept.append(e)
    mem['entities'] = kept
    mem['stale_count'] = stale
    out['invalid'] = dropped
    out['stale'] = stale
    if dropped or out['lessons'] or before != len(kept) or flipped:
        save_memory(project_path, proj_folder, mem)
    return out


def _overlap(a, b):
    """Jaccard over the two summaries' tokens.

    `lessons._jaccard` is the same function and already delegates to
    `_tokens` here; importing it back would be a cycle, and it is two lines.
    """
    ta, tb = _tokens(a), _tokens(b)
    return len(ta & tb) / len(ta | tb) if ta | tb else 0.0


def _consolidate(mem):
    """Keep the graph bounded and accurate as the project grows — so memory
    cost stays flat (or shrinks) instead of ballooning with the codebase:
      1. merge duplicate entities (same normalized name) across modules;
      2. cap total non-lesson entities by importance (rank), evicting the least
         connected. Lessons are never touched here (they have their own decay).
    """
    from .config import load_settings
    cap = load_settings().get('memory_max_entities', 500) or 500
    ents = [e for e in mem.get('entities', []) if isinstance(e, dict)]
    lessons = [e for e in ents if e.get('type') == 'lesson']
    # invalidated facts: kept as temporal history but bounded + never injected
    invalid = [e for e in ents if e.get('type') != 'lesson' and not e.get('valid', True)]
    invalid.sort(key=lambda e: e.get('invalidated_at', ''), reverse=True)
    invalid = invalid[:_INVALID_CAP]
    reg = [e for e in ents if e.get('type') != 'lesson' and e.get('valid', True)]

    # 1. cross-module merge by normalized name, WITHIN one repo.
    #
    #    The key was the name alone, and a workspace holds several repos that
    #    each legitimately contain a `Claude Code`, a `memory system`, an
    #    `archeus`. Measured on this project: six entities were merged across
    #    unrelated repos, and because the merge SUMS `rank`, each of those
    #    outranked every true fact in recall. That is a retrieval defect, not a
    #    tidiness one — the wrong facts were being injected.
    #
    #    Scoping by repo rather than by module is deliberate: two modules of one
    #    repo describing the same thing IS the duplicate this merge exists for.
    merged = {}
    conflicts = []
    unnamed = []
    for e in reg:
        raw = (e.get('name') or '').strip().lower()
        if not raw:
            unnamed.append(e)
            continue
        # `+` and `#` survive the key: C, C++ and C# are three languages, and
        # punctuation-only names (`!!!`) fall back to their raw form, not to ''.
        name = re.sub(r'[^\w+#]+', '', raw) or raw
        key = (e.get('repo') or '', name)
        cur = merged.get(key)
        if cur is None:
            e = dict(e)
            e['modules'] = [m for m in [f"{e.get('repo')}/{e.get('module')}"] if m]
            merged[key] = e
            continue
        cur['rank'] = _number(cur.get('rank')) + _number(e.get('rank'))
        cur['source_files'] = sorted(set((cur.get('source_files') or [])
                                         + (e.get('source_files') or [])))[:6]
        u = f"{e.get('repo')}/{e.get('module')}"
        if u not in cur['modules']:
            cur['modules'].append(u)
        # FLAG rather than discard when the two descriptions do not agree.
        # archeus does not contradict, it silently overwrites — and it resolved
        # by string LENGTH. Where the evidence is temporal it already
        # auto-supersedes (a fact a re-read unit did not re-emit is invalidated)
        # and that ordering is real; here there is no "newer" to prefer, because
        # both were emitted by the same cycle and `created_at` is the FIRST
        # sighting. So: auto-supersede where the evidence is temporal, flag
        # where it is not.
        a, b = cur.get('summary', ''), e.get('summary', '')
        if a and b and a != b and _overlap(a, b) < 0.3:
            cur['conflict'] = {'summary': b, 'module': u}
            conflicts.append(cur.get('name'))
        if len(b) > len(a):
            cur['summary'] = e['summary']            # keep the richer summary
        if e.get('status') == 'pinned':
            cur['status'] = 'pinned'                 # a pin survives the merge
    reg = list(merged.values()) + unnamed
    mem['conflicts'] = sorted(set(conflicts))

    # 2. importance cap — score = dependency rank + access reinforcement (hits).
    #    Useful, frequently-recalled knowledge stays; dead knowledge is evicted.
    #    Pinned entities are held out of the cap entirely: if you pinned more
    #    than the cap allows, the pins win and the cap gives way, not the
    #    reverse. Nothing a user explicitly protected is dropped to satisfy it.
    #    Pinning reached lessons only before this, so the cap could silently
    #    drop the very fact you had marked as the one that matters.
    pinned = [e for e in reg if e.get('status') == 'pinned']
    reg = [e for e in reg if e.get('status') != 'pinned']
    room = max(0, cap - len(pinned))
    evicted = []
    if len(reg) > room:
        reg.sort(key=lambda e: (_number(e.get('rank')) + _number(e.get('hits')) * 2,
                                len(e.get('summary', ''))), reverse=True)
        evicted = [e.get('name', '') for e in reg[room:]]
        reg = reg[:room]

    reg = pinned + reg
    mem['entities'] = reg + lessons + invalid
    kept_names = {e.get('name') for e in reg}
    mem['relations'] = [r for r in mem.get('relations', [])
                        if r.get('source') in kept_names and r.get('target') in kept_names]
    _add_unlinked_mentions(mem, reg)
    mem['evicted_entities'] = len(evicted)
    # names, not just a count: "12 entities evicted" is not something a user can
    # check, and checking is the whole point of telling them
    mem['evicted_names'] = evicted[:50]
    return mem


def _add_unlinked_mentions(mem, reg, cap=120):
    """Obsidian-style: if entity A's name appears in entity B's summary but no
    relation links them, add a weak 'mentions' edge. Enriches recall's graph
    expansion at zero Claude cost. Bounded + deduped against existing edges."""
    existing = {(r.get('source'), r.get('target')) for r in mem.get('relations', [])}
    existing |= {(t, s) for s, t in existing}
    names = [e.get('name') for e in reg if e.get('name')]
    lower = [(n, n.lower()) for n in names if len(n) >= 4]
    added = 0
    for e in reg:
        summ = (e.get('summary') or '').lower()
        if not summ:
            continue
        src = e.get('name')
        for n, nl in lower:
            if n == src or (src, n) in existing:
                continue
            if re.search(r'\b' + re.escape(nl) + r'\b', summ):
                mem['relations'].append({'source': src, 'target': n,
                                         'rel': 'mentions',
                                         'unit': f"{e.get('repo')}/{e.get('module')}"})
                existing.add((src, n))
                existing.add((n, src))
                added += 1
                if added >= cap:
                    return


def _rollup_summaries(units, summaries, unit_rank, per_repo=3):
    """GraphRAG-style community rollup: one summary per repo built LOCALLY from
    its top module summaries (by dep rank) — no extra Claude call. Gives the
    digest an accurate repo one-liner and cheap global-question context that
    stays flat as the project grows."""
    by_repo = {}
    for repo, module, _fs in units:
        by_repo.setdefault(repo, []).append(module)
    out = {}
    for repo, mods in by_repo.items():
        mods.sort(key=lambda m: unit_rank.get((repo, m), 0), reverse=True)
        parts = []
        for m in mods[:per_repo]:
            s = (summaries.get(f"{repo}/{m}", '') or '').strip().rstrip('.')
            if s:
                parts.append(s)
        if parts:
            roll = '; '.join(parts)
            out[repo] = (roll[:220] + '…') if len(roll) > 220 else roll
    return out


def _module_graph(project_path, proj_folder, units):
    """Aggregate connections' file→file dep edges to unit→unit edges + a
    dep-degree rank per unit. Real cross-module structure the LLM extraction
    can't see (its relations are per-unit only). Best-effort."""
    try:
        from . import connections
        g = connections.build_hierarchy(project_path, proj_folder)   # cached
    except Exception:
        return [], {}
    unit_of = {}
    for repo, module, fs in units:
        root = os.path.abspath(project_path)
        for f in fs:
            unit_of[_rel(root, f)] = (repo, module)
    agg, rank = {}, {}
    for e in g.get('dep_edges', []):
        s = unit_of.get(str(e.get('source', ''))[5:])   # strip 'file:'
        t = unit_of.get(str(e.get('target', ''))[5:])
        w = e.get('weight', 1)
        if s:
            rank[s] = rank.get(s, 0) + w
        if t:
            rank[t] = rank.get(t, 0) + w
        if s and t and s != t:
            agg[(s, t)] = agg.get((s, t), 0) + w
    edges = [{'source': f"{s[0]}/{s[1]}", 'target': f"{t[0]}/{t[1]}", 'weight': w}
             for (s, t), w in sorted(agg.items(), key=lambda kv: kv[1], reverse=True)]
    return edges, rank


def auto_cycle(project_path, proj_folder, project_name, auto_cap=6):
    """EVERYTHING memory-related, in one pass. The auto path's single entry point.

    Auto-memory used to refresh the semantic graph and nothing else, so on a
    project with it enabled the graph stayed current while lessons silently
    stopped accruing — `lessons.scan_sessions` was reachable only from the
    manual GUI job and the TUI review screen:

        "se abilitato auto memory, tutte le cose riguardanti memoria devono
         essere aggiornate automaticamente"

    Order matters. The graph refresh writes the CLAUDE.md digest, and that digest
    COUNTS LESSONS — so mining lessons afterwards leaves the block stale by
    exactly the number just learned. Hence the re-sync at the end, and only when
    something actually changed.

    What this must never do is touch anything a person wrote. Every write below
    goes through a namespaced writer:
      · claude_md.write_memory_block  — replaces only the region between the
        ARCHEUS:MEMORY sentinels, leaving prose, AUTOGEN and SESSIONS intact
      · memrules.sync_rules           — owns `archeus-mem-*.md` and nothing
        else in .claude/rules/
      · lessons.apply_decay           — never evicts a pinned lesson
    tests/test_memauto.py holds that line byte-for-byte.

    Returns a dict describing what it did — the caller stamps it for the UI.
    """
    from .config import load_settings
    st = load_settings()
    out = {'graph': False, 'lessons': 0, 'scanned': 0, 'pending': 0}

    mem = refresh_memory(project_path, proj_folder, project_name, auto_cap=auto_cap)
    # "how many units did this cycle actually re-extract" — not "was everything
    # done". A capped cycle now makes partial progress, and reporting that as a
    # no-op is what let the UI claim nothing happened after paying for calls.
    out['graph'] = int(mem.get('last_extracted') or 0) > 0
    out['extracted'] = int(mem.get('last_extracted') or 0)
    out['pending'] = int(mem.get('pending_units') or 0)
    # A failed cycle and a capped one both left `pending` set, and every
    # consumer worded it as "the next cycle takes them" — so a rate-limited
    # account produced six dead calls an hour, forever, reported as progress.
    out['failed'] = int(mem.get('last_failed') or 0)
    out['skipped'] = int(mem.get('last_skipped') or 0)
    out['error'] = mem.get('last_error') or ''

    # 'off' is a real answer and is honoured; 'prompt' still mines here, because
    # the prompt is about REVIEWING lessons, not about whether to notice them.
    # merge_lessons applies memory_lessons_autoapprove, so a low-confidence
    # lesson still lands as pending and waits for a human.
    resync = False
    if st.get('memory_lessons', 'prompt') != 'off':
        try:
            from . import lessons as _lessons
            mem = load_memory(project_path, proj_folder)
            sids = _lessons.pending_sids(proj_folder, mem)
            if sids:
                resync = True  # scan_sessions saves per session, so a raise can follow a save
                added, scanned = _lessons.scan_sessions(project_path, proj_folder, sids)
                out['lessons'], out['scanned'] = added, scanned
                resync = bool(added)
        except Exception:
            _c.log.exception('memory: auto lesson scan failed')

    if resync:
        # the digest counts lessons, so it is now short by exactly `added`
        try:
            mem = load_memory(project_path, proj_folder)
            sync_to_claudemd(project_path, proj_folder, mem)
            from .memrules import sync_rules
            sync_rules(project_path, proj_folder, mem)
        except Exception:
            _c.log.exception('memory: post-lesson sync failed')

    try:
        mem = load_memory(project_path, proj_folder)
        mem['auto_updated'] = _iso()
        mem['auto_last'] = out
        save_memory(project_path, proj_folder, mem)
    except Exception:
        pass
    return out


def start_background_refresh(project_path, proj_folder, project_name, auto_cap=6):
    """Refresh memory in a daemon thread so the TUI stays responsive — the user
    works while memory updates. No-op if memory doesn't exist yet, if a refresh
    for this project is already running, or if disabled. Returns the thread or
    None."""
    root = os.path.abspath(project_path or '')
    if not root:
        return None
    if scan_lock_status(project_path) is not None:
        return None                          # a detached worker is already on it
    with _bg_lock:
        if root in _bg_active:
            return None
        if not load_memory(project_path, proj_folder).get('entities'):
            return None                      # nothing to incrementally refresh yet
        _bg_active.add(root)

    def _work():
        _tls.silent = True                   # headless Claude calls, no TUI
        try:
            refresh_memory(project_path, proj_folder, project_name, auto_cap=auto_cap)
        except Exception:
            _c.log.exception('memory: background refresh failed')
        finally:
            with _bg_lock:
                _bg_active.discard(root)

    t = threading.Thread(target=_work, daemon=True)
    try:
        t.start()
    except Exception:
        # the release lives in _work, so a thread that never started has to be
        # unbooked here or this project is 'already refreshing' for the rest of
        # the process's life.
        with _bg_lock:
            _bg_active.discard(root)
        _c.log.exception('memory: background refresh could not start for %s', root)
        return None
    return t


def _iso():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# ── digest → CLAUDE.md ───────────────────────────────────────

def tokens_estimate(text):
    return max(1, len(text or '') // 4)


def _clip(s, n):
    """First `n` chars, cut at a word boundary. A rollup summary can run to 240
    characters — 60 of a 250-token budget on one sentence, which is why the
    module links and the reinforced facts never used to fit."""
    s = ' '.join(_clean(s).split())
    if len(s) <= n:
        return s
    cut = s[:n]
    return cut[:cut.rfind(' ')].rstrip(' ,;:—-') + '…' if ' ' in cut else cut + '…'


def _number(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def _text(v):
    return v.strip() if isinstance(v, str) else ''


def _short_unit(u):
    """'Claude/claude_sessions/web' → 'claude_sessions/web' — the repo prefix is
    the same on every edge, so it is pure repetition inside a token budget."""
    u = _clean(u)
    return u.split('/', 1)[-1] or u


def build_digest_micro(mem, max_tokens=250):
    """Tiny always-loaded memory INDEX (repo one-liners + module names + recall
    pointer). Detail lives in path-scoped rules and `archeus recall` — this
    replaces the old full entity dump (~430 tok) with ≤250 tok."""
    ents = mem.get('entities', [])
    summaries = mem.get('summaries', {})
    if not ents and not summaries:
        return "_(no semantic memory yet — press m in the project menu to build it)_"

    rollups = mem.get('repo_summaries', {})
    by_repo = {}
    for e in ents:
        if e.get('type') == 'lesson' or not e.get('valid', True):
            continue
        repo, mod = e.get('repo', '?'), e.get('module', '(root)')
        if not (isinstance(repo, str) and isinstance(mod, str)):
            continue
        by_repo.setdefault(repo, {}).setdefault(mod, []).append(e)
    repos = sorted(by_repo, key=lambda r: sum(len(v) for v in by_repo[r].values()), reverse=True)

    out = []
    for repo in repos:
        mods = by_repo[repo]
        # repo one-liner = rollup summary (summary-of-modules), else largest module
        summ = _text(rollups.get(repo))
        if not summ:
            biggest = max(mods, key=lambda m: len(mods[m]))
            summ = _text(summaries.get(f"{repo}/{biggest}"))
        out.append(f"- **{repo}**" + (f" — {_clip(summ, 150)}" if summ else ''))
        names = sorted(mods, key=lambda m: len(mods[m]), reverse=True)
        shown = names[:6]
        line = "  modules: " + ', '.join(shown)
        if len(names) > 6:
            line += f" (+{len(names) - 6})"
        out.append(line)
    lessons = [e for e in ents if e.get('type') == 'lesson'
               and e.get('status') in ('approved', 'pinned')]
    # The budget is 250 tokens and this block was spending 117 of it on a module
    # LISTING — names with no content, which tells a session nothing it could
    # not get from `ls`. The graph's value is the facts it holds, so the rest of
    # the budget goes to the highest-signal ones: pinned first, then confident,
    # then most-reinforced.
    if lessons:
        out.append(f"- lessons: {len(lessons)} learned"
                   + (f", {sum(1 for e in lessons if e.get('status') == 'pinned')} pinned"
                      if any(e.get('status') == 'pinned' for e in lessons) else ''))
        for e in sorted(lessons, key=lambda e: (e.get('status') != 'pinned',
                                                -_number(e.get('confidence')),
                                                -_number(e.get('hits'))))[:3]:
            s = _clip(e.get('summary'), 95)
            out.append(f"  · {e.get('name', '')}" + (f" — {s}" if s else ''))
    # How the modules actually depend on each other. `module_edges` is derived
    # from real imports by the architecture graph and was going into the graph
    # file and no further — yet "which module leans on which" is exactly the
    # orientation a session lacks on its first turn, and it is one line.
    edges = sorted((e for e in (mem.get('module_edges') or [])
                    if isinstance(e, dict) and _number(e.get('weight'))
                    and isinstance(e.get('source'), str) and isinstance(e.get('target'), str)),
                   key=lambda e: -e['weight'])[:3]
    if edges:
        out.append("- depends: " + ', '.join(
            f"{_short_unit(e['source'])} → {_short_unit(e['target'])}" for e in edges))
    top = sorted((e for e in ents
                  if e.get('type') != 'lesson' and e.get('valid', True) and e.get('hits')),
                 key=lambda e: -_number(e.get('hits')))[:5]
    if top:
        out.append("- most used: " + ', '.join(
            f"{e.get('name', '')} ({e.get('module', '')})" for e in top))
    out.append('Detail on demand: run `archeus recall "<topic>"` (Bash) for the '
               'task-relevant subgraph of this project\'s memory.')
    out = [_clean(line) for line in out]
    text = '\n'.join(out)
    # trim from the end (reinforced facts, then links, then lesson detail, then
    # repo lines), never the pointer
    while tokens_estimate(text) > max_tokens and len(out) > 1:
        out.pop(-2)
        text = '\n'.join(out)
    return text


def build_digest(mem, per_module=10):
    """Project memory map for CLAUDE.md — structured by repo → module, covering
    every analyzed area (not a single global top-N slice)."""
    ents = mem.get('entities', [])
    summaries = mem.get('summaries', {})
    if not ents and not summaries:
        return "_(no semantic memory yet — open the project, press n → m to build it)_"

    # group entities by repo → module (valid facts only)
    by_repo = {}
    for e in ents:
        if e.get('type') != 'lesson' and not e.get('valid', True):
            continue
        by_repo.setdefault(e.get('repo', '?'), {}).setdefault(e.get('module', '(root)'), []).append(e)
    # repos ordered by total entity count (most significant first)
    repos = sorted(by_repo, key=lambda r: sum(len(v) for v in by_repo[r].values()), reverse=True)

    out = []
    for repo in repos:
        out.append(f"### {repo}")
        mods = by_repo[repo]
        for module in sorted(mods, key=lambda m: len(mods[m]), reverse=True):
            unit = f"{repo}/{module}"
            head = f"**{module}**"
            summ = summaries.get(unit, '').strip()
            out.append(head + (f" — {summ}" if summ else ''))
            for e in mods[module][:per_module]:
                s = e.get('summary', '').strip()
                out.append(f"- {e['name']}" + (f" — {s}" if s else ''))
            if len(mods[module]) > per_module:
                out.append(f"- …(+{len(mods[module]) - per_module} more)")
        out.append('')
    return '\n'.join(_clean(line) for line in out).strip()


def sync_to_claudemd(project_path, proj_folder, mem):
    """Write the memory digest into CLAUDE.md (sentinel block) if enabled."""
    from .config import load_settings
    if not load_settings().get('memory_to_claudemd', True):
        return
    try:
        from .claude_md import write_memory_block
        from . import diffview
        from archeus.core.redact import redact
        ok, old, new = write_memory_block(project_path, redact(build_digest_micro(mem)))
        if ok and old != new:
            diffview.record(project_path, proj_folder, 'claude_md', old, new)
    except Exception:
        _c.log.exception('memory: claude.md sync failed')


# ── ask (search / GRAPH_COMPLETION analogue) ─────────────────

def _tokens(s):
    import re
    return set(re.findall(r'[a-z0-9]+', (s or '').lower()))


def ask_memory(project_path, proj_folder, question):
    mem = load_memory(project_path, proj_folder)
    if not mem.get('entities'):
        return "No project memory yet — build it first (press 'm' in the connections screen)."
    from . import recall
    r = recall.retrieve(project_path, proj_folder, question, budget_tokens=1800)
    ctx = r['text'] if not r['empty'] else recall.render_context(
        [(1.0, e) for e in mem['entities'][:12]], mem, 1800)[0]
    return _answer(ctx, question, os.path.abspath(project_path)) or "(no answer)"
