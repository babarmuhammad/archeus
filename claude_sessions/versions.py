"""What version of Claude Code — or a plugin, or archeus itself — is
installed, what has been released, and updating it.

Five things worth knowing before changing this:

- **archeus's own update runs beside archeus, not inside it.** pip rewrites the
  console script (`Scripts/archeus.exe`) on every upgrade and Windows holds that
  file open while it is the running image, so an in-process install dies — and
  measurably worse than "dies": pip uninstalls the old package FIRST and then
  fails on the script, leaving nothing installed at all. `update_self()`
  therefore hands the install to a detached, windowless worker, which moves a
  locked script aside (a running image can be renamed, just not overwritten)
  and puts it back if the install fails. *Update now* installs immediately,
  with archeus still open; *install on quit* is the same worker told to wait for
  this PID first.

- **Nothing in that chain may run on `pythonw`.** The desktop shell does, so
  `sys.executable` is `pythonw.exe`, and a pythonw child writing to an inherited
  file handle gets `sys.stdout = None`: pip exits 1 having printed nothing, not
  even its traceback. Every spawn here goes through `proc.python_exe()`.

- **There is no official version-list endpoint.** The docs advertise
  `downloads.claude.ai/claude-code-releases/{latest,stable}/manifest.json`;
  both answer 404 today. The npm registry metadata for
  `@anthropic-ai/claude-code` is the only machine-readable list, and it carries
  the same `stable`/`latest` dist-tags Claude Code's own updater follows — so it
  is the source here, and a network failure is reported as a fact rather than
  guessed around.

- **A specific version can be pinned for Claude Code, not for a plugin.**
  `claude install <stable|latest|X.Y.Z>` takes a target; `claude plugin update`
  takes none, because the marketplace entry decides what "latest" is. The UI
  says so instead of offering a box that cannot work.

- **`claude plugin list --json` returns a bare ARRAY on 2.1.241**, not the
  `{"plugins":[…]}` object the docs describe — the same docs-versus-disk split
  already recorded for agent teams. Both shapes are accepted, disk first.

- **Reads never touch the network unless asked.** `released()` serves an hourly
  disk cache, so opening the screen costs nothing; `refresh=True` is what the
  user's explicit "check now" does.
"""

import json
import os
import re
import shutil
import sys
import threading
import time

from . import config as _c
from . import jsonstore
from . import plugins
from . import proc

#: `update_plugin` and `update_marketplaces` are NOT here: they are plugin
#: mutations and live in `plugins.py` beside the other four, behind the one CLI
#: seam that knows which binary and which verb this home takes. What stays is
#: the READ half — `plugin_rows` compares, it does not write.
__all__ = ['installed_version', 'install_mode', 'local_versions', 'released',
           'status', 'cached_status', 'update_claude', 'plugin_rows', 'updates_menu',
           'self_installed', 'self_install_mode', 'self_released',
           'self_status', 'update_self', 'download_update', 'update_notice', 'console_scripts',
           'start_background_check', 'update_on_quit', 'restore_orphans']

#: npm metadata for the published package. The `abbreviated` accept header keeps
#: this ~100KB instead of ~15MB: the full document carries every version's
#: complete manifest, and all we read is the version keys and the dist-tags.
NPM_URL = 'https://registry.npmjs.org/@anthropic-ai/claude-code'
NPM_ACCEPT = 'application/vnd.npm.install-v1+json'
CACHE_TTL = 3600
_TIMEOUT = 20
#: a plain read after a failed fetch answers from the cache for this long. An
#: offline registry otherwise costs the full _TIMEOUT on every page read.
#: ponytail: one back-off for both feeds, no retry schedule; refresh=True bypasses it.
FAIL_BACKOFF = 300

#: archeus publishes to PyPI from every v* tag (.github/workflows/release.yml),
#: so PyPI is both the release record AND the thing an update installs from —
#: unlike Claude Code, whose npm metadata is a stand-in for a missing endpoint.
SELF_PKG = 'archeus'
PYPI_URL = 'https://pypi.org/pypi/%s/json' % SELF_PKG
#: a day, not an hour: archeus releases are not hourly, and this check runs
#: unattended on a background thread rather than when a screen is opened.
SELF_TTL = 86400


def _cache_path():
    return os.path.join(_c.config_dir, 'archeus-versions.json')


def _update_log_path():
    """Where the detached upgrade worker writes. It has no console, so this
    file is the only record of a failed install."""
    return os.path.join(_c.config_dir, 'archeus-update.log')


def _self_cache_path():
    """A separate file from _cache_path(), deliberately: released() writes its
    whole document, so sharing one file would mean one fetch erasing the
    other's answer."""
    return os.path.join(_c.config_dir, 'archeus-self.json')


def _read_cache(path):
    """The cache document. A 'fetched' that is not a number reads as 0, which is
    already expired, so a hand-edited timestamp refetches instead of raising."""
    c = jsonstore.load(path, {})
    if not isinstance(c.get('fetched'), (int, float)):
        c['fetched'] = 0
    return c


_PRE_RANK = {'alpha': 0, 'beta': 1, 'rc': 2}


def _part(p):
    # no int() on an unbounded digit run: a registry string can carry one, and
    # newer interpreters refuse a conversion of more than 4300 digits
    return int(p) if len(p) <= 18 else 10 ** 18


