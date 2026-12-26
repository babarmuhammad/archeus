"""T-1735: uncovered start, stop and run branches of `archeus/core/runtime.py`.

Probes (line numbers at this worktree's runtime.py):

1. runtime.py:541-544 + 423-427: a port in use after every worker has started
   stops and joins all eight worker threads, releases the lock, closes the
   database and removes the log handler, and writes no core.json.
2. runtime.py:430-444: a failure before any worker starts (the local token)
   closes the database opened just before it and releases the lock.
3. runtime.py:421-427 + 422: a rival holder (LockHeld) is refused before the log
   opens, and stop() never removes the rival's core.json or touches its lock.
4. runtime.py:431-433 + 425-427: a refused start (loose token) gives the lock
   back and never opens the database.
5. runtime.py:640-703: stop() before start() is a quiet no-op, a second stop
   changes nothing, and wait() returns 0 at once; a never-started loop's join
   returns False without waiting.
6. runtime.py:619-623: launch_url mints for the local principal and device with
   the grant it is given (LAUNCH_SCOPES by default), and returns the origin with
   the code in the fragment only.
7. runtime.py:404: remote hosts are normalised, and a malformed one raises before
   Core takes the lock.
8. runtime.py:527-530: a session sweep that raises is logged and never stops Core
   from starting; a full start and stop then gives the lock back.
9. runtime.py:731-737 (strict xfail): a failure in the browser step, which runs
   before the try at :737, returns out of run() without core.stop(), leaking the
   lock, the database and the threads.

Every OS seam is faked through the module's own names: the lock, token protection,
core.json, the HTTP server, the process create time. The workers are real and run
against an empty database under the test's ARCHEUS_HOME (autouse `archeus_home`
in tests/v1/conftest.py). The ports are fakes, so no subprocess, no network, no
browser and no real home directory is touched.
"""

import io
import logging
import logging.handlers
from types import SimpleNamespace

import pytest

from archeus.api import auth
from archeus.core import engine, runtime
from archeus.core import ports as P
from archeus.core.sessions.service import SessionService
from archeus.infra import discovery

LOOP_NAMES = ('loop', 'exec', 'world', 'knowledge', 'intent', 'plan', 'verify',
              'policy', 'automation', 'metrics')
LOG = logging.getLogger('archeus.core')


class _Lock:
    def __init__(self):
        self.released = 0

    def release(self):
        self.released += 1


class _Server:
    def __init__(self, api, port):
        self.api, self.port = api, port

    def serve_forever(self, poll_interval=0.5):
        return None

    def shutdown(self):
        return None

    def server_close(self):
        return None


class _Terminal:
    def open_terminal(self, *a, **k):
        raise AssertionError('no terminal is opened by a start')


class _Usage:
    pass


@pytest.fixture
def seams(monkeypatch):
    """The OS seams a real start touches, faked. `state.written` and
    `state.removed` record core.json; `state.lock` is the lock Core takes."""
    state = SimpleNamespace(lock=_Lock(), written=[], removed=[])
    monkeypatch.setattr(runtime.discovery, 'acquire', lambda retry_s=2.0: state.lock)
    monkeypatch.setattr(runtime.discovery, 'token_protection', lambda: (True, None))
    monkeypatch.setattr(runtime.discovery, 'write_core_json',
                        lambda info, retry_s=2.0: state.written.append(info))
    monkeypatch.setattr(runtime.discovery, 'remove_core_json', lambda: state.removed.append(1))
    monkeypatch.setattr(runtime.proc, 'process_create_time', lambda pid: 1.0)
    monkeypatch.setattr(runtime.server, 'Server', _Server)
    return state


def _core(**kw):
    ports = runtime.Ports(brain=P.FixedPlanBrain(engine.SKELETON_PLAN),
                          verifier=P.ScriptedVerifier(), reviewer=P.ScriptedReview(),
                          usage=_Usage(), executors=[], callers=[], sessions=[],
                          terminal=_Terminal())
    return runtime.Core(port=7337, ports=ports, world_poll_s=0.05, idle_s=0.05,
                        lock_retry_s=0, **kw)


def _no_rotating_log_handler():
    return not [h for h in LOG.handlers if isinstance(h, logging.handlers.RotatingFileHandler)]


