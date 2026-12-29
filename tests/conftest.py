"""Insulate the suite from the environment it happens to be run in.

`config.get_config_dir()` resolves `CLAUDE_CONFIG_DIR` env > setting > default,
because archeus sets that variable when it launches a session under a named
account and everything running inside that session has to agree about which
account it is. The consequence is that running pytest from INSIDE a Claude Code
session inherits the account of whoever is running it — which is exactly how
this file came to exist: the suite was green from a plain shell and red from a
session on a non-default account, in `test_get_config_dir_override`,
`test_get_config_dir_expands` and `test_all_config_dirs_merges_accounts_and_dedups`.

The pop is at MODULE level, not only in the fixture, and that ordering is
load-bearing — mutation-verified, and the split is exact. Removing it leaves
the two `test_config` tests passing, because they call `get_config_dir()` at
test time and the fixture's `delenv` has already run. It leaves
`test_all_config_dirs_merges_accounts_and_dedups` FAILING, because that one
compares against `config.config_dir` — an import-time constant, computed
before any fixture exists. pytest imports conftest before any test module, so
a module-level pop is the only thing that runs early enough to reach it.

The autouse fixture then covers the per-test case; `monkeypatch.setenv` inside a
test still wins, because fixtures run before the test body.
"""
import contextlib
import glob
import os
import re
import sys
import urllib.parse
import tempfile

import pytest

#: Ambient Claude Code state that must never reach a test. Cleared at import so
#: the import-time constants in `config` are computed from a clean environment.
_AMBIENT = ('CLAUDE_CONFIG_DIR',)

for _var in _AMBIENT:
    os.environ.pop(_var, None)

#: archeus's own real files, redirected into a throwaway directory for the
#: WHOLE session rather than per test. A monkeypatch is undone at teardown, and
#: several of these are written by background threads (the failover proxy, the
#: memory worker) that outlive the test that started them — which is exactly how
#: the real `archeus.json` kept being rewritten after the per-test guard below
#: had already been lifted. Pinning the module attributes at import means a late
#: thread has nowhere real to write.
_TMP_STATE = tempfile.mkdtemp(prefix='archeus-tests-')

from claude_sessions import config as _config      # noqa: E402
from claude_sessions import hooks as _hooks        # noqa: E402
from claude_sessions import stats as _stats        # noqa: E402

_config.settings_file = os.path.join(_TMP_STATE, 'archeus.json')
_hooks.settings_path = os.path.join(_TMP_STATE, 'settings.json')
_stats.cache_file = os.path.join(_TMP_STATE, 'stats-cache.json')


@pytest.fixture(autouse=True)
def _restart_handoff_latch_per_test():
    # the one-hand-off latch is process state: a test that hands off must not refuse the next one.
    # _RESTART_PENDING is the 60 s window the same hand-off sets: start_job refuses every job
    # while it is in the future, so a leaked window fails whatever test runs next (fyq1232 -> gui_parity).
    def _clear():
        gui = sys.modules.get('claude_sessions.gui_api')
        if gui is not None:
            gui._RESTART_HANDED_OFF = False
            gui._RESTART_PENDING = 0.0
    _clear()
    yield
    _clear()


@pytest.fixture(autouse=True)
def _headless_flag_per_test():
    # a worker entry point run by a test leaves this thread silent, and every later
    # progress test then takes the headless branch
    def _clear():
        memory = sys.modules.get('claude_sessions.memory')
        if memory is not None:
            memory._tls.silent = False
    _clear()
    yield
    _clear()


@pytest.fixture(autouse=True)
def _usage_homes_per_test():
    yield
    usage = sys.modules.get('claude_sessions.usage')
    if usage is not None:
        usage._asked.clear()


