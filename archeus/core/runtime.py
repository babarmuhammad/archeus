"""The Core process (p3.5b design gate §3 D4, §5, §7): the one writer and the
one engine for a home, reachable over HTTP.

Start, in this order; stop in the reverse:

    1 take run/core.lock (another holder: refuse, touching nothing else)
    2 open the database (starts the writer thread)
    3 ensure the local token (run/local-token, hash in `tokens`)
    4 start the engine thread: the boot reconciliation sweep, then the loop
    5 start the world thread: the inspection sweep, then the loop (P4)
    6 bind HTTP on 127.0.0.1:<port>
    7 write run/core.json

One Engine per Core, built here and only here (and by the in-process judge
binding, which takes the same lock). It is never re-created inside a process:
a new instance treats every execution the old one started as an orphan and
kills it — adoption is P11's. The engine loop steps every mission that is not
settled; a step that changed nothing PARKS the mission at its version, and a
parked mission is stepped again only once some command has moved it. A lost
race with an HTTP command (IllegalTrigger, GuardFailed, VersionConflict) is
logged and skipped; any other exception fails Core (exit 3). Nothing here
runs inside a transaction: every change is one writer command.

The intent worker (P7, `archeus-intent`) reads every user message: the
control grammar, else one brain call through `archeus_call`, applied by one
command. It is the knowledge worker's shape and shares its OwnCalls.

The planning worker (P8, `archeus-plan`) runs one planning round per event
that starts one: one planner call through `archeus_call`, recorded by one
command. It runs only when no stub brain is given — one planner per Core.

The world worker (P4) is the same shape: one per Core, a failing repository is
a FAILED inspection, and any other exception fails Core (exit 3). It passes
every WORLD_POLL_S seconds, on every commit, and whenever `pending()` finds
due work (a health check does), so nothing waits a poll interval to be seen.
"""

import logging
import logging.handlers
import os
import signal
import sys
import threading
import time
from dataclasses import dataclass, field

from claude_sessions import proc

from ..api import auth, server
from ..version import VERSION
from ..harnesses.registry import AdapterRegistry
from ..infra import discovery, paths
from ..infra.db import Database
from ..infra.eventlog import outbox
from . import engine, ports as P
from .application import commands, errors, queries, work
from ..harnesses.calls import real_callers
from .calls import OwnCalls
from .domain.values import Ref
from .application.conversation import Conversations
from .knowledge.passes import Passes
from .knowledge.worker import Knowledge
from .missions.intent import Intents
from .automation.worker import Automations
from .application.planning import Planning
from .planning.worker import Planner
from .world.worker import World, WORLD_POLL_S
from .application.authorization import Authorization
from .application.resources import ResourceRouter, Resources
from .routing.usage import LegacyUsageFeed
from .policy.engine import PolicyEngine
from .policy.worker import Expiry

DEFAULT_PORT = 7337
IDLE_S = 1.0
QUIESCE_S = 10.0            # how long a stop waits, in all, for the workers that admit work (PV-20 on)
LOG_BYTES, LOG_BACKUPS = 5 * 1024 * 1024, 3     # core.log: 5 MB, three old files (P21 D8)

log = logging.getLogger('archeus.core')


class PortInUse(OSError):
    pass


class RefuseStart(RuntimeError):
    """A condition Core will not start under (loose token permissions)."""


@dataclass
class Ports:
    """The ports Core runs on. The policy is the real engine (P9, D20) and the
    router the real resource router (P10), over `usage`, the usage feed.
    `verifier` and `reviewer` None are the verification worker (P13, D15): a
    stub port makes the engine verify or review instead. `executors` are the
    execution adapters (P11, p11-design-gate §23): None is the real ones (Claude
    Code, behind the P9 registry gate, ADR-0021 terms and P10's enforcement
    step); a test passes `[FakeHarness()]`."""
    policy: object = field(default_factory=PolicyEngine)
    # None: the planning worker plans through `archeus_call` (P8, D5); a stub
    # `plan.v1` port makes the engine plan instead (the P3.5 tests)
    brain: object = None
    verifier: object = None
    reviewer: object = None
    # P10: the provider usage the router reads (the legacy poller for Claude
    # Code accounts; a test passes a FakeUsageFeed)
    usage: object = field(default_factory=LegacyUsageFeed)
    scenarios: dict = field(default_factory=dict)
    # Archeus's own calls (P6, ADR-0022): the adapters offered for them (None:
    # the real ones, each gated by ADR-0021) and the own-call preference.
    callers: list = None
    preference: object = field(default_factory=P.LegacyOwnCallPreference)
    executors: list = None
    # P12: the session adapters (p12-design-gate §13.3); None is the real ones
    # (Claude Code, pi), a test passes fakes. Nothing is launched but on request.
    sessions: list = None
    # where a user's session terminal is opened (anything with `open_terminal`);
    # None is the local node. A test passes a recorder: nothing is opened.
    terminal: object = None

    @property
    def stub(self):
        return getattr(self.policy, 'is_stub', True) is not False


