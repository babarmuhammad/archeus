import errno
import functools
import logging
import os
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from dataclasses import dataclass

from ..api import origin
from ..node import appcontainer_boundary, attest, isolation, local, mxc_heartbeat
from ..node import mxc_ledger, mxc_watchdog_host, origin_native, pipe_transport, relay_build
from ..node.origin_windows import WindowsOriginBackend
from ..node.pv20_switches import Pv20Switches

log = logging.getLogger(__name__)

_lock = threading.Lock()
_claimed = set()


class ActivationRefused(RuntimeError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class NativeBindings:
    """start_host owns a separate host process and returns ready()/close(); close joins
    its exit. A constructor that raises must release its own partial native resources.

    `appcontainer` builds the boundary's bindings, `writer` the writer of access entries,
    `open_pair` is appcontainer_pipe's and `relay` relay_build's `relay_program`. None of
    those four has a default: nothing native is reached by leaving one out.
    """
    identity_reader: object
    terminate: object
    engage_sentinel: object
    start_host: object
    origin_api: object = origin_native.Win32OriginApi
    jobs: object = None
    appcontainer: object = None
    writer: object = None
    open_pair: object = None
    relay: object = None


class Activation:
    """Core.stop calls quiesce(), joins the workers that admit work, then close(). close()
    ends it in the order its parts were registered, last first: the broker (every grant
    revoked, no new one issued), the Jobs Core still holds, the access entries of runs
    that are over, then the watchdog host and the private directory. Those entries are a
    Core's to remove only if it held core.lock (`Core.start` says so): without it they may
    be a running Core's."""

    def __init__(self, *, switches, node, broker, host, backend, registry, resources):
        self.switches, self.node, self.broker = switches, node, broker
        self.host, self.backend, self.registry = host, backend, registry
        self.resources = resources
        self.closed = self.lock_held = False

    def quiesce(self, *, deadline=None):
        """Close isolation admission before draining the broker and workers."""
        try:
            self.node.isolation.close_admission(deadline=deadline)
        finally:
            self.broker.close(deadline=deadline)

    def close(self):
        self.closed = True
        self.resources.close()


def _dispose(node):
    """Every Job Core still holds, closed by Core (kill-on-close) and not left to the
    watchdog that goes next; one that will not close does not keep the others. The
    identity and its record stay (owner decision 117): an execution paused when Core
    stops resumes under them after a restart, and the next Core's sweep reclaims those
    of an execution that is no longer live."""
    if node is None:
        return
    first = None
    for execution_id in node.isolation.held_jobs():
        try:
            node.isolation.fence(execution_id, wait=0)
        except Exception as error:
            log.exception('PV-20 close could not close the Job of %s', execution_id)
            first = first or error
    if first is not None:
        raise first


def _remove_owed_entries(activation):
    if activation is not None and activation.lock_held:
        activation.node.isolation.release_ended_grants()


def _rollback(resources):
    try:
        resources.close()
    except Exception:
        log.exception('PV-20 rollback could not close a part')


def _remove_empty(root):
    try:
        os.rmdir(root)
    except OSError as error:
        if error.errno not in (errno.ENOTEMPTY, errno.EEXIST):
            raise


def activate_pv20(*, ledger_dir, authorize, plan, bindings=None, broker_options, core_port,
                  core_identity, enabled=False, ports=None, clock=time.monotonic,
                  deadline_s=15.0, poll_s=0.2, max_age_s=2.0, timeout_ms=None):
    if enabled is not True:
        raise ActivationRefused('activation_closed')
    if sys.platform != 'win32':
        raise ActivationRefused('windows_required')
    if bindings is None or not all(callable(part) for part in (
            bindings.identity_reader, bindings.terminate, bindings.engage_sentinel,
            bindings.start_host, bindings.origin_api, bindings.appcontainer, bindings.writer,
            bindings.open_pair, bindings.relay, authorize, plan)):
        raise ActivationRefused('backend_unavailable')
    if not (type(core_port) is int and 0 < core_port < 65536
            and isinstance(core_identity, (tuple, list)) and len(core_identity) == 2
            and all(type(n) is int and n > 0 for n in core_identity)
            and all(type(n) in (int, float) and attest._finite(n) and 0 < n
                    for n in (deadline_s, poll_s, max_age_s))):
        raise ActivationRefused('invalid_parameters')
    try:
        root = os.path.normcase(os.path.realpath(ledger_dir))
    except (TypeError, ValueError, OSError) as error:
        raise ActivationRefused('invalid_parameters') from error
    if '\0' in root:       # Windows 3.12+ realpath returns a NUL path instead of raising
        raise ActivationRefused('invalid_parameters')
    node = activation = None
    with _lock:
        claims = {('ledger', root), ('port', core_port)}
        if claims & _claimed:
            raise ActivationRefused('already_activated')
        resources = ExitStack()
        try:
            try:
                native_origin = bindings.origin_api()
                jobs = bindings.jobs() if bindings.jobs is not None else isolation.WindowsBoundary()
                containers, writer = bindings.appcontainer(), bindings.writer()
                if None in (native_origin, jobs, containers, writer):
                    raise TypeError('a native part answered nothing')
            except Exception as error:
                raise ActivationRefused('backend_unavailable') from error
            # built here, not under `Isolation`'s lock at the first run; each use only checks it
            try:
                relay = functools.partial(relay_build._checked,
                                          os.path.dirname(bindings.relay()))
                relay()
            except Exception as error:
                raise ActivationRefused('relay_unavailable') from error
            if not os.path.exists(root):
                os.mkdir(root)
                resources.callback(_remove_empty, root)
            ledger = mxc_ledger.Ledger(root)
            private = resources.enter_context(tempfile.TemporaryDirectory(dir=root))
            switches = Pv20Switches(
                origin_enforcement=True, production_dispatch=True, confined_verification=True,
                native_run=True, heartbeat=True, host=True, broker_dispatch=True,
                a4=True, store_fetch=True, isolated_dispatch=True)

            readers = origin_native.native_readers(
                native_origin, core_port=core_port,
                jobs=lambda: node.isolation.held_jobs().values(),
                clock=clock, max_age_s=max_age_s, reattest=True)
            backend = WindowsOriginBackend(readers=readers)
            registry = origin.CorePathRegistry((core_port,))
            broker, transport = pipe_transport.pipe_broker(open_pair=bindings.open_pair,
                                                           **broker_options)
            channel = mxc_heartbeat.Channel(os.path.join(private, 'heartbeat'))
            host = mxc_watchdog_host.WatchdogHost(
                channel=mxc_heartbeat.Channel(channel.root), clock=clock,
                deadline_s=deadline_s, core=core_identity,
                identity_reader=bindings.identity_reader, terminate=bindings.terminate,
                engage_sentinel=bindings.engage_sentinel, journals=ledger.journals)
            running = bindings.start_host(host, poll_s=poll_s)
            resources.callback(running.close)
            resources.callback(lambda: _remove_owed_entries(activation))
            resources.callback(lambda: _dispose(node))
            resources.callback(broker.close, deadline=0.0)
            if running.ready() is not True:
                raise ActivationRefused('watchdog_unavailable')
            sender = mxc_heartbeat.HeartbeatSender(channel, clock, switches=switches)
            proxy = mxc_heartbeat.WatchdogProxy(
                channel, clock, stopping=lambda: node is not None and node.isolation.closed,
                max_age_s=max_age_s, switches=switches)
            if proxy._status()['state'] != 'IDLE':
                raise ActivationRefused('watchdog_unavailable')
            boundary = appcontainer_boundary.AppContainerBoundary(
                bindings=containers, jobs=jobs, ledger=ledger,
                process_reader=bindings.identity_reader, watchdog=proxy, transport=transport,
                writer=writer, relay=relay, timeout_ms=timeout_ms, switches=switches)
            if boundary.available() is not True:
                raise ActivationRefused('boundary_unavailable')
            node = local.LocalNode(boundary=boundary, authorize=authorize, plan=plan,
                                   heartbeat=sender, switches=switches)
            activation = Activation(switches=switches, node=node, broker=broker,
                                    host=host, backend=backend, registry=registry,
                                    resources=resources)
            from .runtime import Core
            core = Core(port=core_port, ports=ports, pv20=activation)
            _claimed.update(claims)
            return core
        except ActivationRefused:
            _rollback(resources)
            raise
        except Exception as error:
            _rollback(resources)
            raise ActivationRefused('build_failed') from error
        except BaseException:
            _rollback(resources)
            raise