@pytest.fixture(autouse=True)
def _no_ambient_claude_env(monkeypatch):
    for var in _AMBIENT:
        monkeypatch.delenv(var, raising=False)
    # No test may raise a desktop notification. Same choke-point discipline as
    # `_no_real_editor` below: the job runner notifies from its `finally`, which
    # every job in the suite reaches, so blocking the SPAWN is the only place
    # that cannot be forgotten by a new caller.
    monkeypatch.setenv('ARCHEUS_NO_NOTIFY', '1')


@pytest.fixture(autouse=True)
def _no_real_editor(monkeypatch, request):
    """No test may open a real editor window.

    The Sandbox already stubbed `config.open_in_editor` and three modules that
    had imported it by value — but `agents`, `skills`, `mcp` and `hooks` had
    imported it by value too, so those screens spawned a real Notepad++ that
    took the foreground in the middle of a test run. Enumerating the callers is
    what failed; this blocks the spawn itself, so a new caller (or a test that
    never builds a Sandbox) cannot reintroduce it.

    A test that wants to exercise the real launcher asks for it with
    @pytest.mark.real_editor.
    """
    if request.node.get_closest_marker('real_editor'):
        return
    from claude_sessions import config
    opened = []
    monkeypatch.setattr(config, '_spawn_editor',
                        lambda exe, path: (opened.append((exe, path)), True)[1])
    return opened


class _NoProc:
    """Stands in for a process that was never started.

    Deliberately permissive rather than clever: it answers every attribute the
    spawn sites use (`stdin.write`, `communicate`, `wait`, `poll`, `kill`,
    `returncode`, `pid`) as an immediate, empty, successful run. A stub that
    raised would surface inside a daemon thread, where nothing can catch it and
    the test hangs instead of failing — the same reason `_no_real_editor`
    records a call rather than blowing up.
    """
    returncode = 0
    pid = -1

    def __init__(self, *a, **k):
        self.stdin = self.stdout = self.stderr = _Sink()

    def communicate(self, *a, **k):
        return ('', '')

    def wait(self, *a, **k):
        return 0

    def poll(self):
        return 0

    def kill(self):
        pass

    terminate = send_signal = kill

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Sink:
    def write(self, *a):
        pass

    def close(self):
        pass

    def flush(self):
        pass

    def read(self, *a):
        return ''

    readline = read

    def __iter__(self):
        return iter(())


#: argv entries that mean "this starts an agent CLI, or starts something whose
#: whole job is to start one". Matched on the BASENAME of every argument, not
#: just the executable, because a terminal spawn is `cmd /c start … claude …`
#: and a detached worker is `python -m claude_sessions --bg-scan`.
#:
#: Codex and pi are here for the reason Claude is, one axis wider. The original
#: lesson was that a test opening the sessions screen spawned a detached
#: `claude -p` that outlived the run, spent quota and wrote a transcript into
#: the REAL project list. `codex.doctor`, `codex.mcp_list`, `codex.plugins` and
#: `pi.doctor` are the same hazard in a new costume: each reads the developer's
#: OWN `~/.codex` / `~/.pi`, `codex doctor` makes a network call to check for an
#: update, and `codex mcp remove` MUTATES another tool's config. A test must
#: reach all four through a stub.
_CLAUDE_EXE = {'claude', 'claude.exe', 'claude.cmd', 'claude.bat',
               'codex', 'codex.exe',
               'pi', 'pi.exe', 'pi.cmd'}
_CLAUDE_FLAG = {'--bg-scan', '--failover-serve'}


def _starts_claude(args):
    argv = [args] if isinstance(args, (str, bytes)) else list(args or [])
    argv = [os.fsdecode(a) if isinstance(a, bytes) else str(a) for a in argv]
    # split on BOTH separators, never os.path.basename: it splits on the
    # platform's own, so `C:\\…\\claude.exe` was one long basename on Linux and
    # macOS and the guard did not fire there (CI caught it; Windows is the
    # primary platform, so the Windows shape has to be recognised everywhere).
    if any(a.replace('\\', '/').rsplit('/', 1)[-1].lower() in _CLAUDE_EXE
           for a in argv):
        return True
    # `python -m claude_sessions …` deliberately does NOT count on its own:
    # the statusline is dispatched that way and never reaches Claude (that is
    # the whole reason __main__.py dispatches it before importing main), and
    # test_statusline.py runs it for real to prove its glyphs survive a pipe.
    # The two subcommands that DO end in a Claude call name themselves.
    return any(a in _CLAUDE_FLAG for a in argv)