def _ver_key(v):
    core, *pre = re.split(r'-', v, maxsplit=1)
    base = tuple(_part(p) for p in re.findall(r'\d+', core)[:4]) or (0,)
    if not pre:
        return base
    # a flat tuple cannot sort a pre-release below its release (a longer tuple
    # is always greater), so its last release part steps down by half instead.
    # The tag name ranks alpha < beta < rc before the numbers that follow it.
    tag = re.match(r'[a-z]*', pre[0].lower()).group()
    return (base[:-1] + (base[-1] - 0.5,) + (_PRE_RANK.get(tag, -1),)
            + tuple(_part(p) for p in re.findall(r'\d+', pre[0])))


#: (exe, mtime_ns), version. The updates menu asks on every redraw, and spawning
#: `claude --version` each time is slow; an update rewrites the binary, so its mtime
#: changes and the entry is never stale.
_installed = None


def installed_version():
    """'2.1.241', or '' when claude.exe is missing or does not answer."""
    global _installed
    exe = _c.get_claude_exe()
    if not exe:
        return ''
    try:
        key = (exe, os.stat(exe).st_mtime_ns)
    except OSError:
        key = None
    if key and _installed and _installed[0] == key:
        return _installed[1]
    r = proc.run([exe, '--version'], timeout=60)
    m = re.search(r'\d+\.\d+\.\d+[\w.+-]*', (getattr(r, 'stdout', '') or ''))
    ver = m.group(0) if m else ''
    if key and ver:
        _installed = (key, ver)
    return ver


def install_mode():
    """'native' | 'npm' | 'other' | '' — which installer owns the binary.

    It decides what an update even means: the native build updates itself and
    accepts a version target, while an npm install has to be updated through
    npm and ignores `claude install`.
    """
    exe = _c.get_claude_exe()
    if not exe:
        return ''
    low = os.path.normcase(exe)
    if os.path.isdir(os.path.expanduser('~/.local/share/claude/versions')) \
            and os.path.normcase(os.path.expanduser('~/.local/bin')) in low:
        return 'native'
    if 'npm' in low or 'node_modules' in low:
        return 'npm'
    return 'other'


def local_versions():
    """Native builds already on disk, newest first — what a rollback can reach
    without a download."""
    d = os.path.expanduser('~/.local/share/claude/versions')
    try:
        vs = [e for e in os.listdir(d) if re.match(r'^\d+\.\d+\.\d+', e)]
    except OSError:
        return []
    return sorted(vs, key=_ver_key, reverse=True)


def _backing_off(cached):
    t = cached.get('failed')
    return isinstance(t, (int, float)) and 0 <= time.time() - t < FAIL_BACKOFF


def _remember_failure(path, cached, err):
    keep = dict(cached)
    keep.setdefault('versions', [])
    keep.update(failed=time.time(), error=err[:200])
    jsonstore.save(path, keep)
    return keep


def released(refresh=False):
    """{'latest','stable','versions'(newest first),'fetched','error'}.

    Served from an hourly disk cache; `refresh=True` forces the fetch. A failed
    fetch keeps the cached list and reports the error next to it, because a
    stale answer with a note beats an empty screen. Plain reads do not retry a
    failed fetch for FAIL_BACKOFF seconds.
    """
    cached = _read_cache(_cache_path())
    fresh = (cached.get('versions')
             and 0 <= time.time() - cached['fetched'] < CACHE_TTL)
    if fresh and not refresh:
        return dict(cached, error='')
    if not refresh and _backing_off(cached):
        return dict(cached, error=cached.get('error', ''))
    # imported HERE, not at module level: urllib pulls ssl and http.client, and
    # this module is on the path of `archeus --version` and of the version
    # banner — neither of which fetches anything.
    import http.client, urllib.error, urllib.request
    from . import netsafe
    netsafe.install()
    try:
        req = urllib.request.Request(NPM_URL, headers={'Accept': NPM_ACCEPT})
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            doc = json.loads(resp.read().decode('utf-8', 'ignore'))
        if not isinstance(doc, dict):
            raise ValueError('registry reply is not a JSON object')
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        keep = _remember_failure(_cache_path(), cached, str(e))
        return dict(keep, error=str(e)[:200])
    tags = doc.get('dist-tags')
    tags = tags if isinstance(tags, dict) else {}
    versions_doc = doc.get('versions')
    versions_doc = versions_doc if isinstance(versions_doc, dict) else {}
    vs = sorted(versions_doc, key=_ver_key, reverse=True)
    out = {'latest': str(tags.get('latest') or ''),
           'stable': str(tags.get('stable') or ''),
           'versions': vs[:60], 'fetched': time.time()}
    jsonstore.save(_cache_path(), out)
    return dict(out, error='')


def _channel():
    from . import hooks
    return str((hooks._load().get('autoUpdatesChannel') or '')) or 'latest'


def status(refresh=False):
    """The whole answer to "am I current?" in one dict — the payload both the
    TUI screen and the GUI page render."""
    cur = installed_version()
    rel = released(refresh=refresh)
    vs = rel.get('versions') or []
    behind = vs.index(cur) if cur in vs else -1
    target = rel.get(_channel()) or rel.get('latest') or ''
    return {'installed': cur, 'mode': install_mode(), 'channel': _channel(),
            'latest': rel.get('latest', ''), 'stable': rel.get('stable', ''),
            'behind': behind, 'current': bool(cur and target and cur == target),
            'target': target, 'versions': vs, 'local': local_versions(),
            'error': rel.get('error', ''),
            'fetched': rel.get('fetched', 0)}