class EngineLoop:
    def __init__(self, eng, db, *, idle_s=IDLE_S, on_fail=None, on_booted=lambda: None):
        self.engine, self.db, self.idle_s, self.on_fail = eng, db, idle_s, on_fail
        self.on_booted = on_booted
        self.state, self.observed_seq, self.parked, self.wake = 'starting', 0, {}, {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name='archeus-engine', daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        """Signal the loop. Never waits: a step may be waiting for a child
        process, which is detached and reconciled by the next Core (§5.4)."""
        self._stop.set()
        self.db.writer.wake()

    def join(self, timeout):
        if self._thread.is_alive():
            self._thread.join(timeout)
        return self._thread.is_alive()

    def status(self):
        return {'state': self.state, 'observed_seq': self.observed_seq,
                'parked': len(self.parked)}

    def _run(self):
        try:
            self.state = 'reconciling'
            done = self.engine.reconcile_orphans()
            self.on_booted()
            if done:
                log.info('reconciled %d orphan execution(s)', len(done))
            self.state = 'running'
            while not self._stop.is_set():
                self._pass()
            self.state = 'stopped'
        except errors.WriterClosed:
            self.state = 'stopped'
            if not self._stop.is_set():
                self._failed()
        except Exception:
            if self._stop.is_set():
                self.state = 'stopped'
                log.exception('the engine thread crashed while Core was stopping')
            else:
                self._failed()

    def _failed(self):
        self.state = 'failed'
        log.exception('the engine thread failed; Core stops (exit 3)')
        if self.on_fail:
            self.on_fail()

    def _pass(self):
        writer = self.db.writer
        seen = writer.commit_count
        with self.db.read() as conn:
            head = outbox.head(conn)
            # parked on the mission's version AND its tasks' and executions'
            # (P11 D28): an execution ending must wake the mission it belongs to
            # higher priority first (P19.5): the mission stepped first takes
            # contended capacity first; oldest first among equals, as before
            live = [(m['id'], (m['version'], _stamp(conn, m['id'])))
                    for m in sorted(queries.list_missions(conn),
                                    key=lambda m: -m['priority'])
                    if m['state'] not in engine.SETTLED]
        progressed, now = False, time.time()
        for mid, version in live:
            if self._stop.is_set():
                return
            # O7 (T-106): a task waiting out a failed start or an open breaker
            # moves nothing when its wait ends, so its mission wakes at that time
            due = self.wake.get(mid)
            if self.parked.get(mid) == version and not (due and now >= due):
                continue
            # `running` only while a mission is stepped: a pass that re-reads
            # parked missions and finds nothing to do is still idle (health
            # sampled it as running on one idle wake-up in five once P7 added
            # a worker thread). The idle signal stays safe: `observed_seq`
            # moves only at the end of a pass, so an unseen commit is not idle.
            self.state = 'running'
            try:
                out = self.engine.step(mid)
            except errors.LOST_RACE as e:
                # a command moved the mission between our read and our fire;
                # the guards refused the stale move. Parked at the version we
                # read: stepped again only if it moves, so a refusal that is
                # really a bug cannot spin
                log.info('engine lost a race on %s: %s', mid, e)
                self.parked[mid] = version
                self.wake.pop(mid, None)
                continue
            if out['changed']:
                progressed = True
                self.parked.pop(mid, None)
                self.wake.pop(mid, None)
            else:
                self.parked[mid] = version
                self.wake[mid] = out.get('wake_at')
        ids = {m for m, _v in live}
        self.parked = {m: v for m, v in self.parked.items() if m in ids}
        self.wake = {m: w for m, w in self.wake.items() if m in self.parked and w}
        if progressed:
            return
        self.observed_seq, self.state = head, 'idle'
        due = min(self.wake.values(), default=None)
        writer.wait_commit(seen, self.idle_s if due is None else
                           max(0.0, min(self.idle_s, due - time.time())), until=self._stop.is_set)


def _stamp(conn, mission_id):
    """What wakes a parked mission besides its own version: its tasks and
    executions (P11 D28), and its verifications and reviews (P13 — a criterion
    recorded by the verification worker moves no task, yet the mission's
    `advance` must judge it)."""
    rows_ = [conn.execute('SELECT COUNT(*), COALESCE(SUM(version), 0) FROM %s '
                          'WHERE mission_id = ?' % t, (mission_id,)).fetchone()
             for t in ('tasks', 'executions', 'reviews')]
    rows_.append(conn.execute(
        'SELECT COUNT(*), COALESCE(SUM(v.version), 0) FROM verifications v '
        'JOIN plans p ON p.id = v.plan_id WHERE p.mission_id = ?', (mission_id,)).fetchone())
    return tuple(rows_)


def paths_disarmed():
    return paths.sentinel_present(paths.stop_sentinel())


def real_executors():
    """The execution adapters a Core offers when its ports name none (P11)."""
    from ..harnesses.claude_code.adapter import ClaudeCodeAdapter
    return [ClaudeCodeAdapter()]


class ExecLoop:
    """`archeus-exec` (P11): the execution manager's pass, every EXEC_S, once
    the engine's boot sweep has adopted or reconciled what a previous Core left.
    A pass never waits for a process."""
    EXEC_S = 0.05

    def __init__(self, manager, db, *, on_fail=None):
        self.manager, self.db, self.on_fail = manager, db, on_fail
        self.state, self.observed_seq = 'starting', 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name='archeus-exec', daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def join(self, timeout):
        if self._thread.is_alive():
            self._thread.join(timeout)
        return self._thread.is_alive()

    def status(self):
        """`live`: processes being watched — work that advances on its own."""
        return {'state': self.state, 'live': len(self.manager._procs),
                'observed_seq': self.observed_seq}

    def _run(self):
        try:
            while not self.manager.booted and not self._stop.is_set():
                time.sleep(self.EXEC_S)
            while not self._stop.is_set():
                with self.db.read() as conn:
                    head = outbox.head(conn)
                # `running` for the whole tick: collecting an exited process
                # forgets it before its end commits, so an `idle` left over from
                # the last tick would read as "nothing advances" (G01)
                self.state = 'running'
                if not self.manager.tick():
                    self.state, self.observed_seq = 'idle', head
                    self._stop.wait(self.EXEC_S)
            self.state = 'stopped'
        except errors.WriterClosed:
            self.state = 'stopped'
            if not self._stop.is_set():
                log.warning('the execution thread found the database writer closed; '
                            'Core stops (exit 3)')
                if self.on_fail:
                    self.on_fail()
        except Exception:
            if self._stop.is_set():
                self.state = 'stopped'
                log.exception('the execution thread crashed while Core was stopping')
                return
            self.state = 'failed'
            log.exception('the execution thread failed; Core stops (exit 3)')
            if self.on_fail:
                self.on_fail()


class WorldLoop:
    """A worker thread: the boot sweep, then passes — `archeus-world` (P4),
    `archeus-knowledge` (P6) and `archeus-intent` (P7). It waits on the writer's commit notification with
    the poll interval as its timeout, and `wake()` (called by the worker's
    `pending()` when it finds due work) ends a wait early."""

    def __init__(self, world, db, *, poll_s=WORLD_POLL_S, on_fail=None, name='archeus-world'):
        self.world, self.db, self.poll_s, self.on_fail = world, db, poll_s, on_fail
        self.name, self.state = name, 'starting'
        self._stop, self._wake = threading.Event(), threading.Event()
        world.on_wake = self.wake
        world.stopping = self._stop.is_set
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)

    def start(self):
        self._thread.start()

    def wake(self):
        self._wake.set()
        self.db.writer.wake()

    def stop(self):
        self._stop.set()
        self.db.writer.wake()

    def join(self, timeout):
        if self._thread.is_alive():
            self._thread.join(timeout)
        return self._thread.is_alive()

    def status(self):
        pending = self.world.pending() if self.state in ('idle', 'running') else 0
        out = {'state': self.state, 'pending': pending}
        if hasattr(self.world, 'detail') and self.state in ('idle', 'running'):
            out.update(self.world.detail())     # P14: held and quarantined events
        return out

    def _run(self):
        try:
            self.state = 'reconciling'
            swept = self.world.sweep()
            if swept:
                log.info('%s: failed %d item(s) a previous Core left running', self.name,
                         len(swept))
            while not self._stop.is_set():
                seen = self.db.writer.commit_count
                self.state = 'running'
                if self.world.pass_once()['changed']:
                    continue
                self.state = 'idle'
                self.db.writer.wait_commit(
                    seen, self.poll_s, until=lambda: self._stop.is_set() or self._wake.is_set())
                self._wake.clear()
            self.state = 'stopped'
        except errors.WriterClosed:
            self.state = 'stopped'
            if not self._stop.is_set():
                self._failed()
        except Exception:
            if self._stop.is_set():
                self.state = 'stopped'
                log.exception('the %s thread crashed while Core was stopping', self.name)
            else:
                self._failed()

    def _failed(self):
        self.state = 'failed'
        log.exception('the %s thread failed; Core stops (exit 3)', self.name)
        if self.on_fail:
            self.on_fail()