@pytest.fixture(autouse=True)
def _no_test_starts_claude(monkeypatch, request):
    """No test may start Claude, or start the worker that starts Claude.

    This is the `_no_real_editor` lesson at the level where it is complete.
    Blocking the editor stopped one window; what was still getting out was the
    expensive one: opening the TUI sessions screen calls
    `memory.spawn_background_worker`, which launches a DETACHED child that runs
    a real `claude -p` memory extraction. It outlives the test, so no fixture
    teardown could see it, and `claude -p` writes a transcript into the REAL
    `~/.claude/projects/<encoded cwd>` — which is how **ninety** project folders
    named after pytest temp directories came to be listed in the user's own
    project list, dashboard, usage and search, each one a Claude call billed to
    whichever account happened to be default.

    `subprocess.Popen` is the choke point every one of them passes through
    (`gui_api._run_cancellable` headless, `ui.run_with_progress_stdin`
    foreground, the detached worker, the failover proxy child, a terminal
    spawn), so the guard sits there and inspects the argv.

    It has to inspect it. Blocking Popen outright took 50 tests down with it,
    because **`subprocess.run` is implemented in terms of `Popen`** — the hook
    and statusline suites run a real interpreter and read its real stdout, and
    `test_the_glyphs_survive_a_pipe` cannot be tested any other way. So
    everything that is not Claude goes through to the real thing.

    A test that means to reach the real spawn asks with
    @pytest.mark.real_process.
    """
    if request.node.get_closest_marker('real_process'):
        return
    import subprocess
    real = subprocess.Popen
    started = []

    def _guarded(args, *a, **k):
        if _starts_claude(args):
            started.append(args)
            return _NoProc()
        return real(args, *a, **k)

    monkeypatch.setattr(subprocess, 'Popen', _guarded)
    return started


#: A project folder Claude Code created because a test made it run with cwd
#: inside a pytest temp directory. The encoded name keeps the whole path with
#: every non-alphanumeric character replaced by `-`, so the pytest basetemp
#: shape survives verbatim and is unmistakable: `pytest-of-<user>` followed by
#: `pytest-<n>`. Matching on both halves is what makes this safe to delete —
#: a real project would have to live inside a pytest temp directory to match.
_LEAKED_PROJECT = re.compile(r'pytest-of-.+-pytest-\d+')


def _leaked_project_dirs():
    home = os.path.expanduser('~')
    out = []
    for d in glob.glob(os.path.join(home, '.claude*', 'projects', '*')):
        if os.path.isdir(d) and _LEAKED_PROJECT.search(os.path.basename(d)):
            out.append(d)
    return out


def pytest_sessionfinish(session, exitstatus):
    """Sweep any project folder a test caused to be created in a REAL config
    dir. `_no_real_process` should mean there are none; this exists because the
    thing it is cleaning up was created by a DETACHED grandchild process, and
    no in-process guard can promise to have covered every way to reach one.
    Belt and braces, and it reports rather than tidying up silently."""
    ci_diag.record('session_end', census=ci_diag.census())
    leaked = _leaked_project_dirs()
    if not leaked:
        return
    import shutil
    for d in leaked:
        shutil.rmtree(d, ignore_errors=True)
    print('\nconftest: swept %d project folder(s) a test caused Claude Code to '
          'create in a real config dir' % len(leaked))