def cached_status():
    """The Claude card's installed and latest versions from the disk cache
    only: never fetches, so a GUI request thread cannot wait on npm."""
    return {'installed': installed_version(),
            'latest': _read_cache(_cache_path()).get('latest', '')}


def update_claude(target=''):
    """(ok, message). No target updates to the configured channel's latest; a
    target pins that exact version (or the literal 'stable'/'latest').

    An npm install is reported rather than attempted: `claude install` writes
    the native build, which would leave two Claude Codes on the machine and the
    npm one still first on PATH.
    """
    mode = install_mode()
    if mode == 'npm':
        return False, ('installed through npm — update it with '
                       '`npm install -g @anthropic-ai/claude-code@%s`'
                       % (target or 'latest'))
    target = (target or '').strip()
    if target and not re.match(r'^(stable|latest|\d+\.\d+\.\d+[\w.+-]*)$', target):
        return False, 'not a version: %s' % target[:40]
    args = ['install', target] if target else ['update']
    # a download plus a binary swap; the 120s default is not enough.
    # `_run` and not `_cli`: this is not a plugin operation and has no verb in
    # the table — it is Claude Code updating its own binary, and `cfgdir=None`
    # resolves to Claude Code, which is the only harness this function is about.
    return plugins._run(args, timeout=900)


# ── archeus itself ─────────────────────────────────────────

def _source_version():
    """The version out of the checkout's pyproject.toml, for an archeus that is
    not an installed distribution at all (`python claude-sessions.py`).

    Parsed with a regex rather than tomllib: requires-python is >=3.10 and
    tomllib landed in 3.11.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(root, 'pyproject.toml'), encoding='utf-8-sig') as f:
            text = f.read()
    except OSError:
        return ''
    if re.search(r'^\[', text, re.M):
        project = re.search(r'^\[project\][ \t]*$(.*?)(?=^\[|\Z)', text, re.M | re.S)
        text = project.group(1) if project else ''
    m = re.search(r'^version\s*=\s*["\']([^"\']+)["\']', text, re.M)
    return m.group(1) if m else ''


def _running_from_source():
    """Is the code in this process the working tree rather than an installed
    copy? A repository marker beside the package is the signal.

    It has to be the LAYOUT and not the metadata, because the metadata lies: one
    `pip install -e .` or one `setup.py build` leaves `<repo>/archeus.egg-info`
    behind, `importlib.metadata` finds it (the checkout is first on sys.path),
    and it reports whatever version it was built at, for ever. Nothing removes
    it and nothing updates it.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return any(os.path.exists(os.path.join(root, name))
               for name in ('pyproject.toml', 'setup.py', '.git'))


def _dist():
    """The installed archeus distribution — but ONLY when it is the one this
    process is actually running from, and only when it is INSTALLED at all.

    Two ways to be wrong, and both have happened:

    - a checkout early on sys.path shadows an installed copy, so
      `distribution()` finds the site-packages dist-info while the code actually
      running is the working tree;
    - the reverse, which is worse because it looks like a healthy install: a
      stale `archeus.egg-info` sitting IN the checkout. Measured here — a 2.2.0
      working tree called itself a 2.1.0 pip install, so the banner offered
      2.2.0, pip answered "Requirement already satisfied" about a site-packages
      copy this process was not running, and the restart showed 2.1.0 and
      offered the update again. That loop is what the user reported as "it
      installs, then tells me a new version is available".

    Same discipline as checkpoints.py: what is on disk decides, not what a
    record claims about it.
    """
    if _running_from_source():
        return None
    try:
        from importlib.metadata import distribution
        d = distribution(SELF_PKG)
    except Exception:
        return None
    try:
        here = os.path.normcase(os.path.dirname(os.path.abspath(__file__)))
        theirs = os.path.normcase(os.path.abspath(str(d.locate_file(__package__))))
    except Exception:
        return d
    return d if here == theirs else None


#: memoised because the banner asks for it twice a second (ui.menu re-polls
#: banner_fn every 0.5s) and resolving a distribution walks sys.path. Safe to
#: hold for the process lifetime for the one reason a derived constant usually
#: is NOT: the installed version cannot change under a running process — an
#: upgrade replaces this process rather than mutating it.
_SELF_VER = None


def self_installed():
    """'1.6.0' — the running archeus's version, or '' when it cannot be told."""
    global _SELF_VER
    if _SELF_VER is None:
        d = _dist()
        ver = ''
        if d is not None:
            try:
                ver = str(d.version or '')
            except Exception:
                ver = ''
        _SELF_VER = ver or _source_version()
    return _SELF_VER


def self_install_mode():
    """'pipx' | 'pip' | 'checkout' | '' — which installer owns archeus.

    The same job install_mode() does for Claude Code, and it exists for the same
    reason: it decides what an update even means. `pipx upgrade` and
    `pip install -U` are not interchangeable, and a checkout has to be told to
    `git pull` rather than have a release installed over the top of it.
    """
    d = _dist()
    if d is None:
        return 'checkout' if _source_version() else ''
    try:
        raw = d.read_text('direct_url.json') or ''
    except Exception:
        raw = ''
    if raw:
        try:
            direct = json.loads(raw)
        except ValueError:
            direct = None
        info = direct.get('dir_info') if isinstance(direct, dict) else None
        if isinstance(info, dict) and info.get('editable'):
            return 'checkout'                          # pip install -e .
    try:
        loc = os.path.normcase(str(d.locate_file('')))
    except Exception:
        loc = ''
    home = os.environ.get('PIPX_HOME') or ''
    if home and loc.startswith(os.path.normcase(os.path.abspath(os.path.expanduser(home)))):
        return 'pipx'
    parts = loc.replace('\\', '/').split('/')
    if 'pipx' in parts and 'venvs' in parts:
        return 'pipx'
    return 'pip'