def _started_loops(core):
    return [getattr(core, n) for n in LOOP_NAMES if getattr(core, n) is not None]


def test_a_port_in_use_after_the_workers_start_stops_and_joins_every_one(seams, monkeypatch):
    # runtime.py:541-544 raises PortInUse once every worker is started (420-427 then
    # stop()). Drop the join or the lock release and a refused start leaves eight
    # threads, the lock and the writer alive: the next Core cannot open the home.
    def refuse(api, port):
        raise OSError(98, 'address in use')
    monkeypatch.setattr(runtime.server, 'Server', refuse)
    core = _core()
    with pytest.raises(runtime.PortInUse):
        core.start()
    started = _started_loops(core)
    # the stub brain and scripted verifier/reviewer leave the planner and verify workers unstarted
    assert len(started) == len(LOOP_NAMES) - 2
    assert [w for w in started if w.join(5)] == []           # no thread left behind
    assert core.db is None and core.api is None and core.lock is None
    assert seams.lock.released == 1 and seams.written == []
    assert core._log_handler is None and _no_rotating_log_handler()


def test_a_failure_before_any_worker_closes_the_database_and_releases_the_lock(seams, monkeypatch):
    # runtime.py:444 `self.local = self._ensure_local_token()` runs after the database
    # opens (436) and before any loop starts. A failure there must close that database
    # again; a leaked writer keeps the database file locked for the next Core.
    def unreadable(self):
        raise RuntimeError('local token file unreadable')
    monkeypatch.setattr(runtime.Core, '_ensure_local_token', unreadable)
    core = _core()
    with pytest.raises(RuntimeError, match='unreadable'):
        core.start()
    assert core.db is None and core.loop is None and core.world is None
    assert seams.lock.released == 1 and seams.written == [] and _no_rotating_log_handler()


def test_a_cleanup_that_fails_does_not_hide_why_the_start_failed(seams, monkeypatch):
    def unreadable(self):
        raise RuntimeError('local token file unreadable')
    monkeypatch.setattr(runtime.Core, '_ensure_local_token', unreadable)
    core = _core()
    real = core.stop

    def stop():
        real()
        raise RuntimeError('rig: the cleanup broke')
    monkeypatch.setattr(core, 'stop', stop)
    with pytest.raises(RuntimeError, match='unreadable'):
        core.start()


def test_a_rival_holder_is_refused_before_any_log_or_core_json_is_touched(monkeypatch):
    # runtime.py:422-427: a LockHeld from acquire is the one failure stop() must not
    # clean up after. The rival's core.json and lock are not ours; removing them would
    # hide a live Core from every CLI probe.
    def held(retry_s=2.0):
        raise discovery.LockHeld('core.lock')
    monkeypatch.setattr(runtime.discovery, 'acquire', held)
    monkeypatch.setattr(runtime.discovery, 'remove_core_json',
                        lambda: pytest.fail('removed a rival core.json'))
    monkeypatch.setattr(runtime.Core, '_open_log', lambda self: pytest.fail('opened the log'))
    core = runtime.Core(port=7337)
    with pytest.raises(discovery.LockHeld):
        core.start()
    assert core.lock is None and core.db is None and core._done.is_set()


def test_a_refused_start_gives_back_the_lock_and_never_opens_the_database(seams, monkeypatch):
    # runtime.py:431-433: the loose-token refusal comes after the lock is taken (423),
    # so the refusal must release it, or the home stays locked by a Core that never ran.
    monkeypatch.setattr(runtime.discovery, 'token_protection',
                        lambda: (False, 'the local token file is group-readable'))
    monkeypatch.setattr(runtime, 'Database',
                        SimpleNamespace(open=lambda *a, **k: pytest.fail('opened the database')))
    core = _core()
    with pytest.raises(runtime.RefuseStart, match='group-readable'):
        core.start()
    assert seams.lock.released == 1 and core.lock is None and core.db is None
    assert core._log_handler is None and _no_rotating_log_handler()


def test_stop_before_start_is_a_quiet_no_op_and_a_never_started_loop_joins_at_once(monkeypatch):
    # runtime.py:640-703 with nothing started: every `if x is not None` guard is the
    # branch under test. A stop that raised here would turn a failed start into a
    # second, hidden error; a join that waited would hang shutdown.
    removed = []
    monkeypatch.setattr(runtime.discovery, 'remove_core_json', lambda: removed.append(1))
    core = _core()
    core.stop()
    core.stop()
    assert removed == [] and core.wait() == 0
    idle = runtime.ExecLoop(SimpleNamespace(booted=False, _procs={}), db=None)
    idle.stop()
    assert idle.join(0.1) is False and idle.state == 'starting'