def pytest_configure(config):
    config.addinivalue_line(
        'markers', 'real_editor: allow this test to spawn a real editor process')
    config.addinivalue_line(
        'markers', 'real_process: allow this test to spawn a real child process')
    config.addinivalue_line(
        'markers', 'os_isolation: a G6 PV-20 scenario (fakes only; native rows are drafted)')
    config.addinivalue_line(
        'markers', 'real_config_freeze: keep the real repository configuration freeze off Windows')


# ── nothing the USER owns may be written by a test ───────────
# This is not hypothetical: a run of this suite replaced the real
# `~/.claude/settings.json` statusLine with the literal `'x'` a test uses as a
# stand-in, so Claude Code drew no statusline until it was repaired by hand.
# Enumerating the tests that could reach a real path is the approach that
# failed (the same lesson as `_no_real_editor` above), so both halves below
# guard the CHOKE POINT instead.

def _real_user_files():
    """Files a test must never modify: every account's settings.json and
    archeus's real `archeus.json` — the files archeus itself WRITES, so a
    change to one during a test is a leak worth restoring.

    Claude Code's own `.claude.json` is deliberately NOT here. archeus only
    ever reads it (`clientstate` is read-only by design), so a change to it
    during a test is by definition another program's — and this fixture's
    remedy is to overwrite the file with its pre-test bytes, which would roll
    back the live session that legitimately wrote it. Running the suite inside
    an active Claude Code session hit that twice. `test_nothing_writes_claude_code_state`
    below is the stronger and concurrency-proof replacement: it proves the
    absence of a writer instead of watching for one.
    """
    home = os.path.expanduser('~')
    out = []
    for d in glob.glob(os.path.join(home, '.claude*')):
        if os.path.isdir(d):
            out.append(os.path.join(d, 'settings.json'))
    try:
        from claude_sessions import config
        out.append(config.settings_file)
    except Exception:
        pass
    return [os.path.abspath(p) for p in out]


def _snapshot(paths):
    snap = {}
    for p in paths:
        try:
            with open(p, 'rb') as f:
                snap[p] = f.read()
        except OSError:
            snap[p] = None
    return snap


@pytest.fixture(autouse=True)
def _auto_memory_thread_stops_with_its_test():
    # main.run() starts the auto-memory daemon, and a test that reaches it
    # (test_fyq913_startup_log) never stops it. Its first pass fires
    # STARTUP_DELAY seconds later and stamps the clock through whatever
    # config.write_atomic a LATER test has patched: test_gaps14_health_b saw one
    # extra write. stop() wakes the thread, which then exits without a pass.
    yield
    gui_api = sys.modules.get('claude_sessions.gui_api')
    if gui_api is not None:
        gui_api.stop_auto_memory_scheduler()


@pytest.fixture(autouse=True)
def _no_writes_outside_the_sandbox(monkeypatch, tmp_path_factory):
    """Layer 1 — every settings writer routes through `config.write_atomic`
    (`test_no_settings_writer_bypasses_the_atomic_helper` enforces that), so one
    wrapper rejects a write to any path outside the run's temp area. The whole
    TEMP tree is allowed, not just this test's tmp_path: a test may legitimately
    use `tempfile.mkdtemp()`, and nothing there belongs to the user.

    Layer 2 — the real files are snapshotted, and a change that slipped past
    layer 1 (a plain `open(path,'w')`, a subprocess) fails the test that ran
    while it happened. The file is left as it is: restoring the snapshot would
    also undo a real edit another program made during the test (owner decision
    14 Nov 2026), so the failure names the file to check by hand.
    """
    from claude_sessions import config
    real_write = config.write_atomic
    # captured now: a test may patch os.path.normcase (memrules pins POSIX case rules),
    # and the guard must still judge an in-temp path as inside
    normcase = os.path.normcase
    allowed = normcase(os.path.realpath(tempfile.gettempdir()))
    basetemp = normcase(os.path.realpath(str(tmp_path_factory.getbasetemp())))

    def guarded(path, text, **kw):
        p = normcase(os.path.realpath(os.path.abspath(path)))
        if not (p.startswith(allowed) or p.startswith(basetemp)):
            raise AssertionError(
                'test tried to write a real file outside the pytest temp area: %s' % path)
        return real_write(path, text, **kw)

    monkeypatch.setattr(config, 'write_atomic', guarded)

    paths = _real_user_files()
    before = _snapshot(paths)
    yield
    after = _snapshot(paths)
    damaged = [p for p in paths if after.get(p) != before.get(p)]
    assert not damaged, ('a real user file changed during this test (left as it is; '
                         'check it by hand): %s' % damaged)


