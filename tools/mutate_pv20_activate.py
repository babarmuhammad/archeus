"""The PV20 B12 mutation suite: break each branch of the composition root `activate_pv20`, the
switch bundle and the sites that read the bundle, run the test written for it, and require it
to fail.

    py tools/mutate_pv20_activate.py                 every mutation
    py tools/mutate_pv20_activate.py PA01 PA10       only these

It edits archeus/core/pv20.py and the files the bundle reaches, and restores them whatever
happens: run it with nothing else against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p18  # noqa: E402

PV = 'archeus/core/pv20.py'
SW = 'archeus/node/pv20_switches.py'
RT = 'archeus/core/runtime.py'
ENGINE = 'archeus/core/engine.py'
MGR = 'archeus/core/execution/manager.py'
ISO = 'archeus/node/isolation.py'
LOCAL = 'archeus/node/local.py'
MXC = 'archeus/node/mxc.py'
NATIVE = 'archeus/node/mxc_native.py'
BOUNDARY = 'archeus/node/mxc_boundary.py'
HOST = 'archeus/node/mxc_watchdog_host.py'
HB = 'archeus/node/mxc_heartbeat.py'
PIPE = 'archeus/node/pipe_transport.py'
APPC = 'archeus/node/appcontainer_boundary.py'
VER = 'archeus/core/application/verification.py'
WORKER = 'archeus/core/verification/worker.py'
RES = 'archeus/core/application/resources.py'
T = 'tests/v1/unit/test_pv20_activate.py::'

BINDS = T + 'test_production_core_binds_every_switch'
REFUSAL = T + 'test_refusal_changes_nothing'
ROLLBACK = T + 'test_each_build_failure_rolls_back'
READY = T + 'test_watchdog_must_be_ready'
IDLE = T + 'test_watchdog_initial_state_must_be_idle'
TWICE = T + 'test_twice_refused_even_after_close'
BUNDLE = T + 'test_switch_bundle_cannot_be_partial_or_mutated'
NATIVE_LAUNCH = T + 'test_native_launch_uses_switch_without_global_flip'
STORE = T + 'test_store_fetch_uses_explicit_switch'
A4 = T + 'test_a4_requires_admission_and_invariant'
AUTH = T + 'test_authorization_refusal_has_no_ordinary_fallback'
HARNESS = T + 'test_unsupported_harness_refuses'
HOST_SWITCH = T + 'test_host_entry_point_follows_the_switch_object'
BROKER_GATE = T + 'test_the_manager_grants_by_the_switch_object_not_the_global'
ROUTER_GATE = T + 'test_the_router_gate_follows_the_switch_object'
CONFINED = T + 'test_confined_verification_follows_the_switch_object'
ROUTE = T + 'test_the_verify_worker_routes_by_the_switch_object'
CALLERS = T + 'test_callers_hand_the_switch_object_on'

MUTATIONS = [
    ('PA01', 'activation proceeds without the explicit enable', [(PV,
     "    if enabled is not True:\n", "    if False:\n")], [T + 'test_default_call_is_closed']),
    ('PA02', 'activation proceeds off Windows', [(PV,
     "    if sys.platform != 'win32':", "    if False:")],
     [T + 'test_non_windows_refuses_before_building']),
    ('PA03', 'missing native bindings are not refused up front', [(PV,
     "    if bindings is None or not all(", "    if not all(")], [REFUSAL]),
    ('PA04', 'a non-callable part is not refused up front', [(PV,
     "callable(part) for part in (", "True for part in (")], [REFUSAL]),
    ('PA05', 'the Core port is not bounded', [(PV,
     " and 0 < core_port < 65536", "")], [REFUSAL]),
    ('PA06', 'a Core identity with a zero part is accepted', [(PV,
     "            and all(type(n) is int and n > 0 for n in core_identity)\n",
     "")], [REFUSAL]),
    ('PA07', 'a non-finite time bound is accepted', [(PV,
     "type(n) in (int, float) and attest._finite(n) and 0 < n", "type(n) in (int, float) and 0 < n")],
     [REFUSAL]),
    ('PA08', 'the second activation of a ledger dir is not refused', [(PV,
     "        if claims & _claimed:", "        if False:")], [TWICE]),
    ('PA09', 'a successful activation is not recorded as claimed', [(PV,
     "            _claimed.update(claims)", "            pass")], [TWICE]),
    ('PA10', 'a ledger dir the build made is left behind', [(PV,
     "                resources.callback(_remove_empty, root)", "                pass")],
     [ROLLBACK]),
    ('PA11', 'closing fails on a ledger dir that holds journals', [(PV,
     "        if error.errno not in (errno.ENOTEMPTY, errno.EEXIST):", "        if True:")],
     [T + 'test_closing_keeps_a_ledger_dir_that_holds_journals']),
    ('PA12', 'the private dir outlives a failed build', [(PV,
     "            private = resources.enter_context(tempfile.TemporaryDirectory(dir=root))",
     "            private = tempfile.mkdtemp(dir=root)")], [ROLLBACK]),
    ('PA13', 'the broker is not closed on rollback', [(PV,
     "            resources.callback(broker.close, deadline=0.0)", "            pass")], [READY]),
    ('PA14', 'the watchdog host is not closed on rollback', [(PV,
     "            resources.callback(running.close)", "            pass")], [READY]),
    ('PA15', 'a host that is not ready is accepted', [(PV,
     "            if running.ready() is not True:", "            if False:")], [READY]),
    ('PA16', 'a watchdog that is not idle is accepted', [(PV,
     "            if proxy._status()['state'] != 'IDLE':", "            if False:")], [IDLE]),
    ('PA17', 'an unavailable boundary is accepted', [(PV,
     "            if boundary.available() is not True:", "            if False:")],
     [T + 'test_boundary_must_be_available']),
    ('PA18', 'a refused activation does not tear down what it started', [(PV,
     "        except ActivationRefused:\n            _rollback(resources)\n            raise",
     "        except ActivationRefused:\n            raise")],
     [T + 'test_boundary_must_be_available']),
    ('PA19', 'a build failure does not tear down what it started', [(PV,
     "        except Exception as error:\n            _rollback(resources)\n",
     "        except Exception as error:\n")], [ROLLBACK]),
    ('PA20', 'an interrupt does not tear down what it started', [(PV,
     "        except BaseException:\n            _rollback(resources)\n            raise",
     "        except BaseException:\n            raise")],
     [T + 'test_an_interrupt_during_the_build_tears_everything_down']),
    ('PA21', 'a native binding that cannot be built is a build failure, not a refusal', [(PV,
     "                raise ActivationRefused('backend_unavailable') from error", "                raise")],
     [T + 'test_native_build_failure_rolls_back']),
    ('PA22', 'the Core is built without the activation', [(PV,
     "Core(port=core_port, ports=ports, pv20=activation)", "Core(port=core_port, ports=ports)")],
     [BINDS]),
    ('PA23', 'the activation never closes its parts', [(PV,
     "        self.closed = True\n        self.resources.close()", "        self.closed = True")],
     [BINDS]),
    ('PA24', 'a closed activation still reports its switches', [(PV,
     "        self.closed = True\n", "")], [BINDS]),
    ('PA25', 'the sender is built without the bundle', [(PV,
     "HeartbeatSender(channel, clock, switches=switches)", "HeartbeatSender(channel, clock)")],
     [BINDS]),
    ('PA26', 'the proxy is built without the bundle', [(PV,
     "max_age_s=max_age_s, switches=switches)", "max_age_s=max_age_s)")], [BINDS]),
    ('PA27', 'the boundary is built without the bundle', [(PV,
     "timeout_ms=timeout_ms, switches=switches)", "timeout_ms=timeout_ms)")], [BINDS]),
    ('PA28', 'the node is built without the bundle', [(PV,
     "heartbeat=sender, switches=switches)", "heartbeat=sender)")], [BINDS]),
    ('PA29', 'the node is built without Core authorization', [(PV,
     "LocalNode(boundary=boundary, authorize=authorize, plan=plan,",
     "LocalNode(boundary=boundary, plan=plan,")], [A4, AUTH]),
    ('PA31', 'the broker is not built from its options', [(PIPE,
     "B.Broker(transport=self, **broker_options)", "None")], [BINDS]),
    ('PS01', 'a partial bundle is accepted', [(SW,
     " or len(set(values)) != 1", "")], [BUNDLE]),
    ('PS02', 'a non-boolean bundle is accepted', [(SW,
     "any(type(value) is not bool for value in values) or ", "")],
     [T + 'test_the_bundle_takes_only_booleans']),
    ('PS03', 'the bundle can be changed after construction', [(SW,
     "@dataclass(frozen=True)", "@dataclass")], [BUNDLE]),
    ('PS04', 'a site without a bundle ignores its own default', [(SW,
     "    return default if checked(switches) is None else getattr(switches, name)",
     "    return getattr(switches, name) if switches is not None else False")],
     ['tests/v1/unit/test_mxc_boundary.py']),
    ('PW01', 'a closed activation still reports its switches open', [(RT,
     "        if self.pv20 is None or self.pv20.closed:\n            return Pv20Switches()",
     "        if self.pv20 is None:\n            return Pv20Switches()")], [BINDS]),
    ('PW02', 'a closed activation may start a Core', [(RT,
     "        if self.pv20 is not None and self.pv20.closed:\n            raise RefuseStart(",
     "        if False:\n            raise RefuseStart(")],
     [T + 'test_a_closed_activation_cannot_start_a_core']),
    ('PW03', 'the API origin enforcement is not the bundle\'s', [(RT,
     "{'origin_enforcement_enabled': self.pv20.switches.origin_enforcement,",
     "{'origin_enforcement_enabled': False,")], [BINDS]),
    ('PW04', 'stopping the Core leaves the activation open', [(RT,
     "        closing = None\n        end = time.monotonic() + QUIESCE_S\n        if self.pv20 is not None:\n",
     "        closing = None\n        end = time.monotonic() + QUIESCE_S\n        if False:\n")], [BINDS]),
    ('PW05', 'the engine builds its manager without the activation node', [(ENGINE,
     "node=pv20.node if pv20 is not None else None,", "node=None,")], [BINDS]),
    ('PW06', 'the engine builds its manager without the broker', [(ENGINE,
     "broker=pv20.broker if pv20 is not None else None,", "broker=None,")], [BINDS]),
    ('PW07', 'the engine builds its manager without the bundle', [(ENGINE,
     "switches=pv20.switches if pv20 is not None else None)", "switches=None)")], [BINDS]),
    ('PW08', 'the router is built without the bundle', [(RT,
     "                                                 switches=self.pv20_bundle)),",
     "                                                 switches=None)),")], [BINDS]),
    ('PW09', 'the verify worker is built without the bundle', [(RT,
     "                             switches=self.pv20_bundle),", "                             switches=None),")],
     [BINDS]),
    ('PW10', 'the verify worker is built without the node', [(RT,
     "node=self.pv20.node if self.pv20 is not None else None,", "node=None,")], [BINDS]),
    ('PK01', 'the manager brokers by the global flag', [(MGR,
     "        broker_enabled = (self.switches.broker_dispatch if self.switches is not None\n"
     "                          else broker_mod.BROKER_DISPATCH_ENABLED)",
     "        broker_enabled = broker_mod.BROKER_DISPATCH_ENABLED")], [BROKER_GATE]),
    ('PK02', 'the manager brokers whatever the bundle says', [(MGR,
     "        broker_enabled = (self.switches.broker_dispatch if self.switches is not None\n"
     "                          else broker_mod.BROKER_DISPATCH_ENABLED)",
     "        broker_enabled = True")], [BROKER_GATE]),
    ('PK03', 'the manager fetches without the bundle', [(MGR,
     "workdirs=workdirs, **fetch_options)", "workdirs=workdirs)")], [CALLERS]),
    ('PK04', 'the store fetch reads the global flag', [(LOCAL,
     "        if (switches.store_fetch if switches is not None\n"
     "                else LocalNode.store_fetch_accepted) is not True:",
     "        if LocalNode.store_fetch_accepted is not True:")], [STORE]),
    ('PK05', 'the router gate ignores the bundle', [(RES,
     "            if self.switches.isolated_dispatch:",
     "            if False:")], [ROUTER_GATE]),
    ('PK06', 'the router gate opens for a closed bundle', [(RES,
     "            if self.switches.isolated_dispatch:",
     "            if True:")], [ROUTER_GATE]),
    ('PK07', 'the confined check reads the global flag', [(VER,
     "    active = (switches.confined_verification if switches is not None\n"
     "              else CONFINED_VERIFICATION_ENABLED)",
     "    active = CONFINED_VERIFICATION_ENABLED")], [CONFINED]),
    ('PK08', 'the worker routes by the global flag', [(WORKER,
     "        active = (self.switches.confined_verification if self.switches is not None\n"
     "                  else V.CONFINED_VERIFICATION_ENABLED)",
     "        active = V.CONFINED_VERIFICATION_ENABLED")], [ROUTE]),
    ('PK09', 'the worker starts a confined row without the bundle', [(WORKER,
     "                           **self._switch)\n            try:\n                self._run_confined(",
     "                           )\n            try:\n                self._run_confined(")], [CALLERS]),
    ('PK10', 'the worker retries without the bundle', [(WORKER,
     "self._do(V.retry, verification_id=v.id, **self._switch)['state'] != 'RUNNING':\n"
     "            return True\n        try:\n            if v.subject.kind == 'task':",
     "self._do(V.retry, verification_id=v.id)['state'] != 'RUNNING':\n"
     "            return True\n        try:\n            if v.subject.kind == 'task':")], [CALLERS]),
    ('PK11', 'native admission reads the global flag', [(MXC,
     "        if not (self.switches.native_run if self.switches is not None else NATIVE_RUN_ENABLED):",
     "        if not NATIVE_RUN_ENABLED:")], [NATIVE_LAUNCH]),
    ('PK12', 'the native backend drops the bundle', [(NATIVE,
     "schema_validator, switches=switches)", "schema_validator)")],
     [T + 'test_native_backend_receives_constructor_switch']),
    ('PK13', 'the boundary launches without the bundle', [(BOUNDARY,
     "transport=transport, switches=self.switches,", "transport=transport,")], [NATIVE_LAUNCH]),
    ('PK14', 'a harness that is not the supported one is dispatched isolated', [(ISO,
     "        if enforcing and getattr(adapter, 'id', None) != 'claude_code':", "        if False:")],
     [HARNESS]),
    ('PK15', 'an authorization refusal falls back to an ordinary launch', [(ISO,
     "            if enforcing:\n                raise IsolationUnavailable('authorization_refused')",
     "            if False:\n                raise IsolationUnavailable('authorization_refused')")],
     [AUTH]),
    ('PK16', 'production dispatch reads the global flag', [(ISO,
     "        if not (self.switches.production_dispatch if self.switches is not None\n"
     "                else production_dispatch_enabled()) and not is_test_harness(adapter):",
     "        if not production_dispatch_enabled() and not is_test_harness(adapter):")], [BINDS]),
    ('PK17', 'A4 is not checked at establishment', [(ISO,
     "        if self.switches is not None and self.switches.a4 and a4_enforced() \\\n                and request.kind != 'verify':",
     "        if False:")], [A4]),
    ('PK18', 'A4 also judges a verifier launch as a harness', [(ISO,
     "self.switches.a4 and a4_enforced() \\\n                and request.kind != 'verify':", "self.switches.a4 and a4_enforced() \\\n                :")],
     [T + 'test_a_verifier_launch_is_not_judged_as_a_harness_dispatch']),
    ('PK19', 'every execution counts as dispatched through the harness', [(ISO,
     "harness_id='claude_code' if request.execution_id in self._dispatch else None,",
     "harness_id='claude_code',")], [A4]),
    ('PK20', 'a dispatched execution is not remembered as dispatched', [(ISO,
     "        if self.record(execution_id) is not None:\n            if enforcing:\n"
     "                self._dispatch.add(execution_id)\n            return True",
     "        if self.record(execution_id) is not None:\n            return True")],
     [T + 'test_a_resume_after_a_restart_is_still_a_harness_dispatch']),
    ('PK21', 'the host entry point reads the global flag', [(HOST,
     "    if bindings is None or enabled(bindings.get('switches'), 'host', HOST_ENABLED) is not True:",
     "    if bindings is None or HOST_ENABLED is not True:")], [HOST_SWITCH]),
]

N = 'tests/v1/unit/test_fyq1844_protected_core.py::'
ASSEMBLED = N + 'test_activation_assembles_the_appcontainer_boundary_and_its_pipe_broker'
WHOLE = N + 'test_a_protected_execution_goes_from_the_grant_to_the_creation_call_and_back'
RELAY = N + 'test_a_relay_that_cannot_be_had_refuses_with_its_own_reason'
MISSING = N + 'test_a_missing_part_is_refused_before_anything_is_made'
OWED = N + 'test_closing_removes_the_entries_a_run_that_ended_still_owes'
STOPPED_ONLY = N + 'test_a_stop_takes_the_entries_only_of_a_run_nothing_may_resume'

MUTATIONS += [
    ('PB01', 'a missing pipe opener is not refused up front', [(PV,
     "            bindings.open_pair, bindings.relay,", "            bindings.relay,")], [MISSING]),
    ('PB02', 'a native part that answers nothing is accepted', [(PV,
     "                if None in (native_origin, jobs, containers, writer):",
     "                if False:")], [N + 'test_a_part_that_answers_nothing_is_refused_before_anything_is_made']),
    ('PB03', 'the relay is not checked at activation', [(PV,
     "                relay()\n", "                pass\n")], [RELAY]),
    ('PB04', 'a relay that cannot be had is a build failure', [(PV,
     "                raise ActivationRefused('relay_unavailable') from error",
     "                raise")], [RELAY]),
    ('PB05', 'the relay is built again at each use', [(PV,
     "relay=relay, timeout_ms=timeout_ms,", "relay=bindings.relay, timeout_ms=timeout_ms,")],
     [WHOLE]),
    ('PB06', 'the boundary is given no writer of access entries', [(PV,
     "                writer=writer, relay=relay,", "                writer=None, relay=relay,")],
     [ASSEMBLED]),
    ('PB07', 'the boundary is given no pipe', [(PV,
     "watchdog=proxy, transport=transport,", "watchdog=proxy, transport=None,")], [ASSEMBLED]),
    ('PB08', 'the entries of an ended run are not removed at close', [(PV,
     "            resources.callback(lambda: _remove_owed_entries(activation))\n",
     "")], [OWED]),
    ('PB09', 'a close takes the entries of a run that may resume', [(ISO,
     "                    rec.state not in ('pending', 'established') or rec.failure):",
     "                    True):")],
     [N + 'test_closing_over_a_running_child_ends_it_and_keeps_what_it_may_resume_with']),
    ('PB10', 'the AppContainer boundary takes a bundle unchecked', [(APPC,
     "        self.switches = checked(switches)\n", "        self.switches = switches\n")],
     [T + 'test_a_constructor_takes_only_the_real_bundle']),
    ('PB11', 'the relay is checked once, at activation, and not at each use', [(PV,
     "relay=relay, timeout_ms=timeout_ms,",
     "relay=lambda: os.path.join(relay.args[0], relay_build.PROGRAM), timeout_ms=timeout_ms,")],
     [N + 'test_a_relay_changed_between_the_grants_and_the_resume_starts_nothing']),
    ('PB12', 'a stop takes the entries of a pending run', [(ISO,
     "('pending', 'established') or rec.failure", "('established',) or rec.failure")],
     [STOPPED_ONLY]),
    ('PB13', 'a stop keeps the entries of an established run that failed', [(ISO,
     "('pending', 'established') or rec.failure", "('pending', 'established')")],
     [STOPPED_ONLY]),
    ('PB14', 'a stop acts on an unreadable record', [(ISO,
     "rec is not None and rec.state != 'invalid' and (", "rec is not None and (")],
     [N + 'test_a_stop_leaves_an_unreadable_record_and_its_job_alone']),
    ('PB15', 'a stop takes a run that is being established', [(ISO,
     "                    self._contained(execution_id, self._claimed, execution_id,\n"
     "                                    self.teardown, execution_id)",
     "                    self._contained(execution_id, self.teardown, execution_id)")],
     [N + 'test_a_stop_leaves_a_run_that_is_being_established_alone']),
    ('PB16', 'a Core that never held the lock takes owed entries', [(PV,
     "    if activation is not None and activation.lock_held:",
     "    if activation is not None:")],
     [N + 'test_a_core_that_never_held_the_lock_takes_nothing_of_another_cores_run',
      N + 'test_an_assembly_that_fails_half_way_takes_nothing_of_another_cores_run']),
    ('PB17', 'the Core does not say that it held the lock', [(RT,
     "            self.pv20.lock_held = True\n", "            pass\n")], [OWED]),
]

CTOR = T + 'test_a_constructor_takes_only_the_real_bundle'
UNCALLED = T + 'test_uncalled_core_starts_closed'
CLOSE_ERROR = T + 'test_a_close_error_does_not_replace_the_rollback_reason'
STOP_STUCK = T + 'test_stop_finishes_the_core_when_a_part_will_not_close'

MUTATIONS += [
    ('PR01', 'a lock failure in start leaves the activation open', [(RT,
     "            if self.lock is None:       # a running Core holds core.lock: its live state is not ours to undo\n                try:\n                    self.stop()\n                except Exception:\n                    log.exception('cleanup after a refused lock did not finish')\n            raise\n        self.lock = lock",
     "            raise\n        self.lock = lock")],
     [T + 'test_a_lock_failure_in_start_tears_the_activation_down']),
    ('PR02', 'a part that will not close stops stop() short', [(RT,
     "            try:\n                self.pv20.close()\n            except Exception as error:\n"
     "                closing = closing or error",
     "            self.pv20.close()")], [STOP_STUCK]),
    ('PR03', 'a close error is swallowed by stop()', [(RT,
     "        if closing is not None:\n            raise closing", "        pass")], [STOP_STUCK]),
    ('PR04', 'a close error replaces the rollback reason', [(PV,
     "    except Exception:\n        log.exception('PV-20 rollback could not close a part')",
     "    except Exception:\n        raise")], [CLOSE_ERROR]),
    ('PR05', 'the same port can be activated from another ledger dir', [(PV,
     "claims = {('ledger', root), ('port', core_port)}", "claims = {('ledger', root)}")],
     [T + 'test_the_same_port_cannot_be_activated_from_another_ledger_dir']),
    ('PR06', 'the same ledger dir can be activated on another port', [(PV,
     "claims = {('ledger', root), ('port', core_port)}", "claims = {('port', core_port)}")],
     [T + 'test_the_same_ledger_dir_cannot_be_activated_on_another_port']),
    ('PR07', 'a global gate survives a closed bundle', [(RES,
     "            snap.pop('isolated_dispatch', None)\n", "            pass\n")], [ROUTER_GATE]),
    ('PR08', 'a duck typed bundle is accepted', [(SW,
     "    if switches is not None and type(switches) is not Pv20Switches:",
     "    if False:")], [CTOR]),
    ('PR09', 'the manager takes a bundle unchecked', [(MGR,
     "        self.switches = checked(switches)\n", "        self.switches = switches\n")], [CTOR]),
    ('PR10', 'the router takes a bundle unchecked', [(RES,
     "self.registry, self.feed, self.switches = registry, feed, checked(switches)",
     "self.registry, self.feed, self.switches = registry, feed, switches")], [CTOR]),
    ('PR11', 'the verify worker takes a bundle unchecked', [(WORKER,
     "        self.switches = checked(switches)\n", "        self.switches = switches\n")], [CTOR]),
    ('PR12', 'the isolation authority takes a bundle unchecked', [(ISO,
     "        self.switches = checked(switches)\n", "        self.switches = switches\n")], [CTOR]),
    ('PR13', 'the native backend takes a bundle unchecked', [(MXC,
     "        self.switches = checked(switches)\n", "        self.switches = switches\n")], [CTOR]),
    ('PR14', 'the boundary takes a bundle unchecked', [(BOUNDARY,
     "        self.switches = checked(switches)\n", "        self.switches = switches\n")], [CTOR]),
    ('PR15', 'the heartbeat pair takes a bundle unchecked', [(HB,
     "def _open(switches=None):\n    checked(switches)\n", "def _open(switches=None):\n")], [CTOR]),
    ('PR16', 'the host entry point hands the bundle to the host', [(HOST,
     "if name != 'switches'}", "}")], [HOST_SWITCH]),
    ('PR17', 'the router is built with a closed bundle in a stock Core', [(RT,
     "switches=self.pv20_bundle)),", "switches=self.pv20_switches)),")], [UNCALLED]),
    ('PR18', 'the verify worker is built with a closed bundle in a stock Core', [(RT,
     "switches=self.pv20_bundle),", "switches=self.pv20_switches),")], [UNCALLED]),
]


if __name__ == '__main__':
    mutate_p18.MUTATIONS = MUTATIONS
    sys.exit(mutate_p18.run(sys.argv[1:]))
