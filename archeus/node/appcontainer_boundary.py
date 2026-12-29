"""The AppContainer boundary (ADR-0054): the OS facts `Isolation` reads, and the two launches.
`core.pv20.activate_pv20` alone builds it, and nothing in the product calls that.

The profile lives for one process: `AppContainerLaunch` creates and deletes it. Core's side of the
identity is the SID its name derives, and only a leftover the ledger shows as this execution's is
deleted here. Nothing here writes an access list: a grant holds only if it is already there, or the
injected writer (`appcontainer_grants`; `appcontainer_acl` is the writer and nothing builds it)
put it there.

Every native part comes in through the constructor. A missing one refuses, and every error of one
is `IsolationUnavailable`, so a sweep never sees a raw one.

A launch takes only the folders this Core verified for that identity, and reads them again,
links and access list, right before the child is resumed. The pipe is optional: with a
`pipe_transport.PipeTransport` whose broker holds a grant the child is the relay, which gets the
client end and starts the CLI; otherwise the child has no way to a model.

`relay` answers the relay program, checked (`relay_build.relay_program`). Its folder must be
readable to the run and writable by nobody but Core, like a stage; with a writer it is granted
beside the request's rows.

PATH must name read-only grants or folders under SystemRoot, and anything else refuses. A
brokered run is given the staged runtime and System32 in place of what it came with, which is
Core's own PATH (`base._isolated_env`).

After a run that ended by a fault its access entries stay until its quarantine is released:
`Isolation` cannot tell that the process is gone.
"""
import logging
import math
import ntpath
import os
import re

from . import appcontainer_grants, appcontainer_launch, appcontainer_spec, attest
from . import isolation as iso, local, mxc
from . import mxc_ledger, mxc_verifier, pipe_transport, staging
from .appcontainer_run import AppContainerRun
from .isolation import IsolationUnavailable
from .mxc_boundary import CoreHeld
from .mxc_context import STREAM_BYTES, MxcIsolationContext
from .pv20_switches import checked, enabled

log = logging.getLogger(__name__)


def _norm(path):
    return os.path.normcase(os.path.normpath(path))


class _Part:
    def __init__(self, part):
        self._part = iso.UnavailableBoundary() if part is None else part

    def __getattr__(self, name):
        call = getattr(self._part, name)

        def run(*args, **kwargs):
            try:
                return call(*args, **kwargs)
            except IsolationUnavailable:
                raise
            except Exception as err:
                raise IsolationUnavailable(name, str(err)) from err
        return run