class Core:
    def __init__(self, *, port=DEFAULT_PORT, ports=None, heartbeat_s=15.0, idle_s=IDLE_S,
                 launch_clock=time.monotonic, lock_retry_s=2.0, static_dir=server.STATIC_DIR,
                 world_poll_s=WORLD_POLL_S, remote_hosts=(), pv20=None):
        self.pv20 = pv20
        self.port, self.ports = port, ports or Ports()
        # P15: the tunnel hosts the user enabled (p15-design-gate §8.2); none by default
        self.remote_hosts = tuple(auth.remote_host(h) for h in remote_hosts)
        self.heartbeat_s, self.idle_s = heartbeat_s, idle_s
        self.launch_clock, self.lock_retry_s = launch_clock, lock_retry_s
        self.static_dir, self.world_poll_s = static_dir, world_poll_s
        self.lock = self.db = self.loop = self.world = self.api = self.server = None
        self.knowledge = self.intent = self.plan = self.policy = self.verify = None
        self.automation = self.metrics = None
        self.exec = self.manager = None
        self.warning = None
        self.exit_code = 0
        self._done = threading.Event()
        self._log_handler = None

    # ── start ──

    def start(self):
        if self.pv20 is not None and self.pv20.closed:
            raise RefuseStart('PV-20 activation is closed')
        try:
            lock = discovery.acquire(self.lock_retry_s)
        except BaseException:
            if self.lock is None:       # a running Core holds core.lock: its live state is not ours to undo
                try:
                    self.stop()
                except Exception:
                    log.exception('cleanup after a refused lock did not finish')
            raise
        self.lock = lock
        if self.pv20 is not None:
            self.pv20.lock_held = True
        try:
            self._start()
        except BaseException:
            try:
                self.stop()
            except Exception:
                log.exception('cleanup after a failed start did not finish')
            raise
        return self

    def _start(self):
        ok, self.warning = discovery.token_protection()
        if not ok:
            raise RefuseStart(self.warning)
        self._open_log()
        self.started_at = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        self.db = Database.open()
        with self.db.read() as conn:
            self.schema = conn.execute('PRAGMA user_version').fetchone()[0]
            system = queries.system_principal(conn)
        if system is None:
            system = self.db.writer.execute(commands.register_principal, {
                'kind': 'system', 'scopes': ('system',)})['id']
        self.system = Ref('system', system)
        self.local = self._ensure_local_token()
        if self.warning:
            log.warning(self.warning)

        self.missions = commands.Missions(policy=self.ports.policy)
        registry = AdapterRegistry(self.ports.policy)
        for adapter in (real_executors() if self.ports.executors is None
                        else self.ports.executors):
            registry.register(adapter)
        callers = self.ports.callers
        self.callers = real_callers() if callers is None else callers
        self.db.writer.live = (registry, self.callers)
        eng = engine.Engine(
            self.db, actor=self.system,
            work=work.Work(missions=self.missions,
                           router=ResourceRouter(registry, self.ports.usage,
                                                 switches=self.pv20_bundle)),
            brain=self.ports.brain, registry=registry, verifier=self.ports.verifier,
            reviewer=self.ports.reviewer, scenarios=self.ports.scenarios,
            usage=self.ports.usage, pv20=self.pv20)
        self.manager = eng.manager
        from .sessions.service import SessionService
        from ..harnesses.sessions import real_session_adapters
        from ..node.local import LocalNode
        self.sessions = SessionService(
            self.db, system=self.system,
            node=LocalNode() if self.ports.terminal is None else self.ports.terminal,
            adapters=real_session_adapters() if self.ports.sessions is None
            else self.ports.sessions)
        self.manager.sessions = self.sessions      # before the pass that reads it
        self.loop = EngineLoop(eng, self.db, idle_s=self.idle_s, on_fail=self._engine_failed,
                               on_booted=self._booted)
        self.loop.start()
        self.exec = ExecLoop(eng.manager, self.db, on_fail=self._engine_failed)
        self.exec.start()
        self.world = WorldLoop(World(self.db, actor=self.system), self.db,
                               poll_s=self.world_poll_s, on_fail=self._engine_failed)
        self.world.start()
        own = OwnCalls(self.db, actor=self.system, callers=self.callers,
                       preference=self.ports.preference, usage=self.ports.usage)
        self.knowledge = WorldLoop(Knowledge(self.db, actor=self.system,
                                             passes=Passes(self.db, actor=self.system,
                                                           calls=own)),
                                   self.db, poll_s=self.world_poll_s,
                                   on_fail=self._engine_failed, name='archeus-knowledge')
        self.knowledge.start()
        self.conversations = Conversations(missions=self.missions,
                                           harnesses=lambda: set(registry.ids()))
        self.intent = WorldLoop(Intents(self.db, actor=self.system, calls=own,
                                        conversations=self.conversations,
                                        after='knowledge'),
                                self.db, poll_s=self.world_poll_s,
                                on_fail=self._engine_failed, name='archeus-intent')
        self.intent.start()
        if self.ports.brain is None:        # one planner: the worker, or the stub engine
            self.plan = WorldLoop(Planner(self.db, actor=self.system, calls=own,
                                          planning=Planning(work=eng.work)),
                                  self.db, poll_s=self.world_poll_s,
                                  on_fail=self._engine_failed, name='archeus-plan')
            self.plan.start()
        if self.ports.verifier is None or self.ports.reviewer is None:
            from .verification.worker import VerifyWorker
            self.verify = WorldLoop(
                VerifyWorker(self.db, actor=self.system, missions=self.missions,
                             calls=own if self.ports.reviewer is None else None,
                             verify=self.ports.verifier is None,
                             node=self.pv20.node if self.pv20 is not None else None,
                             booted=lambda: self.manager.booted,
                             switches=self.pv20_bundle),
                self.db, poll_s=self.world_poll_s, on_fail=self._engine_failed,
                name='archeus-verify')
            self.verify.start()

        self.policy = WorldLoop(Expiry(self.db, actor=self.system), self.db,
                                poll_s=self.world_poll_s, on_fail=self._engine_failed,
                                name='archeus-policy')
        self.policy.start()
        # P14: the automation consumer asks for missions; the loop above runs them
        self.automation = WorldLoop(Automations(self.db, actor=self.system), self.db,
                                    poll_s=self.world_poll_s, on_fail=self._engine_failed,
                                    name='archeus-automation')
        self.automation.start()
        from .metrics import Metrics       # P21 D2: one row per finished day
        self.metrics = WorldLoop(Metrics(self.db), self.db, poll_s=self.world_poll_s,
                                 on_fail=self._engine_failed, name='archeus-metrics')
        self.metrics.start()
        try:        # D21: a launch a previous Core was asked for is expired, never replayed
            self.sessions.sweep()
        except Exception:                           # never a reason not to start
            log.exception('the session sweep failed')
        self.api = server.Api(db=self.db, missions=self.missions,
                              authorization=Authorization(missions=self.missions),
                              resources=Resources(registry=registry, callers=self.callers),
                              conversations=self.conversations, sessions=self.sessions,
                              port=self.port,
                              health=self.health, version=VERSION,
                              schedule_faults=self.automation.world.quarantined_schedules,
                              heartbeat_s=self.heartbeat_s, launch_clock=self.launch_clock,
                              static_dir=self.static_dir, remote_hosts=self.remote_hosts,
                              **self.pv20_api_options())
        try:
            self.server = server.Server(self.api, self.port)
        except OSError as e:
            raise PortInUse('port %d is in use (%s)' % (self.port, e)) from e
        threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.2},
                         name='archeus-http', daemon=True).start()
        discovery.write_core_json({
            'pid': os.getpid(), 'create_time': proc.process_create_time(os.getpid()),
            'port': self.port, 'started_at': self.started_at, 'version': VERSION,
            'schema': self.schema})
        log.info('Core started on 127.0.0.1:%d (pid %d)', self.port, os.getpid())

    @property
    def pv20_switches(self):
        from ..node.pv20_switches import Pv20Switches
        if self.pv20 is None or self.pv20.closed:
            return Pv20Switches()
        return self.pv20.switches

    @property
    def pv20_bundle(self):
        return None if self.pv20 is None else self.pv20.switches

    def pv20_api_options(self):
        if self.pv20 is None:
            return {}
        return {'origin_enforcement_enabled': self.pv20.switches.origin_enforcement,
                'origin_backend': self.pv20.backend, 'origin_registry': self.pv20.registry}

    def _open_log(self):
        logs = os.path.join(paths.archeus_home(), 'logs')
        os.makedirs(logs, exist_ok=True)
        # P21 D8: rotated, so a long-lived Core never grows one unbounded file
        self._log_handler = logging.handlers.RotatingFileHandler(
            os.path.join(logs, 'core.log'), maxBytes=LOG_BYTES, backupCount=LOG_BACKUPS,
            encoding='utf-8')
        self._log_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        log.addHandler(self._log_handler)
        log.setLevel(logging.INFO)

    def _ensure_local_token(self):
        """The CLI's credential: kept while its hash is live, re-minted when it
        is missing, revoked or expired. Returns {token, principal_id, device_id}."""
        token = discovery.read_local_token()
        if token:
            h = auth.token_hash(token)
            with self.db.read() as conn:
                cred = queries.credential(conn, h)
            if auth.live(cred, h):
                return {'token': token, 'principal_id': cred['principal_id'],
                        'device_id': cred['device_id']}
        token = auth.new_token()
        out = self.db.writer.execute(commands.register_device, {
            'actor': self.system, 'name': 'local', 'platform': 'tui',
            'token_hash': auth.token_hash(token), 'scopes': list(auth.LOCAL_SCOPES)})
        discovery.write_local_token(token)
        return {'token': token, 'principal_id': out['principal_id'],
                'device_id': out['device_id']}

    def health(self):
        return {'core': {'pid': os.getpid(), 'started_at': self.started_at,
                         'version': VERSION, 'schema': self.schema,
                         'ports': 'stub' if self.ports.stub else 'real'},
                'engine': self.loop.status(), 'world': self.world.status(),
                'exec': self.exec.status(), 'armed': not paths_disarmed(),
                'knowledge': self.knowledge.status(), 'intent': self.intent.status(),
                # a worker that was never started is stopped: Health must not call it idle
                'plan': self.plan.status() if self.plan is not None
                else {'state': 'stopped', 'pending': 0},
                'policy': self.policy.status() if self.policy is not None
                else {'state': 'stopped', 'pending': 0},
                'verify': self.verify.status() if self.verify is not None
                else {'state': 'stopped', 'pending': 0},
                'automation': self.automation.status() if self.automation is not None
                else {'state': 'stopped', 'pending': 0},
                'metrics': self.metrics.status() if self.metrics is not None
                else {'state': 'stopped', 'pending': 0}}

    def launch_url(self, scopes=auth.LAUNCH_SCOPES):
        """A fresh launch code in the URL fragment (never sent to the server).
        *scopes* is the grant (p16-design-gate D2): the local token holds every scope."""
        code = self.api.launch.mint(self.local['principal_id'], self.local['device_id'], scopes)
        return '%s/#launch=%s' % (self.api.origin.origin, code)

    # ── stop ──

    def _booted(self):
        if self.verify is not None:     # a confined check held for the sweep is due now
            self.verify.wake()

    def _engine_failed(self):
        self.exit_code = 3
        self._done.set()

    def request_stop(self):
        self._done.set()

    def wait(self):
        """Block until a stop is requested or the engine fails; the exit code."""
        while not self._done.wait(0.5):      # a timeout keeps Ctrl+C deliverable
            pass
        return self.exit_code

    def stop(self, *, drain=True):
        """Reverse order (§5.4). drain=False is the in-process stand-in for a
        kill: queued commands are dropped, not run."""
        if self.api is not None:
            self.api.stopping = True
            self.api.sse.close_all()
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
        if self.metrics is not None:
            self.metrics.stop()
        if self.automation is not None:
            self.automation.stop()
        if self.policy is not None:
            self.policy.stop()
        if self.plan is not None:
            self.plan.stop()
        if self.verify is not None:
            self.verify.stop()
        if self.intent is not None:
            self.intent.stop()
        if self.knowledge is not None:
            self.knowledge.stop()
        if self.world is not None:
            self.world.stop()
        if self.exec is not None:
            self.exec.stop()
        if self.loop is not None:
            self.loop.stop()
        closing = None
        end = time.monotonic() + QUIESCE_S
        if self.pv20 is not None:
            # nothing new is admitted while the workers finish: a dispatch in flight is
            # refused at the broker or the isolation authority, and a confined check
            # ends at its next poll. The workloads Core holds end only once the workers
            # are joined, so the execution worker never reads that kill as a process ending
            try:
                self.pv20.quiesce(deadline=end)
            except Exception as error:
                closing = error
        # every worker that writes or holds the engine ends before the database closes: a
        # pass cut short by the close loses the writes it had not yet submitted
        for worker in (self.world, self.knowledge, self.intent, self.plan, self.policy,
                       self.automation, self.metrics, self.exec, self.verify, self.loop):
            if worker is not None and worker.join(max(0.0, end - time.monotonic())):
                log.warning('%s did not stop within %gs', type(worker).__name__, QUIESCE_S)
        if self.pv20 is not None:
            try:
                self.pv20.close()
            except Exception as error:
                closing = closing or error
        if self.db is not None:
            self.db.close(drain=drain)
            self.db = None
        if self.lock is not None:
            discovery.remove_core_json()        # ours, or stale: we hold the lock
            self.lock.release()
            self.lock = None
        if self._log_handler is not None:
            log.removeHandler(self._log_handler)
            self._log_handler.close()
            self._log_handler = None
        self.api = None
        self._done.set()
        if closing is not None:
            raise closing