def self_released(refresh=False):
    """{'latest','fetched','error'} for the published archeus, read from PyPI.

    Daily disk cache, and a failed fetch keeps the cached answer with the error
    beside it — the same contract as released(), for the same reason: a stale
    answer with a note beats an empty screen.
    """
    cached = _read_cache(_self_cache_path())
    fresh = (cached.get('latest')
             and 0 <= time.time() - cached['fetched'] < SELF_TTL)
    if fresh and not refresh:
        return dict(cached, error='')
    if not refresh and _backing_off(cached):
        return dict(cached, error=cached.get('error', ''))
    import http.client, urllib.error, urllib.request     # see released(), same reason
    try:
        req = urllib.request.Request(
            PYPI_URL, headers={'Accept': 'application/json', 'User-Agent': 'archeus'})
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            doc = json.loads(resp.read().decode('utf-8', 'ignore'))
        if not isinstance(doc, dict):
            raise ValueError('PyPI reply is not a JSON object')
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        keep = _remember_failure(_self_cache_path(), cached, str(e))
        keep.setdefault('latest', '')
        return dict(keep, error=str(e)[:200])
    info = doc.get('info')
    info = info if isinstance(info, dict) else {}
    out = {'latest': str(info.get('version') or ''),
           'fetched': time.time()}
    jsonstore.save(_self_cache_path(), out)
    return dict(out, error='')


def self_status(refresh=False):
    """"Is archeus itself current?" in one dict — the payload the banner, the
    TUI screen and the GUI card all render."""
    cur = self_installed()
    rel = self_released(refresh=refresh)
    latest = rel.get('latest', '')
    behind = bool(cur and latest and _ver_key(latest) > _ver_key(cur))
    return {'installed': cur, 'mode': self_install_mode(), 'latest': latest,
            'update': behind, 'current': bool(cur and latest and not behind),
            'error': rel.get('error', ''), 'fetched': rel.get('fetched', 0)}


_staged_this_run = False   # the TUI item downloaded a release in this run: it installs at quit
_failure = None            # the failed-install note; None until the marker is first read


def _newer_latest():
    """The cached latest version when it is newer than this install, else ''. Disk only."""
    latest = str((jsonstore.load(_self_cache_path(), {}) or {}).get('latest') or '')
    cur = self_installed()
    return latest if latest and cur and _ver_key(latest) > _ver_key(cur) else ''


def _staged_latest():
    """_newer_latest() when its release is downloaded, else ''."""
    latest = _newer_latest()
    return latest if latest and os.path.isdir(_staged_folder(latest)) else ''


def _failed_note():
    """The banner line for a failed install. The marker is read and removed once per
    run, so the banner does not stat the file twice a second."""
    global _failure
    if _failure is None:
        _failure = ''
        path = _update_failed_path()
        if os.path.isfile(path):
            _failure = (f"  {_c.C_WARN}last archeus update failed{_c.C_RESET}  "
                        f"{_c.C_DIM}(see {_update_log_path()}){_c.C_RESET}")
            try:
                os.remove(path)
            except OSError:
                pass
    return _failure


def update_notice():
    """The "archeus N is out" banner and the failed-install note, or ''.

    CACHE ONLY — never a fetch. `ui.menu()` re-polls `banner_fn()` every 0.5
    seconds, so a network call on this path would be a stall twice a second,
    which is the same rule `repos.state(refresh=False)` follows.
    """
    failed = _failed_note()
    cached = jsonstore.load(_self_cache_path(), {})
    latest = str((cached or {}).get('latest') or '')
    cur = self_installed()
    notice = ''
    if latest and cur and _ver_key(latest) > _ver_key(cur):
        mode = (_c.load_settings().get('auto_update') or 'notify')
        if os.path.isdir(_staged_folder(latest)):
            tail = ('downloaded, installs when you quit' if mode == 'auto' or _staged_this_run
                    else 'downloaded — Updates ▸ Update archeus to install at quit')
        else:
            tail = 'Updates ▸ Update archeus'
        notice = (f"  {_c.C_WARN}archeus {latest} available{_c.C_RESET}  "
                  f"{_c.C_DIM}(you have {cur} — {tail}){_c.C_RESET}")
    return '  '.join(x for x in (failed, notice) if x)


_bg_started = False
_bg_lock = threading.Lock()


def start_background_check():
    """Refresh the PyPI answer once, on a daemon thread, if today's is stale.

    No re-poll loop (unlike usage.py's): archeus's published version cannot
    change in a way this process can act on while it runs, so one TTL-gated call
    per launch is the whole job. `self_released()` is already TTL-gated, so this
    is a no-op on every launch inside the day.
    """
    global _bg_started
    if (_c.load_settings().get('auto_update') or 'notify') == 'off':
        return
    with _bg_lock:  # check and set in one step, so two launches never both fetch
        if _bg_started:
            return
        _bg_started = True

    def _work():
        try:
            self_released()
        except Exception:
            pass          # a version check must never be why archeus misbehaves

    try:
        threading.Thread(target=_work, daemon=True).start()
    except RuntimeError:
        with _bg_lock:
            _bg_started = False
        raise


