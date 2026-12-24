"""Which versions are installed, which are out, and the check a person starts
(P22-42). The feeds, their caches and the comparison are
`claude_sessions.versions`'s; `report` reads only disk and the installed
binaries, and `check` is the one thing here that reaches the network. No
database: neither runs inside a transaction.

`claude_sessions` is imported inside the functions: it loads the process module
(fyq907)."""

import os
import re
import threading
from datetime import datetime, timezone

#: under the terminal client's 10 s request timeout
DEADLINE_S = 8
_lock = threading.Lock()
_worker = None
#: (exe, mtime_ns), version: as `versions.installed_version`, the read must not spawn each time
_codex = (None, '')

_UNREACHED = 'could not reach the release list'
_NO_VERSION = 'got an answer with no plain version'


def wait(seconds):
    """True when no check is running after at most *seconds*."""
    w = _worker
    if w is not None:
        w.join(seconds)
    return w is None or not w.is_alive()


def check():
    """One request per feed, shared by every caller that arrives while it runs."""
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_fetch, name='archeus-update-check', daemon=True)
            _worker.start()
    wait(DEADLINE_S)


def _fetch():
    from claude_sessions import netsafe, versions
    netsafe.install()                       # before both, so neither follows a redirect elsewhere
    own = threading.Thread(target=versions.self_released, kwargs={'refresh': True, 'strict': True},
                           daemon=True)
    own.start()
    try:
        versions.released(refresh=True, strict=True)
    finally:
        own.join()


def _stamp(t):
    try:
        return datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if t else None
    except (OverflowError, OSError, ValueError):
        return None


def _row(id_, name, present, installed, command, cache=None, newest_key='latest', programs=()):
    """*cache* is a feed's stored document; None for a tool with no feed. *programs*:
    the names looked for, never a path."""
    from claude_sessions import versions
    installed = versions.plain(installed)
    newest = checked = problem = None
    if cache is not None:
        newest = versions.plain(cache.get(newest_key) or cache.get('latest')) or None
        checked = _stamp(cache.get('fetched')) if newest else None
        if cache.get('failed'):
            problem = (_NO_VERSION if cache.get('error') == versions.NOT_PLAIN else _UNREACHED)
    if not present:
        state, status = 'not_installed', 'not installed'
    elif cache is None:
        state, status = 'no_check', 'Archeus does not check this tool'
    elif not installed:
        state, status = 'unknown', 'the installed version could not be read'
    elif newest:
        behind = versions._ver_key(newest) > versions._ver_key(installed)
        state, status = (('update_available', 'update available') if behind
                         else ('up_to_date', 'up to date'))
    elif problem:
        state, status = 'check_failed', 'could not check: the release list could not be reached' \
            if problem == _UNREACHED else 'could not check: the answer held no plain version'
    else:
        state, status = 'not_checked', 'not checked yet'
    if problem and state != 'check_failed':
        status += '; the last check ' + problem
    return {'id': id_, 'name': name, 'installed': installed or None, 'newest': newest,
            'checked_at': checked, 'state': state, 'status': status,
            'command': (command or None) if present else None,
            'programs': list(programs)}


def _codex_version(exe):
    global _codex
    from claude_sessions import proc
    try:
        key = (exe, os.stat(exe).st_mtime_ns)
    except OSError:
        key = None
    if key and _codex[0] == key:
        return _codex[1]
    out = getattr(proc.run([exe, '--version'], timeout=10), 'stdout', '') or ''
    m = re.search(r'\d+\.\d+\.\d+[\w.+-]*', out)
    ver = m.group(0) if m else ''
    if key and ver:
        _codex = (key, ver)
    return ver


def _claude_command(versions):
    if versions.install_mode() == 'npm':
        return 'npm install -g @anthropic-ai/claude-code@' + (
            'stable' if versions._channel() == 'stable' else 'latest')
    return 'claude update'


def report():
    from claude_sessions import config, harnesses, pi, versions
    off = harnesses.disabled()
    own = {'pipx': 'pipx upgrade archeus', 'pip': 'pip install -U archeus',
           'checkout': 'git pull'}.get(versions.self_install_mode())
    claude = bool(config.get_claude_exe())
    tools = [
        _row('archeus', 'Archeus', True, versions.self_installed(), own,
             versions._read_cache(versions._self_cache_path())),
        _row('claude_code', 'Claude Code', claude, versions.installed_version() if claude else '',
             _claude_command(versions) if claude else None,
             versions._read_cache(versions._cache_path()), versions._channel(),
             programs=harnesses.descriptor('claude')['exe_names'])]
    for id_, name, version, command in (('codex', 'Codex', _codex_version, 'codex update'),
                                        ('pi', 'pi', pi._version, 'pi update')):
        if id_ not in off:
            exe = harnesses.exe(id_)
            tools.append(_row(id_, name, bool(exe), version(exe) if exe else '', command,
                              programs=harnesses.descriptor(id_)['exe_names']))
    return {'tools': tools, 'checking': not wait(0)}