@pytest.fixture(autouse=True)
def _no_process_global_cache_leaks_between_tests():
    """Five caches live for the life of the process on purpose, and each would
    otherwise make a test's result depend on which test ran before it.

    `mcp._status_cache` holds `claude mcp list` for 30s (that subprocess is 1.7s
    and /api/dashboard polls every 10s). `paths._path_cache` holds resolved —
    and, since it also caches misses, UNRESOLVED — project folders. `pi._CAT`
    holds the parsed provider catalogue read out of pi's npm package, which is
    keyed on a directory a Sandbox repoints. `gui_api._doctor_cache` holds
    `codex doctor` for 5 minutes, which is a subprocess AND a network call.
    `stats._HARNESS_RATES` holds the prices read out of that same catalogue, and
    an EMPTY one is a legitimate state — no pi installed, so a gpt-5.x session
    honestly reads `n/a` — which a leaked full one would hide.
    Autouse rather than in `Sandbox`, because the tests that hit these are
    exactly the ones that never build one.

    THIS FIXTURE IS THE REGISTRY. A process-global cache that is not listed here
    is a test-order dependency waiting to be blamed on something else, so a new
    one is added in the same commit that introduces it.
    """
    from claude_sessions import gui_api, mcp, paths, pi, stats
    caches = (mcp._status_cache, paths._path_cache, pi._CAT,
              gui_api._doctor_cache, stats._HARNESS_RATES)
    for c in caches:
        c.clear()
    yield
    for c in caches:
        c.clear()


@pytest.fixture(autouse=True)
def _stats_cache_is_never_the_real_one(monkeypatch, tmp_path_factory):
    """`stats.cache_file` is an import-time path inside the real account dir.
    A test that does not build a Sandbox inherited it, so three dashboard tests
    were reading the user's own session cache and writing it back pruned."""
    from claude_sessions import stats
    monkeypatch.setattr(stats, 'cache_file',
                        str(tmp_path_factory.mktemp('stats') / 'stats-cache.json'))
    stats._disk_cache = None
    stats._cache_dirty = False


@pytest.fixture(autouse=True)
def _event_log_is_never_the_real_one(monkeypatch, tmp_path_factory):
    """`events.path()` sits beside the real `archeus.json`, and any code path
    that fails (a quarantined registry, a refused write) records an event, so a
    test that builds no Sandbox appended to the user's own event log. Only the
    real location is redirected: a test that repoints `settings_file` keeps the
    log beside its own sandboxed settings, as production does."""
    from claude_sessions import config, events
    real_dir = os.path.normcase(os.path.dirname(os.path.abspath(config.settings_file)))
    fake = str(tmp_path_factory.mktemp('events') / 'archeus-events.jsonl')
    orig = events.path

    def guarded():
        p = orig()
        return fake if os.path.normcase(os.path.dirname(os.path.abspath(p))) == real_dir else p

    monkeypatch.setattr(events, 'path', guarded)