def update_on_quit():
    """Called at exit: install a release that is already downloaded, never download one.

    Runs in auto mode, or when the TUI item downloaded a release in this run (owner
    Q87). With nothing downloaded it does nothing: this runs during shutdown, where a
    hanging socket would be an archeus that will not close.
    """
    if (_c.load_settings().get('auto_update') or 'notify') != 'auto' and not _staged_this_run:
        return False, ''
    # pipx stages nothing: its upgrade at quit still runs in the deferred worker
    if not (_newer_latest() if self_install_mode() == 'pipx' else _staged_latest()):
        return False, ''
    return update_self(defer=True)


def update_self(restart=False, defer=False, wait=0):
    """(ok, message). Hands the upgrade to a detached, WINDOWLESS worker.

    By default the install happens NOW, with archeus still open: the worker
    moves the console script aside if this process has it locked (a running
    image can be renamed, never overwritten) and pip writes a fresh one. The
    running process keeps the code it loaded — a restart is what picks the new
    version up — but the install itself no longer waits on anything.

    *defer* is the other half: wait for this PID to exit first. That is what
    "install on quit" means, and what *restart* needs, since relaunching while
    the old process is still up would be two archeuses.

    What it must NOT do is open a console. The worker may block on our pid, so a
    terminal for it was a window that took the foreground and then showed
    "Waiting for archeus to exit..." until the user quit — read, reasonably,
    as the update having hung. It is detached with its output in a log file.

    *wait* (seconds) makes this call BLOCK on the worker and report what
    actually happened, instead of reporting that a worker was started. Only
    useful without *defer*, and only for a caller that can afford to wait — the
    GUI job thread can, the TUI menu cannot.

    Both instructions travel in the ENVIRONMENT rather than in argv, so the
    command line stays exactly what __main__'s --self-update dispatch parses.

    A checkout is reported rather than overwritten, exactly as update_claude()
    reports an npm install instead of installing the native build over it.
    """
    mode = self_install_mode()
    if mode == 'checkout':
        return False, 'running from a checkout — update it with `git pull`'
    if not mode:
        return False, 'archeus is not an installed package — nothing to update'
    py = proc.python_exe()          # never pythonw: pip dies with no stdout
    latest = str((jsonstore.load(_self_cache_path(), {}) or {}).get('latest') or '')
    if not re.fullmatch(r'\d+\.\d+\.\d+[\w.+-]*', latest):
        latest = ''                 # not a version: neither pinned nor announced
    cur = self_installed()
    # pip installs the version the banner names, not whatever PyPI serves later; but
    # the update button works when current too, and a stale cache must not pin a downgrade
    newer = latest and not (cur and _ver_key(latest) <= _ver_key(cur))
    pin = SELF_PKG + ('==' + latest if newer else '')
    upgrade = (['pipx', 'upgrade', SELF_PKG] if mode == 'pipx' else
               [py, '-m', 'pip', 'install', '-U', pin])
    if (restart or defer) and mode == 'pip' and latest and os.path.isdir(_staged_folder(latest)):
        # the release download_update() already fetched: no network in the worker
        upgrade = [py, '-m', 'pip', 'install', '--no-index', '--find-links',
                   _staged_folder(latest), SELF_PKG + '==' + latest]
    # `-m claude_sessions`, not `-c <script>`: a script argument carrying
    # newlines or quotes is a quoting hazard on every platform. __main__
    # dispatches --self-update before it imports anything else, so the waiting
    # process never holds a lazy import of the package pip is about to replace.
    argv = ([py, '-m', 'claude_sessions', '--self-update',
             str(os.getpid() if (defer or restart) else 0)] + upgrade)
    env = dict(os.environ)
    env['ARCHEUS_UPDATE_TO'] = latest
    env['ARCHEUS_FREE'] = json.dumps(console_scripts())
    if restart:
        # `-m claude_sessions` again rather than sys.argv[0]: the console script
        # is the file pip is about to replace. `--gui` is forced when the
        # command line has no arguments of its own, because the only caller of
        # restart is the GUI and a detached TUI would come back invisible.
        tail = [a for a in sys.argv[1:]] or ['--gui']
        if '--gui' not in tail:
            tail.append('--gui')
        # sys.executable here, NOT python_exe(): the desktop app runs on
        # pythonw precisely so it has no console window, and relaunching it
        # on python.exe would bring it back with one.
        env['ARCHEUS_RELAUNCH'] = json.dumps(
            [sys.executable, '-m', 'claude_sessions'] + tail)
        env['ARCHEUS_UPDATE_FAILED'] = _update_failed_path()
    p, err = proc.spawn_detached(argv, env=env, log=_update_log_path())
    if not p:
        return False, err or 'could not start the update worker'
    if restart:
        return True, 'Installing — archeus will close and come back'
    if defer:
        return True, 'Update staged — it installs when you close archeus'
    if wait:
        try:
            rc = p.wait(timeout=wait)
        except Exception:
            return True, 'Still installing in the background — see the update log'
        if rc:
            return False, _last_update_error() or (
                'the install failed — see %s' % _update_log_path())
        return True, ('Installed %s — restart archeus to use it' % latest
                      if latest else 'Installed — restart archeus to use it')
    return True, 'Installing in the background — restart archeus to use it'