def test_the_launch_url_mints_for_the_local_principal_and_keeps_the_code_in_the_fragment():
    # runtime.py:619-623: the grant defaults to LAUNCH_SCOPES (read-only for a browser)
    # and run(open_browser=True) asks for LOCAL_SCOPES explicitly. A swapped default
    # would hand every browser launch the full local grant.
    minted = []

    class Mint:
        def mint(self, principal_id, device_id, scopes=None, supersede=None):
            minted.append((principal_id, device_id, scopes))
            return 'CODE'
    core = object.__new__(runtime.Core)
    core.local = {'principal_id': 'prn_1', 'device_id': 'dev_1'}
    core.api = SimpleNamespace(launch=Mint(), origin=SimpleNamespace(origin='http://127.0.0.1:7337'))
    assert core.launch_url() == 'http://127.0.0.1:7337/#launch=CODE'
    assert core.launch_url(auth.LOCAL_SCOPES) == 'http://127.0.0.1:7337/#launch=CODE'
    assert minted == [('prn_1', 'dev_1', auth.LAUNCH_SCOPES), ('prn_1', 'dev_1', auth.LOCAL_SCOPES)]


def test_remote_hosts_are_normalised_and_a_malformed_one_fails_before_the_lock(monkeypatch):
    # runtime.py:404 runs in __init__, before start() takes the lock. A bad host must
    # fail there, so no lock or database is ever opened for a config that cannot run.
    monkeypatch.setattr(runtime.discovery, 'acquire',
                        lambda retry_s=2.0: pytest.fail('took the lock for a bad config'))
    core = runtime.Core(remote_hosts=(' Pc.Tailnet.TS.net:443 ',))
    assert core.remote_hosts == ('pc.tailnet.ts.net',)    # a browser never sends :443
    with pytest.raises(ValueError, match='DNS name'):
        runtime.Core(remote_hosts=('10.0.0.1',))


def test_a_session_sweep_that_raises_is_logged_and_never_stops_core_starting(seams, monkeypatch,
                                                                              caplog):
    # runtime.py:527-530: the sweep is swallowed on purpose ("never a reason not to
    # start"). Re-raising it would leave a Core that cannot start after one bad session
    # row; the full start and stop below also prove the lock and core.json come back.
    def boom(self):
        raise RuntimeError('sessions store unreadable')
    monkeypatch.setattr(SessionService, 'sweep', boom)
    monkeypatch.setattr(runtime.server, 'Server', _Server)
    core = _core()
    with caplog.at_level(logging.ERROR, logger='archeus.core'):
        core.start()
    try:
        assert core.server is not None and core.api is not None
        assert seams.written and seams.written[0]['port'] == 7337
        assert 'the session sweep failed' in caplog.text
    finally:
        core.stop()
    assert core.db is None and core.lock is None
    assert seams.lock.released == 1 and seams.removed == [1] and _no_rotating_log_handler()


def test_a_browser_step_that_raises_still_stops_the_core(monkeypatch):
    # runtime.py:737-741 is the only place run() stops the Core it started. The step
    # above it is outside that try, so a raise skips the stop the docstring of stop()
    # and test_run_stops_cleanly_and_returns_the_core_exit_code both require.
    import webbrowser
    actions = []

    class Fake:
        def __init__(self, *, port, ports, remote_hosts):
            self.warning = None

        def start(self):
            actions.append('start')

        def launch_url(self, scopes):
            return 'http://127.0.0.1:7337/#launch=x'

        def wait(self):
            actions.append('wait')
            return 0

        def stop(self):
            actions.append('stop')
    monkeypatch.setattr(runtime, 'Core', Fake)

    def refuse(url, *a, **k):
        raise OSError('the browser refused')
    monkeypatch.setattr(webbrowser, 'open', refuse)
    with pytest.raises(OSError):
        runtime.run(port=7337, open_browser=True, out=io.StringIO(), err=io.StringIO())
    assert actions[-1] == 'stop'