class AppContainerBoundary(CoreHeld):
    id = 'appcontainer'
    #: what `Isolation.request` hands `base.spawn`: the run owns the child's stdio
    context = MxcIsolationContext

    def __init__(self, *, bindings=None, jobs=None, ledger=None, process_reader=None,
                 watchdog=None, transport=None, timeout_ms=None, switches=None, writer=None,
                 relay=None):
        self.switches = checked(switches)
        self.transport, self.timeout_ms, self.relay = transport, timeout_ms, relay
        self._runtimes = {}             # principal key -> the folders its programs are staged in
        self._identities = {}           # profile -> (principal key, sid, {path: access})
        self._complete = None not in (bindings, jobs, ledger, process_reader, watchdog)
        self._bound = bindings is not None
        self.bindings, self.jobs = _Part(bindings), _Part(jobs)
        self.ledger, self.process_reader, self.watchdog = ledger, process_reader, watchdog
        self.grant_log = appcontainer_grants.GrantLog(getattr(ledger, 'root', None), writer,
                                                      derive=self.derive_sid)

    def available(self):
        return enabled(self.switches, 'native_run', mxc.NATIVE_RUN_ENABLED) is True \
            and self._complete

    def reconcile(self):
        # without bindings no profile can be read, and that would quarantine for good
        if not self._bound or self.ledger is None or self.process_reader is None:
            return {}
        return local.mxc_reconcile(self.ledger, self.process_reader,
                                   appcontainer_launch.profile_reader(self.bindings.profile_exists))

    # ── the identity ──

    def derive_sid(self, execution_id):
        return self.bindings.derive_sid(iso.validated_profile(execution_id))

    def create_profile(self, execution_id):
        """Makes no OS object: the launch does, and refuses a name already standing."""
        name = iso.validated_profile(execution_id)
        key = iso.principal(execution_id).key
        self._require_ended(key)
        sid = self.derive_sid(execution_id)
        existed = self.bindings.profile_exists(name) is not False
        self._identities[name] = (key, sid, {})
        return {'profile': name, 'sid': sid, 'created': True, 'existed': existed,
                'package_dir': ''}

    def apply_grants(self, request, sid):
        """`Isolation`'s hook between the recorded identity and the conditions. Without a
        writer nothing is granted, and the conditions read what is already there."""
        self._runtimes[request.execution_id] = [g.path for g in request.grants
                                                if g.row == 'runtime']
        if self.grant_log.writer is not None:
            grants = request.grants
            if self.transport is not None and request.kind != 'verify':
                grants += (iso.Grant(os.path.dirname(self._relay()), 'rx', 'relay'),)
            self.grant_log.apply(request.execution_id, sid, grants)

    def _relay(self):
        if self.relay is None:
            raise IsolationUnavailable('relay_program', 'no relay was given to this boundary')
        return self.relay()

    def grant_logs(self):
        """`Isolation`'s hook for the sweep: `(keys, stray names)`."""
        return self.grant_log.principals()

    def remove_grants(self, execution_id):
        """`Isolation`'s hook wherever a principal is let go. Without a log nothing is
        called, `derive_sid` neither."""
        key = iso.principal(execution_id).key
        if self.grant_log.stands(key):
            self.grant_log.remove(key, self.derive_sid(execution_id))

    def delete_profile(self, execution_id):
        name = iso.validated_profile(execution_id)
        # first: the entries go whether or not a profile stands, and before it does
        self.remove_grants(execution_id)
        if self.bindings.profile_exists(name) is False:
            self._identities.pop(name, None)
            return
        if not self._left_by(iso.principal(execution_id).key, name):
            raise IsolationUnavailable('profile_unowned',
                                       'no journal shows %s as left by this execution' % name)
        self.bindings.delete_profile(name)
        self._identities.pop(name, None)

    def profile_exists(self, execution_id):
        return self.bindings.profile_exists(iso.validated_profile(execution_id))

    def _left_by(self, key, name):
        """The latest journal owns the profile *name* and records no disposal of it."""
        try:
            generations = self._generations(key)
            if not generations:
                return False
            journal = generations[-1][0]
            records, invalid = mxc_ledger.read_records(self.ledger.journals([journal])[journal],
                                                       journal)
        except OSError as err:
            raise IsolationUnavailable('mxc_ledger', str(err)) from err
        tag = appcontainer_launch._PROFILE_TAG + name
        return (not invalid
                and any(r['op'] == 'ownership' and tag in r['owned'] for r in records)
                and not any(r['op'] == 'disposal' for r in records))

    # ── the grants: read here, written by `apply_grants` ──

    def grant_established(self, path, sid, access):
        if not self._holds(path, sid, access):
            return False
        for _, known, grants in self._identities.values():
            if known == sid:
                grants[os.path.normpath(path)] = access
        return True

    def _holds(self, path, sid, access):
        try:
            mxc.scan_grant(path)
        except mxc.MxcUnavailable:
            return False
        return self.jobs.grant_established(path, sid, access)

    def granted_to(self, path, sid):
        return self.jobs.granted_to(path, sid)

    def broad_write_grant(self, path, sid):
        return self.jobs.broad_write_grant(path, sid)

    def capability_grants(self):
        return appcontainer_spec.CAPABILITIES

    # ── the two launches ──

    def launch(self, argv, *, cwd, env, profile, job, stdin, stdout, timeout_ms=None,
               transport=None):
        """`stdin` and `stdout` are not used: the run owns the child's pipes. *transport* is
        the context's name for the output limits, not the pipe's."""
        return self._run(argv, cwd, env, profile, job,
                         self.timeout_ms if timeout_ms is None else timeout_ms,
                         dict(transport or {}), confined=False)

    def launch_confined(self, argv, *, cwd, env, profile, job, timeout, stdin_path, out_path):
        """A verifier check: no pipe, both streams into *out_path* up to the cap it is held
        to, by the child this returns."""
        if not attest._finite(timeout) or timeout <= 0:
            raise IsolationUnavailable('run_timeout', 'the deadline must be a positive number')
        run = self._run(argv, cwd, env, profile, job, math.ceil(timeout * 1000),
                        {'output_limit': iso.CONFINED_OUT_MAX,
                         'total_limit': iso.CONFINED_OUT_MAX}, confined=True)
        try:
            return mxc_verifier.ConfinedChild(run, timeout, stdin_path, out_path)
        except BaseException:               # a started child nobody drains is ended here
            run.cancel(reason='the confined child failed to start')
            raise

    def _run(self, argv, cwd, env, profile, job, timeout_ms, limits, *, confined):
        if profile not in self._identities:     # no key, so no grant to give back
            raise IsolationUnavailable('profile_unknown', '%s was not established' % profile)
        key, sid, grants = self._identities[profile]
        broker = None if confined or self.transport is None else self.transport.broker
        address = None if broker is None else broker.reach(key)
        pair = None
        if address is not None:
            try:        # first: every refusal from here on gives the grant back, so it is ours
                pair = self.transport.pair(address)
            except pipe_transport.PipeTaken as err:
                raise IsolationUnavailable('launch_running',
                                           'a run of this execution holds its pipe') from err
            except BaseException:
                self._give_back(broker, key, None)
                raise
        try:
            if not self.available():
                raise IsolationUnavailable('appcontainer', 'the boundary is not available')
            if type(timeout_ms) is not int or timeout_ms <= 0:
                raise IsolationUnavailable('run_timeout', 'no process deadline was given')
            self._require_ended(key)
            writable = [p for p, access in grants.items() if access == 'rw']
            readonly = [p for p, access in grants.items() if access == 'rx']
            if _norm(cwd) not in map(_norm, writable):
                raise IsolationUnavailable('run_cwd',
                                           'the working directory is not a writable grant')
            spec = appcontainer_spec.launch_spec(argv, cwd, env)
            spec['env'] = self._environment(spec['env'], writable, readonly,
                                            None if pair is None else self._runtimes.get(key, []))
            program = None
            if pair is not None:
                spec['env'].update({name: env[name] for name in appcontainer_spec.BROKER_ENV
                                    if name in env})
                self._require_exe(spec['argv'][0])
                program = self._trusted_relay(sid, writable)

            def recheck():
                lost = [p for p, access in grants.items() if not self._holds(p, sid, access)]
                if lost:
                    raise IsolationUnavailable('grant_lost',
                                               'no longer as verified: %s' % lost)
                if program is not None:
                    self._trusted_relay(sid, writable)

            launch = appcontainer_launch.AppContainerLaunch(
                self.bindings, spec=spec, execution_id=key,
                process_seq=len(self._generations(key)) + 1, ledger=self.ledger,
                broker=None if pair is None else broker, pipe=pair, relay=program,
                watchdog=self.watchdog,
                seed_recheck=recheck)
            over = None
            if pair is not None:        # before the start: the child may ask at once
                over = self.transport.serve(address, launch.requester)
            launch.start(job=job)
            try:
                return AppContainerRun(launch, timeout=timeout_ms / 1000,
                                       output_limit=limits.get('output_limit', STREAM_BYTES),
                                       total_limit=limits.get('total_limit'), pipe_over=over)
            except BaseException:
                launch.cancel(reason='the run could not be set up')
                raise
        except BaseException as err:    # most refusals come before a launch that would end it
            if broker is not None:
                self._give_back(broker, key, pair)
            if isinstance(err, staging.StageError):
                raise IsolationUnavailable('stage', str(err)) from err
            raise

    @staticmethod
    def _require_exe(program):
        """What the relay itself asks of it (relay.cs): no bare name and no batch file."""
        if not (re.match(r'[A-Za-z]:[\\/]', str(program))
                and ntpath.splitext(str(program))[1].lower() == '.exe'):
            raise IsolationUnavailable('run_program',
                                       'the program must be a full path to an .exe: %s' % program)

    def _trusted_relay(self, sid, writable):
        """The relay, its hash checked, in a folder the run reads and cannot change."""
        program = self._relay()
        folder = os.path.dirname(program)
        if (any(iso._within(folder, w) or iso._within(w, folder) for w in writable)
                or not self._holds(folder, sid, 'rx')
                or self.jobs.broad_write_grant(folder, sid)):
            raise IsolationUnavailable('relay_grant', 'the relay must be readable to the run '
                                       'and writable by nobody but Core')
        return program

    @staticmethod
    def _give_back(broker, key, pair):
        """The grant and its pipe; never raises over the refusal."""
        for close in (lambda: broker.revoke(key), pair.close if pair is not None else None):
            try:
                if close is not None:
                    close()
            except Exception:
                log.warning('the pipe of %s was not closed', key, exc_info=True)

    def _environment(self, env, writable, readonly, runtimes=None):
        """`local.mxc_env`'s check of the folder variables and of PATH: one entry that is no
        read-only stage and not under SystemRoot refuses the launch. With *runtimes* (a
        brokered run) PATH is those and System32."""
        named = {name.upper(): value for name, value in env.items()}
        if ('HOMEDRIVE' in named or 'HOMEPATH' in named) and (
                named.get('HOMEDRIVE', '') + named.get('HOMEPATH', '')
                != named.get('USERPROFILE')):
            raise staging.StageError('HOMEDRIVE and HOMEPATH do not name USERPROFILE')
        if runtimes is None:
            path = [e for e in str(named.get('PATH', '')).split(os.pathsep) if e]
        else:
            path = [os.path.normpath(p) for p in runtimes]
            path.append(os.path.join(named.get('SYSTEMROOT', ''), 'System32'))
        return local.mxc_env(env, writable=writable, readonly=readonly, path=path)