def _staged_folder(version):
    return os.path.join(_c.config_dir, 'update-staging', version)


def _update_failed_path():
    return os.path.join(os.path.dirname(_update_log_path()), 'archeus-update-failed.txt')


def download_update():
    """Path of the staged archeus release and its dependencies, or None.

    Changes nothing installed: pip only fetches the files into a `.partial`
    folder under `update-staging`, renamed to the version's name when pip exits
    0 with files in it, so a half download never looks ready. A folder already
    staged for the cached version is reused.
    """
    # ponytail: pipx waits for the owner (design C6); `pipx runpip` download is unverified.
    if self_install_mode() != 'pip':
        return None
    latest = str((jsonstore.load(_self_cache_path(), {}) or {}).get('latest') or '')
    if not re.fullmatch(r'\d+\.\d+\.\d+[\w.+-]*', latest):
        return None
    final = _staged_folder(latest)
    if os.path.isdir(final):
        return final
    part = final + '.partial'
    shutil.rmtree(part, ignore_errors=True)
    os.makedirs(os.path.dirname(final), exist_ok=True)
    p = proc.run([proc.python_exe(), '-m', 'pip', 'download', SELF_PKG + '==' + latest,
                  '-d', part, '--disable-pip-version-check'], timeout=900)
    if (p is None or p.returncode or not os.path.isdir(part)
            or not any(n.endswith(('.whl', '.tar.gz')) for n in os.listdir(part))):
        shutil.rmtree(part, ignore_errors=True)
        return None
    os.replace(part, final)
    return final


def console_scripts():
    """The files pip would rewrite that THIS process might have locked.

    Only ever `<name>.exe` for our own distribution: the worker moves what this
    names out of the way, so it must not be able to name an interpreter. On
    POSIX nothing is locked and this is simply empty of effect.
    """
    return [p for p in _own_script_paths() if os.path.isfile(p)]


def _own_script_paths():
    """Where this install's `<name>.exe` is, whether or not it is there now."""
    import shutil
    # Only the scripts folder of THIS interpreter's install, the one pip
    # rewrites. A pipx copy first on PATH is another install: renaming its
    # script aside is never restored.
    out = []
    d = os.path.dirname(sys.executable or '')
    here = 'Scripts' if os.name == 'nt' else 'bin'
    # a venv keeps its python beside its scripts; a system install keeps them in a subfolder
    scripts = os.path.normcase(
        d if os.path.basename(d).lower() == here.lower() else os.path.join(d, here))
    for cand in (sys.argv[0] if sys.argv else '', shutil.which(SELF_PKG) or '',
                 os.path.join(d, SELF_PKG + '.exe'),
                 os.path.join(d, 'Scripts', SELF_PKG + '.exe')):
        if not cand:
            continue
        cand = os.path.abspath(cand)
        if (os.path.basename(cand).lower() == SELF_PKG + '.exe'
                and os.path.normcase(os.path.dirname(cand)) == scripts
                and cand not in out):
            out.append(cand)
    return out


def restore_orphans():
    """Start-up: put back our script when a dead update worker left only its `.old-<ts>`.

    The worker moves the script aside before pip writes a new one. A worker
    killed in between leaves archeus with no command, and only an update used
    to put it back. Restores nothing when the script is in place, and never
    raises: a failed restore must not stop start-up.
    """
    try:
        proc._restore_orphans(_own_script_paths(), _c.log.warning, min_age=proc.RUN_LIMIT)
    except Exception:
        _c.log.exception('startup: restoring an orphaned archeus script failed')


def _last_update_error():
    """The line pip failed on, for a message the user can act on. The log is the
    worker's only voice — it has no console by design."""
    try:
        with open(_update_log_path(), encoding='utf-8', errors='replace') as f:
            lines = [ln.strip() for ln in f.read().splitlines()[-40:] if ln.strip()]
    except OSError:
        return ''
    for ln in reversed(lines):
        if ln.startswith('ERROR') or 'Error' in ln or ln.startswith('Failed'):
            return ln[:200]
    return lines[-1][:200] if lines else ''


# ── plugins ──────────────────────────────────────

def plugin_rows(cfg_dir=None):
    """[{key,name,marketplace,version,available,outdated,scope,ref}] —
    every installed plugin joined to what its marketplace currently offers.

    Per ACCOUNT, because both halves of the comparison are: the installs come
    from that home's `installed_plugins.json` and the offers from that home's
    marketplace clones. Reading the default account's answer while the page
    showed another one put an `update available` badge on the wrong row.

    Read entirely off disk, deliberately, and that is the whole finding here:

    - `claude plugin list --available --json` returns ONLY the official
      catalogue. Both of this machine's user marketplaces were absent from it,
      so a CLI-driven comparison silently reports "not checked" for exactly the
      plugins a user added themselves.
    - `git -C <clone> rev-parse HEAD` fails on those clones with *detected
      dubious ownership* (they are owned by BUILTIN\\Administrators), so the sha
      is read out of `.git` directly — the same thing the statusline already
      does for the branch, and for the same reason.

    `outdated` is None when the marketplace says nothing comparable, because
    "no answer" and "up to date" are different answers.
    """
    entries = _marketplace_entries(cfg_dir)
    rows = []
    for p in plugins.installed(cfg_dir):
        e = entries.get(p['key']) or {}
        avail, ref = _entry_version(e)
        cur = p['version'] or p['sha']
        rows.append({
            'key': p['key'], 'name': p['name'], 'marketplace': p['marketplace'],
            'version': p['version'], 'sha': p['sha'], 'scope': p.get('scope', ''),
            'available': avail, 'ref': ref,
            'outdated': (None if not (avail and cur)
                         else not _same_version(cur, avail, p['sha'])),
        })
    return rows


