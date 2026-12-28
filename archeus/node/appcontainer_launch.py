"""A journalled AppContainer launch (ADR-0054): intent, profile, suspended create inside the
Job, membership read-back, ownership, watchdog, seed re-check, one resume; then a verified
ending or a quarantine.

Every Win32 effect goes through the injected bindings; this module makes none itself.

    create_profile(name) -> (sid, root)     raises when the profile already exists: a
        binding that reuses one would let this launch delete somebody else's profile. After
        any raise the profile it made itself is gone, or named in the error
    delete_profile(name)
    profile_exists(name) -> True or False
    create_suspended(job, argv, env, cwd, sid, extra=None) -> child with pid, create_time,
        stdin, stdout, stderr. It inherits those three and, when given, the handle `extra`,
        which is inheritable only inside this call and stays the caller's to close. One
        exception: when Windows refuses to make it private again the call raises and it is
        still inheritable, so the caller closes it before any other process creation. Raises only
        when it leaves no process behind, or names in the error the one it could not stop,
        suspended and in job. The child is in job from its first instant
        (natively the job-list attribute of the process creation, never a later assignment)
    is_in_job(job, child), resume(child)
    wait(child, timeout) -> exit code, or None while it runs
    terminate(child), close_process(child)
    terminate_job(job), job_active_processes(job)
    process_started(pid) -> creation time of the process under pid; None only when there
        is none, and a raise when it cannot be read

`pipe` is an appcontainer_pipe.PipePair, and comes with `relay`, the path of relay.exe
(relay_build). From the start on the pipe is this launch's: its client end is lent to the one
process creation, whose command is then `relay <handle> <socket file> <spec argv ...>`; the relay
removes the inheritance before it starts the CLI. The socket file stands in the profile's own
folder, so it goes when the profile does. The ending closes the pipe.
It is not closed when the start was refused before it began, nor when the ending was
interrupted: the caller closes the pipe again once the launch is over. That closes nothing
twice, and raises again when a handle was refused.

The caller owns the Job from its creation to its close; nothing here closes it.
Precondition, not checked (no binding reads a Job's limits): the Job is KILL_ON_JOB_CLOSE
and Core holds its only handle (unnamed, not inheritable), as
isolation.WindowsBoundary.create_job makes it. A dying Core then takes the child with it.

What a Core crash leaves, by the last thing done:
    intent only                 nothing on the host
    profile made                the profile
    child created, up to the    the profile, and a suspended child that no record names; it
    ownership record            ends only because the Job closes with its last handle
    ownership, and resumed      the profile; the recorded child ends the same way
    profile deleted, no         nothing
    completion yet
A journal without an ownership record is quarantined and its resources are never looked
up, so a profile made by then stays. With one, profile_reader answers for the profile: a
sweep that finds the process gone and the profile there quarantines the journal for good.
A clean answer is recorded as a disposal and not asked again: the profile is the
execution's and the journal one generation's, so a later generation may bring it back.
appcontainer_boundary passes that reader to mxc_reconcile; nothing builds it yet.
"""

import hashlib
import logging
import math
import os
import threading
import time

from ..infra.paths import VERIFY_KEY
from . import appcontainer_spec, isolation, mxc_ledger
from .local import (_MXC_CLAIMS, _MXC_CLAIMS_LOCK, _MXC_LIVE, _MXC_LIVE_LOCK,
                    MXC_QUIESCENCE_WAIT_S, JournalledLaunch)

log = logging.getLogger(__name__)


_PROFILE_TAG = 'appcontainer-profile:'
#: the relay's socket file in the profile folder, and the bytes of UTF-8 an AF_UNIX path holds
SOCKET = 's'
SOCKET_BYTES = 107


class LaunchError(RuntimeError):
    pass


def _profile_of(journal):
    """The profile name of the execution whose journal this is, None when the name is not one
    mxc_ledger.journal_name writes."""
    base, _, seq = str(journal).rpartition('-p')
    if base.startswith('verify_'):
        vid, _, attempt = base[len('verify_'):].rpartition('_')
        base = '%s%s.%s' % (VERIFY_KEY, vid, attempt)
    try:
        if mxc_ledger.journal_name(base, int(seq)) != journal:
            return None
    except ValueError:
        return None
    return isolation.profile_name(base)


def profile_reader(profile_exists):
    """A resource_reader for mxc_reconcile: True only when everything the record owns is that
    execution's own profile and profile_exists says False. It deletes nothing."""
    def read(journal, owner):
        name, owned = _profile_of(journal), owner['owned']
        return (name is not None and bool(owned)
                and all(entry == _PROFILE_TAG + name for entry in owned)
                and profile_exists(name) is False)
    return read