@pytest.fixture(autouse=True)
def _model_catalogue_is_never_the_real_one(monkeypatch, tmp_path_factory):
    """`models._cache_path()` is `<config_dir>/archeus-models.json` — the
    account's REAL live catalogue, refreshed daily by a background thread.

    Same class of leak as `stats.cache_file` above, with a sharper edge: this
    one decides what `config.models()` answers, so a test comparing the roster
    against the bundled floor passes or fails depending on what Anthropic
    shipped and whether the poller had run yet.
    `test_model_card_rows_covers_roster_with_swe` went red the hour a new Fable
    landed in the cache and was green in CI the whole time, because a clean
    machine has no catalogue and falls back to the floor.

    A test that WANTS a catalogue redirects `_cache_path` itself
    (`tests/test_models.py`) — its monkeypatch runs after this fixture and wins.
    """
    from claude_sessions import models
    p = str(tmp_path_factory.mktemp('catalogue') / 'archeus-models.json')
    monkeypatch.setattr(models, '_cache_path', lambda: p)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """No test reaches a REMOTE host; loopback is left alone.

    `versions.released()` fetches the npm registry, and the endpoint-floor test
    calls every route with junk parameters — so without this the suite would
    make a real request per run, be slow offline and go red on a plane. It
    cannot be a blanket block: half the GUI tests drive their own server over
    `urlopen` against 127.0.0.1. A test that wants a remote fetch patches
    `urlopen` itself, which wins because fixtures run first.
    """
    import urllib.request
    real = urllib.request.urlopen

    def guarded(url, *a, **kw):
        full = getattr(url, 'full_url', url)
        host = urllib.parse.urlsplit(str(full)).hostname or ''
        if host in ('127.0.0.1', 'localhost', '::1', '0.0.0.0'):
            return real(url, *a, **kw)
        raise OSError('the test suite does not reach the network: %s' % str(full)[:80])
    monkeypatch.setattr(urllib.request, 'urlopen', guarded)


@pytest.fixture(autouse=True)
def _config_freeze_seam(request, monkeypatch):
    """Off Windows the guarded Git runner refuses every repository call, because the
    configuration freeze is Windows-only. Many tests run real Git and expect an
    answer, so off Windows they get a pass-through freeze that yields the argv
    unchanged. Windows keeps the real freeze, and a test that asserts the refusal
    opts out with the `real_config_freeze` marker."""
    if sys.platform == 'win32' or request.node.get_closest_marker('real_config_freeze'):
        return
    from archeus.node import local

    @contextlib.contextmanager
    def passthrough(root, argv, env, run, empty):
        yield argv
    passthrough._seam = True
    monkeypatch.setattr(local, '_frozen_config', passthrough)


# ── CI performance diagnostics (off unless ARCHEUS_CI_DIAG is set) ───────────
# One JSON line per test: its setup/call/teardown seconds and how many processes
# this pytest process launched during it, plus a process census at the start of
# every V1 module. `tools/ci_diag.py` summarises the file. See tests/ci_diag.py.

import ci_diag  # noqa: E402

_diag = {'module': None, 'launches': 0, 'phases': {}}


def pytest_sessionstart(session):
    ci_diag.install()
    ci_diag.record('session_start', census=ci_diag.census())


def pytest_runtest_logstart(nodeid, location):
    if not ci_diag.enabled:
        return
    module = nodeid.split('::')[0]
    if module != _diag['module']:
        _diag['module'] = module
        if module.startswith('tests/v1/'):
            ci_diag.record('module_start', module=module, census=ci_diag.census())
    _diag['launches'] = ci_diag.launches


def pytest_runtest_logreport(report):
    if not ci_diag.enabled:
        return
    ph = _diag['phases'].setdefault(report.nodeid, {'outcome': 'passed'})
    ph[report.when] = round(report.duration, 3)
    if report.outcome != 'passed' and ph['outcome'] == 'passed':
        ph['outcome'] = '%s@%s' % (report.outcome, report.when)
    if report.when == 'teardown':
        ci_diag.record('test', id=report.nodeid, **_diag['phases'].pop(report.nodeid),
                       launches=ci_diag.launches - _diag['launches'])