def run(*, port=DEFAULT_PORT, ports=None, open_browser=False, out=None, err=None,
        remote_hosts=()):
    """`archeus core` in the foreground. Exit codes: 0 stopped cleanly, 1
    another Core holds the lock (or Core refused to start), 2 the port is in
    use, 3 the engine or the world worker failed."""
    out, err = out or sys.stdout, err or sys.stderr
    core = Core(port=port, ports=ports, remote_hosts=remote_hosts)
    try:
        core.start()
    except discovery.LockHeld:
        info = discovery.read_core_json() or {}
        print('Core is already running (pid %s, port %s)'
              % (info.get('pid', '?'), info.get('port', '?')), file=err)
        return 1
    except PortInUse:
        print('port %d is in use: another program is listening on 127.0.0.1:%d; stop it, '
              'then run `archeus core` again' % (port, port), file=err)
        return 2
    except RefuseStart as e:
        print('Core will not start: %s' % e, file=err)
        return 1
    code = 0
    try:
        # inside the try: Core is started, so a banner the console cannot encode
        # (cp1252 stdout, em dash) must still reach core.stop() and release the lock
        print('Archeus Core on http://127.0.0.1:%d (pid %d) — Ctrl+C stops it'
              % (port, os.getpid()), file=out, flush=True)
        if core.warning:
            print('warning: %s' % core.warning, file=err)
        if open_browser:
            import webbrowser
            webbrowser.open(core.launch_url(auth.LOCAL_SCOPES))   # D2: the user at this machine
        for name in ('SIGTERM', 'SIGBREAK'):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), lambda *_: core.request_stop())
        code = core.wait()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            core.stop()
        except Exception:       # a failed teardown must not replace the exit code
            log.exception('Core teardown failed')
    return code