class AppContainerLaunch(JournalledLaunch):
    _resource = None        # read by MxcLaunch._separate over the shared live set

    def __init__(self, bindings, *, spec, execution_id, process_seq, ledger, broker=None,
                 pipe=None, relay=None, watchdog, seed_recheck, clock=time.monotonic,
                 pause=time.sleep,
                 quiescence_wait=MXC_QUIESCENCE_WAIT_S):
        if watchdog is None or seed_recheck is None:
            raise LaunchError('the launch needs its watchdog and its seed re-check')
        if type(quiescence_wait) not in (int, float) or not 0 <= quiescence_wait < math.inf:
            raise LaunchError('the launch needs a finite bound for its ending')
        if pipe is not None and relay is None:
            raise LaunchError('a pipe is lent to the relay alone, and there is none')
        try:
            self.journal = mxc_ledger.journal_name(execution_id, process_seq)
        except ValueError:
            raise LaunchError('the launch needs an execution id and process generation the '
                              'ledger can name') from None
        self._b = self.boundary = bindings
        self.spec, self.execution_id, self.ledger = spec, execution_id, ledger
        self.broker, self.watchdog, self.seed_recheck = broker, watchdog, seed_recheck
        self.pipe, self.relay, self._given = pipe, relay, False
        self.clock, self.pause, self.quiescence_wait = clock, pause, quiescence_wait
        self.profile = isolation.profile_name(execution_id)
        self._tag = _PROFILE_TAG + self.profile
        self.process = self.job = self.end_state = None
        self.verdict = self.facts = self._quiet_why = None
        self._started = self._ended = self._quiescent = False
        self._profile_asked = self._profile_made = False
        self._revoked = self._job_ended = False
        self._cancelled = self._starting = None
        self._end_lock = threading.RLock()
        self._wait_lock = threading.Lock()      # held while the child's handle is waited on
        self._child_lock = threading.Lock()     # held while the child's handle is read or closed
        self._close_due = self._closed = False

    # ── the start ──

    def start(self, *, job):
        with self._end_lock:                # an ending from another thread waits its turn
            if self._started or self._ended:
                raise LaunchError('the launch is already consumed')
            if job is None:
                raise LaunchError('the launch needs a Job the caller holds')
            claim = self._claim()
            try:
                if self.ledger.journal(self.journal) is not None:
                    raise LaunchError('the execution id already has a ledger journal')
                self._started, self.job = True, job
                self._starting = threading.get_ident()
                try:
                    self._steps()
                except BaseException:
                    self._end(reason=self._cancelled or 'launch failed', outcome=None)
                    raise
                with _MXC_LIVE_LOCK:        # before the claim goes: a sweep sees one of them
                    _MXC_LIVE.add(self)
            finally:
                self._starting = None
                with _MXC_CLAIMS_LOCK:
                    _MXC_CLAIMS.discard(claim)
        return self

    def _steps(self):
        b, spec = self._b, self.spec
        digest = hashlib.sha256(mxc_ledger._json({
            'argv': list(spec['argv']), 'cwd': os.fspath(spec['cwd']), 'env': spec['env'],
            'profile': self.profile,
            'relay': None if self.pipe is None else os.fspath(self.relay),
            'capabilities': list(appcontainer_spec.CAPABILITIES)})).hexdigest()
        self._check()
        self.ledger.append(self.journal, 'intent', requested_policy_digest=digest,
                           planned=[self._tag], applied=[], observed={})
        self._check()
        self._profile_asked = True
        sid, root = b.create_profile(self.profile)
        self._profile_made = True
        self._check()
        if self.pipe is None:
            self.process = b.create_suspended(self.job, spec['argv'], spec['env'], spec['cwd'],
                                              sid)
        else:
            socket = self._socket(root)
            with self.pipe.client() as handle:      # ours before the handle's close can fail
                self.process = b.create_suspended(
                    self.job, (os.fspath(self.relay), str(handle), socket, *spec['argv']),
                    spec['env'], spec['cwd'], sid, extra=handle)
            self._given = True
        child = self.process
        self._check()
        if b.is_in_job(self.job, child) is not True:
            raise LaunchError('child not in Job, not resumed')
        self.ledger.append(self.journal, 'ownership', pid=child.pid,
                           create_time=child.create_time, requested_policy_digest=digest,
                           applied=[], observed={}, owned=[self._tag])
        self.watchdog.record({'execution_id': self.journal, 'pid': child.pid,
                              'create_time': child.create_time, 'job_ref': self.job})
        self.seed_recheck()
        self._check()
        b.resume(child)
        self._check()

    def _socket(self, root):
        """Refusals name neither folder nor path: they are recorded."""
        path = os.path.join(os.fspath(root), SOCKET)
        size = len(path.encode('utf-8', 'surrogatepass'))
        if size > SOCKET_BYTES:
            raise isolation.IsolationUnavailable(
                'socket_path', 'your Windows user folder path is too long: the relay\'s socket '
                'file there would take %d bytes, and Windows allows %d' % (size, SOCKET_BYTES))
        if os.path.lexists(path):
            raise isolation.IsolationUnavailable(
                'socket_path', 'something already stands where the relay makes its socket file')
        return path

    def _check(self):
        if self._cancelled is not None or self._ended:
            raise LaunchError('the launch was cancelled while it started')

    # ── who asks on the pipe ──

    def requester(self):
        """The principal of a request on the pipe, asked for each one: Core gave the client
        end to this child alone, so it is this execution's while the child is in its Job.
        A process the child starts may hold the handle too: it is in the same Job."""
        with self._child_lock:
            if not self._given or self._ended or self._closed:
                raise LaunchError('no live child holds the pipe')
            try:
                member = self._b.is_in_job(self.job, self.process)
            except Exception as err:
                raise LaunchError('the holder of the pipe cannot be read') from err
            if member is not True:
                raise LaunchError('the holder of the pipe is not in the Job')
            return self.profile

    # ── the live child ──

    @property
    def pid(self):
        return self.process.pid

    @property
    def create_time(self):
        return self.process.create_time

    @property
    def stdin(self):
        return self.process.stdin

    @property
    def stdout(self):
        return self.process.stdout

    @property
    def stderr(self):
        return self.process.stderr

    def wait(self, timeout=None):
        """The exit code, after the ending. A wait that expires ends the execution."""
        code = failed = None
        if not self._wait_lock.acquire(blocking=False):
            raise LaunchError('the child is already being waited for')
        try:
            if self.process is None or self._ended:
                raise LaunchError('the launch has no live child to wait for')
            try:
                code = self._b.wait(self.process, timeout)
            except BaseException as err:
                failed = err
            if self._close_due:         # an ending gave up on this wait and left it to us
                self._close_once()
        finally:
            self._wait_lock.release()
        if failed is not None:          # ended outside the lock: the ending takes it too
            self._end(reason='the wait failed', outcome=None)
            raise failed
        with self._end_lock:            # an ending under way killed it: its code is no outcome
            if self._ended:
                raise LaunchError('the launch was ended while it was waited for')
            if type(code) is not int:
                self._end(reason='the child never exited', outcome=None)
                raise LaunchError('the child has not exited')
            self._end(reason='child exited', outcome=code)
        return code

    def exited(self):
        """The exit code once the child has ended, None while it runs. It ends nothing."""
        with self._child_lock:
            if self.process is None or self._ended or self._closed:
                raise LaunchError('the launch has no live child')
            return self._b.wait(self.process, 0)

    def cancel(self, *, reason='cancelled', outcome=None):
        """From inside one of the start's own steps this only asks: the start ends itself
        once the step returns, so nothing is created behind an ending already over."""
        self._cancelled = reason
        if self._starting == threading.get_ident():
            return None
        with self._end_lock:
            if not self._started:       # nothing is ours to end, the journal included
                self._ended = True
                return None
            return self._end(reason=reason, outcome=outcome)

    def close(self):
        """Ends a child that is still running; the ending closes our handles."""
        if not self._ended:
            self.cancel(reason='closed')

    # ── the two ending steps that are this launch's own ──

    def _revoke(self, execution=None):
        try:
            super()._revoke(execution)
        finally:
            if self.pipe is not None:
                self.pipe.close()
        self._revoked = True

    def _end_job_step(self, execution):
        try:
            try:
                self._b.terminate_job(self.job)
            finally:
                if self.process is not None:
                    self._stop_child()
        finally:
            if self.process is not None:
                self._close_child()
        self._job_ended = True

    def _close_child(self):
        """Closing a handle another thread waits on is undefined in Windows: when that wait
        does not return in time, the waiter closes it once it does."""
        self._close_due = True
        if not self._wait_lock.acquire(timeout=self.quiescence_wait):
            raise LaunchError('the child is still being waited for')
        try:
            self._close_once()
        finally:
            self._wait_lock.release()

    def _close_once(self):
        with self._child_lock:
            if not self._closed:
                self._b.close_process(self.process)
                self._closed = True

    def _quarantine(self, why):
        """Names the child: one that failed the Job read-back has no ownership record."""
        if self.process is not None:
            why = 'child pid %s created %s; %s' % (self.process.pid, self.process.create_time,
                                                   why)
        super()._quarantine(why)

    def _stop_child(self):
        """A child that is not in the Job is not ended by it. Neither call proves
        anything (ending an exited process fails): the read-back does."""
        for call in (lambda: self._b.terminate(self.process),
                     lambda: self._b.wait(self.process, self.quiescence_wait)):
            try:
                call()
            except Exception:
                log.debug('stopping the child of %s', self.journal, exc_info=True)

    def _read_back_step(self, execution, deadline=None):
        """True when the process and the profile are both gone, the list of what may be
        left otherwise, None when it cannot be told. The profile is deleted here, and only
        once every earlier step held."""
        if deadline is not None and self.clock() >= deadline:
            return None
        left = []
        if self.process is not None:
            started = self._b.process_started(self.process.pid)
            if started is not None and type(started) is not int:
                return None
            if started == self.process.create_time:
                left.append('process:%d' % self.process.pid)
        if not self._profile_asked:
            return left or True
        if left or not (self._revoked and self._job_ended and self._quiescent):
            return left + [self._tag]
        if self._profile_made:          # a refused create may be somebody else's profile
            self._b.delete_profile(self.profile)
        exists = self._b.profile_exists(self.profile)
        if exists is False:
            return True
        return [self._tag] if exists is True else None