def _marketplace_entries(cfg_dir=None):
    """{'<plugin>@<marketplace>': manifest entry} from every registered
    marketplace's own `.claude-plugin/marketplace.json`."""
    out = {}
    for mkt in plugins.known_marketplaces(cfg_dir):
        root = mkt.get('path')
        if not isinstance(root, str) or not root:
            continue
        doc = plugins._read_json(
            os.path.join(root, '.claude-plugin', 'marketplace.json'), {})
        for e in (doc.get('plugins') or []) if isinstance(doc, dict) else []:
            if not isinstance(e, dict) or not e.get('name'):
                continue
            e = dict(e, _root=root)
            out['%s@%s' % (e['name'], mkt['name'])] = e
    return out


def _entry_version(entry):
    """(available, ref) for one marketplace entry.

    An entry either declares a `version`, or names a git source: a `sha` for a
    pinned subdirectory plugin, or `source: './'` for a plugin that IS its
    marketplace repo — in which case the clone's own HEAD is the version on
    offer, because that is what an update would install.
    """
    if not entry:
        return '', ''
    src = entry.get('source')
    src = src if isinstance(src, dict) else {'source': src}
    ver = str(entry.get('version') or '')
    ref = str(src.get('ref') or '')
    if ver:
        return ver, ref
    sha = str(src.get('sha') or '')
    if sha:
        return sha[:12], ref
    if str(src.get('source') or '').strip() in ('./', '.', ''):
        return _clone_head(entry.get('_root') or ''), ref
    return '', ref


def _clone_head(root):
    """The marketplace clone's HEAD sha, 12 chars, read out of `.git` without
    running git — see plugin_rows for why running it is not an option."""
    if not root:
        return ''
    try:
        with open(os.path.join(root, '.git', 'HEAD'), encoding='utf-8-sig') as f:
            head = f.read().strip()
    except (OSError, UnicodeDecodeError):
        return ''
    if not head.startswith('ref:'):
        return head[:12]
    ref = head[4:].strip()
    git = os.path.realpath(os.path.join(root, '.git'))
    path = os.path.realpath(os.path.join(git, *ref.split('/')))
    if not path.startswith(git + os.sep):
        return ''
    try:
        with open(path, encoding='utf-8-sig') as f:
            return f.read().strip()[:12]
    except (OSError, UnicodeDecodeError):
        pass
    try:
        with open(os.path.join(root, '.git', 'packed-refs'), encoding='utf-8-sig') as f:
            for line in f:
                sha, _, name = line.strip().partition(' ')
                if name == ref:
                    return sha[:12]
    except OSError:
        pass
    return ''


def _is_sha(s):
    return bool(re.fullmatch(r'[0-9a-fA-F]{7,40}', s))


def _same_version(cur, avail, sha=''):
    """Installed and offered describe the same thing. Two shapes meet here: a
    semver (`4.8.4` vs `v4.8.4`) and a git sha, which the installed side stores
    truncated to 12 characters while a manifest carries all 40."""
    cur, avail = cur.strip(), avail.strip()
    if cur == avail or cur.lstrip('v') == avail.lstrip('v'):
        return True
    for a, b in ((cur, avail), (avail, cur), (sha, avail), (avail, sha)):
        if _is_sha(a) and _is_sha(b) and b.lower().startswith(a.lower()):
            return True
    return False


# ── the screen ───────────────────────────────────────────────

def _row(st):
    if not st['installed']:
        return 'claude.exe not found'
    if st['error']:
        return '%s   (could not reach the registry: %s)' % (st['installed'], st['error'])
    if st['current']:
        return '%s   up to date on the %s channel' % (st['installed'], st['channel'])
    behind = ('%d release%s behind' % (st['behind'], '' if st['behind'] == 1 else 's')
              if st['behind'] > 0 else 'update available')
    return '%s → %s   (%s)' % (st['installed'], st['target'] or '?', behind)


def _self_row(sst):
    if not sst['installed']:
        return 'version unknown'
    if sst['error']:
        return '%s   (could not reach PyPI: %s)' % (sst['installed'], sst['error'])
    if sst['update']:
        return '%s → %s   (update available)' % (sst['installed'], sst['latest'])
    if sst['current']:
        return '%s   up to date' % sst['installed']
    return sst['installed']


def _models_row(mst):
    """One line for the model catalogue: how many, how fresh, or that the
    picker is running on the bundled floor."""
    if not mst['live']:
        row = (f"{_c.C_DIM}not fetched — the picker is showing "
               f"archeus's bundled list{_c.C_RESET}")
    else:
        age = mst['age']
        when = ('just now' if age < 90 else
                f"{int(age // 60)}m ago" if age < 5400 else
                f"{int(age // 3600)}h ago" if age < 172800 else
                f"{int(age // 86400)}d ago")
        row = (f"{mst['count']} from Anthropic across {mst['families']} families  "
               f"{_c.C_DIM}(checked {when}){_c.C_RESET}")
    if mst.get('error'):
        row += f"  {_c.C_DIM}last check failed: {mst['error']}{_c.C_RESET}"
    return row


def _download_for_quit():
    """The TUI item under pip: fetch the release now, install it when archeus quits."""
    global _staged_this_run
    folder = download_update()
    if not folder:
        return False, 'download failed — try again later'
    _staged_this_run = True
    return True, (f'archeus {os.path.basename(folder)} downloaded — '
                  'installs when archeus quits')


def updates_menu():
    """Versions of archeus, of Claude Code and of every installed plugin, and
    updating any of them. A plugin can only be moved to whatever its marketplace
    offers, so the version prompt is offered for Claude Code alone."""
    from .ui import menu, flash, text_input, confirm
    from . import config as cfg

    from . import models as _mods

    refresh = False
    while True:
        st = status(refresh=refresh)
        sst = self_status(refresh=refresh)
        mst = _mods.status()
        mnotes = _mods.notices()
        refresh = False
        rows = plugin_rows()
        W = 62
        items = [(_c.C_NAME + 'archeus    ' + _c.C_RESET + _self_row(sst), None)]
        if sst['mode']:
            items.append((f"{_c.C_DIM}  installed via {sst['mode']}{_c.C_RESET}", None))
        if sst['update']:
            items.append((f"⬆  Update archeus to {sst['latest']}", '__self__'))
        items.append((f"{'─' * W}", None))
        items.append((_c.C_NAME + 'Claude Code  ' + _c.C_RESET + _row(st), None))
        if st['mode'] and st['mode'] != 'native':
            items.append((f"{_c.C_DIM}  installed via {st['mode']}{_c.C_RESET}", None))
        items += [(f"{'─' * W}", None), ('↻  Check for new releases now', '__check__')]
        if st['installed'] and not st['current'] and st['target']:
            items.append((f"⬆  Update to {st['target']} (latest on {st['channel']})", '__latest__'))
        items.append(('#  Install a specific version…', '__pin__'))
        for v in [v for v in st['local'] if v != st['installed']][:4]:
            items.append((f"{_c.C_DIM}↩  Roll back to {v} (already on disk){_c.C_RESET}",
                          '__pin__:' + v))
        items.append((f"{'─' * W}", None))
        for r in rows:
            if r['outdated']:
                tag = f"{_c.C_WARN}{r['available']} available{_c.C_RESET}"
            elif r['outdated'] is False:
                tag = f"{_c.C_DIM}current{_c.C_RESET}"
            else:
                tag = f"{_c.C_DIM}marketplace says nothing{_c.C_RESET}"
            items.append((f"{r['name']}  {_c.C_DIM}{r['marketplace']}"
                          f"  {r['version'] or '?'}{_c.C_RESET}  {tag}",
                          'plug:' + r['key']))
        if not rows:
            items.append((f"{_c.C_DIM}(no plugins installed){_c.C_RESET}", None))
        items += [(f"{'─' * W}", None),
                  ('↻  Update every marketplace', '__mkt__')]
        items.append((f"{'─' * W}", None))
        items.append((_c.C_NAME + 'Models       ' + _c.C_RESET + _models_row(mst), None))
        for note in mnotes:
            items.append((f"  {_c.C_WARN}⚠{_c.C_RESET}  {note}", None))
        items.append(('↻  Refresh the model catalogue now', '__models__'))

        sel = menu(items, 'UPDATES  /  ' + os.path.basename(cfg.config_dir))
        if not sel:
            return
        if sel == '__self__':
            if self_install_mode() == 'pip':
                flash('Downloading archeus…', secs=0.4)
                ok, msg = _download_for_quit()
            else:
                ok, msg = update_self()
            flash(msg, ok=ok, secs=4)
        elif sel == '__check__':
            refresh = True
        elif sel == '__models__':
            flash('Asking Anthropic what it offers…', secs=0.4)
            r = _mods.fetch(refresh=True)
            n = len(r.get('models') or [])
            flash(r.get('error') or f'{n} models', ok=not r.get('error'), secs=3)
        elif sel == '__mkt__':
            flash('Updating every marketplace…', secs=0.4)
            ok, msg = plugins.update_marketplaces()
            flash(msg or ('Updated' if ok else 'Failed'), ok=ok, secs=2.5)
        elif sel == '__latest__':
            _run_claude_update('')
        elif sel == '__pin__':
            v = text_input('Version (exact, or stable / latest)', st['latest'] or '')
            if v:
                _run_claude_update(v.strip())
        elif sel.startswith('__pin__:'):
            _run_claude_update(sel.split(':', 1)[1])
        elif sel.startswith('plug:'):
            key = sel.split(':', 1)[1]
            if confirm(f'Update {key} to what its marketplace offers?'):
                flash(f'Updating {key}…', secs=0.4)
                ok, msg = plugins.update_plugin(key)
                flash(msg or ('Updated — restart Claude Code to apply'
                              if ok else 'Failed'), ok=ok, secs=3)


def _run_claude_update(target):
    """Claude Code replaces its own binary here, so the message is worth
    reading: a failure is usually a locked file (a session still running) and
    says so."""
    from .ui import flash
    flash('Updating Claude Code%s… this can take a minute'
          % (f' to {target}' if target else ''), secs=0.6)
    ok, msg = update_claude(target)
    flash(msg or ('Updated' if ok else 'Update failed'), ok=ok, secs=4)
