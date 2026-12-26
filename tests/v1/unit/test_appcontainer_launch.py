"""The journalled AppContainer launch (fyq1770). Every Win32 effect is a fake; the ledger
is the real one under tmp_path."""
import contextlib
import os
import threading

import pytest

from archeus.core.domain import ids
from archeus.node import appcontainer_launch as L
from archeus.node import appcontainer_spec as spec
from archeus.node import isolation, local, mxc_ledger

LAUNCH = spec.launch_spec(['claude.exe', '-p'], 'C:/work', {'PATH': 'p', 'SECRET': 's'})
TAG = 'appcontainer-profile:archeus.exec.e1'
JOURNAL = 'e1-p1'
ORDER = ['create_profile', 'create_suspended', 'is_in_job', 'watchdog',
         'recheck', 'resume']


class Crash(BaseException):
    pass


class Child:
    pid, create_time = 4242, 7
    stdin, stdout, stderr = 'in', 'out', 'err'


class Fake:
    """Bindings, watchdog and seed re-check in one: it holds what would exist on the host."""

    def __init__(self, fail=None, at=None, in_job=True):
        self.log, self.fail, self.at, self.in_job = [], fail, at or {}, in_job
        self.profiles, self.created, self.running, self.in_job_members = set(), None, False, 0
        self.jobs_terminated, self.closed = [], False

    def _hit(self, name):
        self.log.append(name)
        if name in self.at:
            self.at.pop(name)()
        if name == self.fail:
            raise OSError(name + ' failed')

    def create_profile(self, name):
        self._hit('create_profile')
        if name in self.profiles:
            raise FileExistsError(name)
        self.profiles.add(name)
        return 'S-1-15-2-fake', 'root'

    def delete_profile(self, name):
        self._hit('delete_profile')
        self.profiles.discard(name)

    def profile_exists(self, name):
        self._hit('profile_exists')
        return name in self.profiles

    def create_suspended(self, job, argv, env, cwd, sid, extra=None):
        self._hit('create_suspended')
        self.created, self.running = (argv, env, cwd, sid), True
        self.extra = extra
        self.born_in, self.in_job_members = job, int(bool(self.in_job))
        return Child()

    def is_in_job(self, job, proc):
        self._hit('is_in_job')
        return self.in_job

    def resume(self, proc):
        self._hit('resume')

    def wait(self, proc, timeout):
        self._hit('wait')
        return None if self.running and timeout == 'expired' else 0

    def terminate(self, proc):
        self._hit('terminate')
        self.running = False

    def close_process(self, proc):
        self._hit('close_process')
        self.closed = True

    def terminate_job(self, job):
        self._hit('terminate_job')
        self.jobs_terminated.append(job)
        if self.in_job_members:
            self.in_job_members, self.running = 0, False

    def job_active_processes(self, job):
        self._hit('job_count')
        return self.in_job_members

    def process_started(self, pid):
        self._hit('process_started')
        return Child.create_time if self.running else None

    def create_job(self, *args):
        self._hit('create_job')

    def close_job(self, job):
        self._hit('close_job')

    # the watchdog seam
    def record(self, job):
        self._hit('watchdog')
        self.watched = job

    def report(self, execution_id=None):
        return {'state': 'ARMED', 'reason': '', 'recorded': [JOURNAL]}

    def stand_down(self, reason=''):
        self._hit('stand_down')

    def recheck(self):
        self._hit('recheck')


class FailingLedger(mxc_ledger.Ledger):
    def __init__(self, root, op):
        super().__init__(root)
        self.op = op

    def append(self, execution_id, op, **facts):
        if op == self.op:
            raise OSError(op + ' write failed')
        return super().append(execution_id, op, **facts)


RELAY = 'C:/runtime/relay/relay.exe'


def make(tmp_path, fake, ledger=None, **kw):
    ledger = ledger or mxc_ledger.Ledger(str(tmp_path / 'ledger'))
    kw = {'watchdog': fake, 'seed_recheck': fake.recheck, 'quiescence_wait': 0, 'relay': RELAY, **kw}
    return L.AppContainerLaunch(fake, spec=LAUNCH, execution_id='e1', process_seq=1,
                                ledger=ledger, pause=lambda s: None, **kw)


def rows(launch_or_ledger):
    ledger = getattr(launch_or_ledger, 'ledger', launch_or_ledger)
    records, invalid = mxc_ledger.read_records(ledger.journal(JOURNAL) or b'', JOURNAL)
    assert not invalid
    return records


def ops(launch):
    return [r['op'] for r in rows(launch)]


def test_start_returns_a_live_child_in_the_journalled_order(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake)
    assert launch.start(job='job') is launch
    assert [c for c in fake.log if c in ORDER] == ORDER
    assert (launch.pid, launch.create_time) == (4242, 7)
    assert (launch.stdin, launch.stdout, launch.stderr) == ('in', 'out', 'err')
    assert fake.running and not fake.closed and launch.end_state is None
    assert fake.created == (('claude.exe', '-p'), {'PATH': 'p'}, 'C:/work', 'S-1-15-2-fake')
    assert 'internetClient' not in repr(fake.created)
    intent, owner = rows(launch)
    assert intent['planned'] == [TAG] and owner['owned'] == [TAG]
    assert (owner['pid'], owner['create_time']) == (4242, 7)
    assert fake.watched == {'execution_id': JOURNAL, 'pid': 4242, 'create_time': 7,
                            'job_ref': 'job'}
    launch.close()


def test_the_child_is_born_in_the_callers_job_and_read_back_next(tmp_path):
    fake = Fake()

    class Ledger(mxc_ledger.Ledger):
        def append(self, execution_id, op, **facts):
            fake.log.append(op)
            return super().append(execution_id, op, **facts)
    launch = make(tmp_path, fake, Ledger(str(tmp_path / 'ledger'))).start(job='job')
    assert fake.born_in == 'job'
    at = fake.log.index('create_suspended')
    assert fake.log[at:at + 3] == ['create_suspended', 'is_in_job', 'ownership']
    launch.close()


def test_a_crash_right_after_creation_leaves_a_child_that_is_in_the_job(tmp_path):
    fake, seen = Fake(), {}
    create = fake.create_suspended

    def created(job, *args):
        create(job, *args)
        seen.update(running=fake.running, members=fake.in_job_members, job=fake.born_in)
        raise Crash
    fake.create_suspended = created
    launch = make(tmp_path, fake)
    with pytest.raises(Crash):
        launch.start(job='job')
    assert seen == {'running': True, 'members': 1, 'job': 'job'}


def test_a_child_reported_outside_the_job_is_ended_by_its_own_handle(tmp_path):
    fake = Fake(in_job=False)
    with pytest.raises(L.LaunchError, match='not in Job'):
        make(tmp_path, fake).start(job='job')
    assert 'resume' not in fake.log and 'terminate' in fake.log and not fake.running


def test_a_verified_end_completes_and_deletes_the_profile(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake).start(job='job')
    assert launch.wait() == 0
    assert launch.end_state['state'] == mxc_ledger.DEAD_CLEAN
    assert ops(launch) == ['intent', 'ownership', 'disposal', 'completion']
    assert not fake.profiles and fake.closed and fake.jobs_terminated == ['job']


@pytest.mark.parametrize('op', ['intent', 'ownership'])
def test_a_failed_journal_write_never_resumes_and_ends_the_child(tmp_path, op):
    fake = Fake()
    launch = make(tmp_path, fake, FailingLedger(str(tmp_path / 'ledger'), op))
    with pytest.raises(OSError, match=op + ' write failed'):
        launch.start(job='job')
    assert 'resume' not in fake.log and not fake.running and not fake.profiles
    if op == 'ownership':
        assert fake.closed and ops(launch) == ['intent', 'quarantine']


def test_a_failed_watchdog_record_never_resumes_and_ends_the_child(tmp_path):
    fake = Fake(fail='watchdog')
    launch = make(tmp_path, fake)
    with pytest.raises(OSError, match='watchdog failed'):
        launch.start(job='job')
    assert 'resume' not in fake.log and not fake.running and fake.closed
    assert ops(launch) == ['intent', 'ownership', 'quarantine']


@pytest.mark.parametrize('step', ['create_profile', 'create_suspended', 'is_in_job',
                                  'recheck', 'resume'])
def test_a_fault_at_any_step_leaves_no_running_child(tmp_path, step):
    fake = Fake(fail=step)
    launch = make(tmp_path, fake)
    with pytest.raises(OSError, match=step + ' failed'):
        launch.start(job='job')
    assert not fake.running and not fake.profiles
    assert 'quarantine' in ops(launch)
    assert step == 'resume' or 'resume' not in fake.log


@pytest.mark.parametrize('in_job', ['read-back fails', 'not a member'])
def test_a_child_that_cannot_be_ended_is_named_in_the_journal(tmp_path, in_job):
    fake = Fake(in_job=False)                                   # it never joined
    fake.fail = 'is_in_job' if in_job == 'read-back fails' else None

    def refuses(proc):
        raise OSError('terminate failed')
    fake.terminate = refuses
    launch = make(tmp_path, fake)
    with pytest.raises((OSError, L.LaunchError)):
        launch.start(job='job')
    assert fake.running and fake.profiles and 'resume' not in fake.log
    assert ops(launch) == ['intent', 'quarantine']
    assert 'pid 4242' in rows(launch)[-1]['reason'] and 'created 7' in rows(launch)[-1]['reason']


def test_a_profile_that_was_there_before_is_refused_and_kept(tmp_path):
    fake = Fake()
    fake.profiles.add(TAG.split(':')[1])
    launch = make(tmp_path, fake)
    with pytest.raises(FileExistsError):
        launch.start(job='job')
    assert fake.profiles and 'delete_profile' not in fake.log
    assert 'create_suspended' not in fake.log


@pytest.mark.parametrize('missing', ['watchdog', 'seed_recheck'])
def test_a_launch_without_its_watchdog_or_seed_check_is_refused(tmp_path, missing):
    with pytest.raises(L.LaunchError, match='watchdog'):
        make(tmp_path, Fake(), **{missing: None})


@pytest.mark.parametrize('when,never', [('journal', 'intent'), ('intent', 'create_profile'),
                                        ('create_profile', 'create_suspended'),
                                        ('create_suspended', 'is_in_job')])
def test_a_cancel_stops_before_the_next_step(tmp_path, when, never):
    fake = Fake()

    class Ledger(mxc_ledger.Ledger):
        def journal(self, execution_id):
            if when == 'journal' and not fake.log:
                fake.log.append('journal')
                launch.cancel()
            return super().journal(execution_id)

        def append(self, execution_id, op, **facts):
            super().append(execution_id, op, **facts)
            fake.log.append(op)
            if op == when:
                launch.cancel()
    launch = make(tmp_path, fake, Ledger(str(tmp_path / 'ledger')))
    if when in ORDER:
        fake.at[when] = launch.cancel
    with pytest.raises(L.LaunchError, match='cancelled'):
        launch.start(job='job')
    assert never not in fake.log and not fake.running and not fake.profiles


def test_an_ending_from_inside_the_start_stops_the_resume(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake)
    fake.at['recheck'] = launch.wait
    with pytest.raises(L.LaunchError):
        launch.start(job='job')
    assert 'resume' not in fake.log and launch.end_state is not None


def test_a_cancel_during_a_wait_never_closes_the_handle_under_it(tmp_path):
    fake, waiting, killed, seen = Fake(), threading.Event(), threading.Event(), []
    inside = []

    def wait(proc, timeout):
        if timeout is not None:
            return 1
        inside.append(1)
        waiting.set()
        assert killed.wait(5)
        killed.clear()
        threading.Event().wait(0.1)         # the exit code is read after the wake-up
        inside.pop()
        return 1
    fake.wait = wait
    terminate, close = fake.terminate_job, fake.close_process
    fake.terminate_job = lambda job: (terminate(job), killed.set())
    fake.close_process = lambda proc: (seen.append(list(inside)), close(proc))
    launch = make(tmp_path, fake, quiescence_wait=5).start(job='job')
    got = []

    def waiter():
        try:
            got.append(launch.wait())
        except L.LaunchError as err:
            got.append(str(err))
    thread = threading.Thread(target=waiter, daemon=True)
    thread.start()
    assert waiting.wait(5)
    launch.cancel(reason='stopped')
    thread.join(5)
    assert seen == [[]], 'closed while another thread was waiting on it'
    assert got == ['the launch was ended while it was waited for']
    assert not fake.profiles


def test_a_handle_still_waited_on_at_the_bound_is_left_open(tmp_path):
    fake, waiting, release = Fake(), threading.Event(), threading.Event()

    def wait(proc, timeout):
        if timeout is None:
            waiting.set()
            release.wait(5)
        return 1
    fake.wait = wait
    launch = make(tmp_path, fake, quiescence_wait=0.05).start(job='job')
    got = []

    def waiter():
        try:
            got.append(launch.wait())
        except L.LaunchError as err:
            got.append(str(err))
    thread = threading.Thread(target=waiter, daemon=True)
    thread.start()
    assert waiting.wait(5)
    launch.cancel()
    assert not fake.closed and fake.profiles
    _stays(fake, launch)
    release.set()
    thread.join(5)
    assert got == ['the launch was ended while it was waited for']
    assert fake.log.count('close_process') == 1, 'the waiter closes what the ending could not'


def test_a_second_waiter_is_refused_at_once(tmp_path):
    fake, waiting, release = Fake(), threading.Event(), threading.Event()

    def wait(proc, timeout):
        if timeout is None:
            waiting.set()
            release.wait(5)
        return 0
    fake.wait = wait
    launch = make(tmp_path, fake).start(job='job')
    got = []
    thread = threading.Thread(target=lambda: got.append(launch.wait()), daemon=True)
    second = threading.Thread(target=lambda: got.append(_refusal(launch)), daemon=True)
    thread.start()
    assert waiting.wait(5)
    second.start()
    second.join(2)
    assert got == ['the child is already being waited for'] and launch.end_state is None
    release.set()
    thread.join(5)
    assert got[1:] == [0] and launch.end_state['state'] == mxc_ledger.DEAD_CLEAN


def _refusal(launch):
    try:
        return launch.wait(0.01)
    except L.LaunchError as err:
        return str(err)


@pytest.mark.parametrize('bound', [-1, float('inf'), float('nan'), None, True, '1'])
def test_a_bound_that_is_no_bound_is_refused(tmp_path, bound):
    with pytest.raises(L.LaunchError, match='bound'):
        make(tmp_path, Fake(), quiescence_wait=bound)


@pytest.mark.parametrize('answer', [False, 1])
def test_only_a_true_membership_answer_resumes(tmp_path, answer):
    fake = Fake(in_job=answer)
    with pytest.raises(L.LaunchError):
        make(tmp_path, fake).start(job='job')
    assert 'resume' not in fake.log and not fake.running


@pytest.mark.parametrize('step', ORDER)
def test_cancel_during_start_ends_it_and_nothing_is_left(tmp_path, step):
    fake = Fake()
    launch = make(tmp_path, fake)
    fake.at[step] = lambda: launch.cancel()
    with pytest.raises(L.LaunchError, match='cancelled'):
        launch.start(job='job')
    assert not fake.running and not fake.profiles
    if step != 'resume':
        assert 'resume' not in fake.log


def test_cancel_from_another_thread_waits_for_the_start_and_stops_the_resume(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake)
    other = threading.Thread(target=launch.cancel, daemon=True)

    def cancel_elsewhere():
        other.start()
        other.join(0.5)
    fake.at['create_suspended'] = cancel_elsewhere
    with pytest.raises(L.LaunchError, match='cancelled'):
        launch.start(job='job')
    other.join(5)
    assert not other.is_alive() and 'resume' not in fake.log and not fake.profiles


def test_cancel_of_a_running_child_is_never_reported_as_an_outcome(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake).start(job='job')
    state = launch.cancel(reason='stopped')
    assert state['state'] == mxc_ledger.DEAD_UNVERIFIED
    assert not fake.running and not fake.profiles
    assert ops(launch) == ['intent', 'ownership', 'quarantine']
    assert launch.cancel() is state and fake.log.count('terminate_job') == 1
    with pytest.raises(L.LaunchError):
        launch.wait()


def test_the_same_execution_id_is_refused_while_starting_and_afterwards(tmp_path):
    fake, other = Fake(), Fake()
    ledger = mxc_ledger.Ledger(str(tmp_path / 'ledger'))
    refused = []

    def second():
        with pytest.raises(Exception, match='already') as err:
            make(tmp_path, other, ledger).start(job='job')
        refused.append(err)
    fake.at['create_profile'] = second
    launch = make(tmp_path, fake, ledger).start(job='job')
    duplicate = make(tmp_path, other, ledger)
    with pytest.raises(L.LaunchError, match='journal'):
        duplicate.start(job='job')
    assert duplicate.cancel() is None
    assert refused and other.log == [] and fake.running
    assert ops(launch) == ['intent', 'ownership']
    launch.close()


def test_a_launch_is_consumed_once(tmp_path):
    launch = make(tmp_path, Fake())
    with pytest.raises(L.LaunchError, match='Job'):
        launch.start(job=None)
    launch.start(job='job')
    with pytest.raises(L.LaunchError, match='consumed'):
        launch.start(job='job')
    launch.close()


def _stays(fake, launch):
    assert launch.end_state['state'] == mxc_ledger.DEAD_UNVERIFIED
    records = rows(launch)
    assert records[-1]['op'] == 'quarantine' and records[0]['planned'] == [TAG]


@pytest.mark.parametrize('step', ['terminate_job', 'close_process', 'process_started',
                                  'job_count', 'delete_profile', 'profile_exists'])
def test_a_failed_cleanup_is_quarantined_with_the_profile_recorded(tmp_path, step):
    fake = Fake()
    launch = make(tmp_path, fake).start(job='job')
    fake.fail = step
    assert launch.wait() == 0
    _stays(fake, launch)
    if step != 'profile_exists':
        assert fake.profiles, 'deleted a profile on an unverified end'


@pytest.mark.parametrize('broken', [
    ('delete_profile', lambda name: None),
    ('profile_exists', lambda name: None),
    ('job_active_processes', lambda job: 1),
    ('process_started', lambda pid: Child.create_time),
    ('process_started', lambda pid: 'unreadable')])
def test_a_read_back_that_is_not_absence_is_never_clean(tmp_path, broken):
    fake = Fake()
    launch = make(tmp_path, fake).start(job='job')
    setattr(fake, *broken)
    launch.wait()
    _stays(fake, launch)
    if broken[0] in ('job_active_processes', 'process_started'):
        assert 'delete_profile' not in fake.log


def test_another_process_under_the_same_pid_is_not_the_child(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake).start(job='job')
    fake.process_started = lambda pid: Child.create_time + 1
    launch.wait()
    assert launch.end_state['state'] == mxc_ledger.DEAD_CLEAN and not fake.profiles


def test_a_failed_revoke_keeps_the_profile(tmp_path):
    class Broker:
        def revoke(self, execution_id):
            raise OSError('revoke failed')

    fake = Fake()
    launch = make(tmp_path, fake, broker=Broker()).start(job='job')
    launch.wait()
    _stays(fake, launch)
    assert fake.profiles and not fake.running


def test_a_wait_that_expires_ends_the_child(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake).start(job='job')
    with pytest.raises(L.LaunchError, match='not exited'):
        launch.wait('expired')
    assert not fake.running and launch.end_state is not None


@pytest.mark.parametrize('error', [OSError('wait failed'), L.LaunchError('wait failed'),
                                   KeyboardInterrupt('wait failed')])
def test_a_wait_that_fails_ends_the_child(tmp_path, error):
    fake = Fake()
    launch = make(tmp_path, fake).start(job='job')

    def wait(proc, timeout):
        if timeout is None:
            raise error
        return 0
    fake.wait = wait
    with pytest.raises(type(error), match='wait failed'):
        launch.wait()
    assert not fake.running and fake.closed
    assert launch.end_state['state'] == mxc_ledger.DEAD_UNVERIFIED


def test_a_restart_sweep_leaves_a_live_launch_alone(tmp_path):
    fake = Fake()
    ledger = mxc_ledger.Ledger(str(tmp_path / 'ledger'))
    seen = []
    fake.at['create_suspended'] = lambda: seen.append(
        local.mxc_reconcile(ledger, lambda pid: None, lambda *a: True))
    launch = make(tmp_path, fake, ledger).start(job='job')
    seen.append(local.mxc_reconcile(ledger, lambda pid: None, lambda *a: True))
    assert seen == [{}, {}]
    launch.close()


@pytest.mark.parametrize('step', ORDER + ['after_resume'])
def test_a_crash_after_each_step_leaves_a_journal_that_names_what_exists(tmp_path, step):
    """A real crash runs no handler, so the journal is read as it was at that instant."""
    fake = Fake()
    ledger = mxc_ledger.Ledger(str(tmp_path / 'ledger'))
    snapshot = tmp_path / 'snapshot'
    seen = {}

    def crash():
        snapshot.mkdir()
        for path in (tmp_path / 'ledger').iterdir():
            (snapshot / path.name).write_bytes(path.read_bytes())
        seen.update(profiles=set(fake.profiles), running=fake.running)
        raise Crash
    if step == 'after_resume':
        resume = fake.resume

        def resumed(proc):
            resume(proc)
            crash()
        fake.resume = resumed
    else:
        fake.at[step] = crash
    with pytest.raises(Crash):
        make(tmp_path, fake, ledger).start(job='job')

    after = mxc_ledger.Ledger(str(snapshot))
    records = rows(after)
    assert records[0]['planned'] == [TAG]
    owned = ORDER.index('watchdog') <= ORDER.index(step) if step in ORDER else True
    assert [r['op'] for r in records] == (['intent', 'ownership'] if owned else ['intent'])
    state = after.reconcile(lambda pid: Child.create_time if seen['running'] else None,
                            lambda execution_id, owner: not seen['profiles'])[JOURNAL]
    if owned:
        assert (records[1]['pid'], records[1]['create_time']) == (4242, 7)
        assert state == mxc_ledger.STILL_RUNNING
        state = mxc_ledger.reconcile(
            {JOURNAL: after.journal(JOURNAL)}, lambda pid: None,
            lambda execution_id, owner: not seen['profiles'])[JOURNAL]
    assert state == mxc_ledger.DEAD_UNVERIFIED


@pytest.mark.parametrize('path', ['wait', 'cancel', 'close', 'failed_start', 'failed_cleanup'])
def test_the_callers_job_is_never_created_or_closed(tmp_path, path):
    fake = Fake(fail='is_in_job' if path == 'failed_start' else None)
    launch = make(tmp_path, fake)
    if path == 'failed_start':
        with pytest.raises(OSError):
            launch.start(job='job')
    else:
        launch.start(job='job')
        fake.fail = 'delete_profile' if path == 'failed_cleanup' else None
        getattr(launch, 'wait' if path == 'failed_cleanup' else path)()
    assert launch.end_state is not None and fake.jobs_terminated == ['job']
    assert not {'create_job', 'close_job'} & set(fake.log)


def test_launch_spec_carries_no_proxy_key_and_zero_capabilities():
    assert spec.CAPABILITIES == ()
    assert {'proxy_url', 'networkProxy', 'hostLoopback', 'capabilities'}.isdisjoint(LAUNCH)


# ── the restart reader for the launch's own profile ──

def owned_journal(tmp_path, owned, key='e1'):
    ledger = mxc_ledger.Ledger(str(tmp_path / 'ledger'))
    name = mxc_ledger.journal_name(key, 1)
    ledger.append(name, 'intent', requested_policy_digest='0' * 64, planned=[], applied=[],
                  observed={})
    ledger.append(name, 'ownership', pid=4242, create_time=7, requested_policy_digest='0' * 64,
                  applied=[], observed={}, owned=owned)
    return ledger, name


def restart(ledger, name, exists):
    return ledger.reconcile(lambda pid: None, L.profile_reader(exists))[name]


def test_a_restart_after_the_profile_was_deleted_reads_a_clean_state(tmp_path):
    fake, ledger = Fake(), mxc_ledger.Ledger(str(tmp_path / 'ledger'))
    launch = make(tmp_path, fake, ledger).start(job='job')
    snapshot = tmp_path / 'snapshot'

    def as_a_crash_would_leave_it():
        snapshot.mkdir()
        for path in (tmp_path / 'ledger').iterdir():
            (snapshot / path.name).write_bytes(path.read_bytes())
    fake.at['profile_exists'] = as_a_crash_would_leave_it       # right after delete_profile
    launch.wait()
    assert restart(mxc_ledger.Ledger(str(snapshot)), JOURNAL, fake.profile_exists) \
        == mxc_ledger.DEAD_CLEAN
    assert fake.log.count('delete_profile') == 1, 'the reader only reads'


def kept(ledger, name):
    return [r['op'] for r in mxc_ledger.read_records(ledger.journals()[name], name)[0]]


def test_a_clean_answer_is_kept_when_a_later_launch_uses_the_same_profile(tmp_path):
    ledger, name = owned_journal(tmp_path, [TAG])
    assert restart(ledger, name, lambda n: False) == mxc_ledger.DEAD_CLEAN
    assert kept(ledger, name) == ['intent', 'ownership', 'disposal']
    # the profile is there again, and Windows gave the old process number to another program
    again = mxc_ledger.Ledger(ledger.root)
    assert again.reconcile(lambda pid: 99, L.profile_reader(lambda n: True)) \
        == {name: mxc_ledger.DEAD_CLEAN}
    assert kept(again, name) == ['intent', 'ownership', 'disposal']


def test_a_clean_answer_that_cannot_be_written_does_not_stop_the_sweep(tmp_path, monkeypatch):
    ledger, first = owned_journal(tmp_path, [TAG])
    ledger, second = owned_journal(tmp_path, ['appcontainer-profile:archeus.exec.e2'], 'e2')
    real = ledger.append

    def full(name, op, **facts):
        if name == first:
            raise OSError('no space left')
        return real(name, op, **facts)
    monkeypatch.setattr(ledger, 'append', full)
    with pytest.raises(OSError, match='no space'):
        restart(ledger, second, lambda n: False)
    assert kept(ledger, first) == ['intent', 'ownership'] and kept(ledger, second)[-1] == 'disposal'


def test_the_reader_asks_for_the_verifier_attempts_own_name(tmp_path):
    key = 'verify/%s.3' % ids.new_id('verification')
    ledger, name = owned_journal(tmp_path, ['appcontainer-profile:' + isolation.profile_name(key)],
                                 key)
    asked = []
    assert restart(ledger, name, lambda n: asked.append(n) or False) == mxc_ledger.DEAD_CLEAN
    assert asked == [isolation.profile_name(key)]


def _raises(name):
    raise OSError('cannot be read')


@pytest.mark.parametrize('owned,exists', [
    ([TAG], lambda n: True),
    ([TAG], lambda n: None),
    ([TAG], lambda n: 0),
    ([TAG], _raises),
    ([], lambda n: False),
    (['archeus.exec.e1'], lambda n: False),
    (['grant:C:/work'], lambda n: False),
    ([{'resource': TAG}], lambda n: False),
    (['appcontainer-profile:'], lambda n: False),
    (['appcontainer-profile:archeus.exec.e2'], lambda n: False),
    (['appcontainer-profile:archeus.exec.E1'], lambda n: False),
    (['appcontainer-profile:../e1'], lambda n: False),
    ([TAG, 'appcontainer-profile:archeus.exec.e2'], lambda n: False),
    ([TAG, 'grant:C:/work'], lambda n: False),
], ids=['present', 'unknown', 'falsy', 'raises', 'empty', 'no-kind', 'other-kind', 'not-a-string',
        'no-name', 'foreign', 'other-case', 'malformed', 'mixed-foreign', 'mixed-kind'])
def test_the_reader_never_calls_anything_else_clean(tmp_path, owned, exists):
    ledger, name = owned_journal(tmp_path, owned)
    assert restart(ledger, name, exists) == mxc_ledger.DEAD_UNVERIFIED


@pytest.mark.parametrize('journal', ['e1', 'e1-p0', 'e1-p01', 'verify_x-p1', 'e-1-p1', None])
def test_the_reader_refuses_a_journal_name_no_launch_writes(journal):
    assert L.profile_reader(lambda n: False)(journal, {'owned': [TAG]}) is not True


# ── Core's pipe: lent to the one creation, answered for by the launch (owner Q474) ──

class Pipe:
    """PipePair's contract: the client end is lent once and is closed on the way out."""

    def __init__(self, fake, fail=None):
        self.fake, self.fail, self.lent = fake, fail, 0

    @contextlib.contextmanager
    def client(self):
        self.lent += 1
        try:
            yield 77
        finally:
            self.fake._hit('client_closed')

    def close(self):
        self.fake._hit('pipe_closed')
        if self.fail:
            raise OSError(self.fail)


class Broker:
    def __init__(self, fake):
        self.fake = fake

    def revoke(self, execution_id):
        self.fake._hit('revoke')


def test_the_client_end_goes_to_the_one_creation_and_is_closed_before_the_child_runs(tmp_path):
    fake = Fake()
    pipe = Pipe(fake)
    launch = make(tmp_path, fake, pipe=pipe).start(job='job')
    assert (fake.extra, pipe.lent) == (77, 1)
    # or the relay holds what it cannot name
    assert fake.created[0] == (RELAY, '77', os.path.join('root', 's'), 'claude.exe', '-p')
    assert fake.created[1] == {'PATH': 'p'}
    steps = [c for c in fake.log if c in ORDER + ['client_closed']]
    assert steps == ORDER[:2] + ['client_closed'] + ORDER[2:]
    assert 'pipe_closed' not in fake.log
    launch.close()


def test_without_a_pipe_the_child_inherits_nothing_more_and_nobody_is_answered_for(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake).start(job='job')
    assert fake.extra is None
    with pytest.raises(L.LaunchError):
        launch.requester()
    launch.close()


def test_the_pipe_is_closed_after_the_grant_and_before_the_job(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake, pipe=Pipe(fake), broker=Broker(fake)).start(job='job')
    launch.wait()
    ending = [c for c in fake.log if c in ('revoke', 'pipe_closed', 'terminate_job')]
    assert ending == ['revoke', 'pipe_closed', 'terminate_job']
    assert launch.end_state['state'] == mxc_ledger.DEAD_CLEAN


@pytest.mark.parametrize('step', ['create_profile', 'create_suspended', 'client_closed',
                                  'is_in_job', 'recheck', 'resume'])
def test_a_failed_start_closes_the_pipe_and_leaves_no_child(tmp_path, step):
    fake = Fake(fail=step)
    launch = make(tmp_path, fake, pipe=Pipe(fake))
    with pytest.raises(OSError, match=step + ' failed'):
        launch.start(job='job')
    assert 'pipe_closed' in fake.log and not fake.running
    assert fake.closed == (step not in ('create_profile', 'create_suspended'))
    with pytest.raises(L.LaunchError):
        launch.requester()


def test_a_pipe_that_does_not_close_is_no_clean_end(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake, pipe=Pipe(fake, fail='close refused')).start(job='job')
    launch.wait()
    _stays(fake, launch)
    assert fake.profiles and not fake.running


def test_a_failed_revoke_still_closes_the_pipe(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake, pipe=Pipe(fake), broker=Broker(fake)).start(job='job')
    fake.fail = 'revoke'
    launch.wait()
    assert 'pipe_closed' in fake.log
    _stays(fake, launch)


def test_the_requester_is_the_execution_the_grant_is_bound_to(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake, pipe=Pipe(fake))
    with pytest.raises(L.LaunchError):
        launch.requester()                                  # nothing holds the pipe yet
    launch.start(job='job')
    assert launch.requester() == isolation.profile_name('e1')      # BrokerBinding.principal
    fake.in_job = False
    with pytest.raises(L.LaunchError):
        launch.requester()
    fake.in_job = True
    launch.wait()
    with pytest.raises(L.LaunchError):
        launch.requester()


@pytest.mark.parametrize('step', ['revoke', 'pipe_closed', 'terminate_job'])
def test_an_ending_launch_answers_for_nobody_before_the_child_is_gone(tmp_path, step):
    fake, got = Fake(), []
    launch = make(tmp_path, fake, pipe=Pipe(fake), broker=Broker(fake)).start(job='job')

    def ask():
        assert fake.running and not fake.closed
        with pytest.raises(L.LaunchError):
            launch.requester()
        got.append(step)
    fake.at[step] = ask
    launch.close()
    assert got == [step]


def test_a_membership_that_cannot_be_read_answers_for_nobody(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake, pipe=Pipe(fake)).start(job='job')
    fake.fail = 'is_in_job'
    with pytest.raises(L.LaunchError):
        launch.requester()
    fake.fail = None
    launch.close()


def test_a_request_never_reads_a_child_whose_handle_is_being_closed(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake, pipe=Pipe(fake)).start(job='job')
    reading, closing, seen = threading.Event(), threading.Event(), []

    def member(job, proc):
        reading.set()
        closing.wait(0.3)
        seen.append(fake.closed)
        return True
    fake.is_in_job = member
    t = threading.Thread(target=launch.requester)
    t.start()
    assert reading.wait(5)
    fake.at['close_process'] = closing.set
    launch.close()
    t.join(5)
    assert not t.is_alive() and seen == [False]


def test_the_first_request_is_answered_while_the_start_is_still_returning(tmp_path):
    fake = Fake()
    launch = make(tmp_path, fake, pipe=Pipe(fake))
    got = []

    def ask():
        t = threading.Thread(target=lambda: got.append(launch.requester()))
        t.start()
        t.join(5)
    fake.at['resume'] = ask
    launch.start(job='job')
    assert got == [launch.profile]
    launch.close()


def test_a_pipe_without_a_relay_is_refused(tmp_path):
    fake = Fake()
    with pytest.raises(L.LaunchError, match='relay'):
        make(tmp_path, fake, pipe=Pipe(fake), relay=None)


class Rooted(Fake):
    def __init__(self, root, **kw):
        super().__init__(**kw)
        self.root = root

    def create_profile(self, name):
        sid, _ = super().create_profile(name)
        return sid, self.root


@pytest.mark.parametrize('extra, refused', [(0, False), (1, True)])
def test_the_socket_path_is_at_most_107_bytes_of_utf8(tmp_path, extra, refused):
    # two bytes a letter: the bound is the bytes, not the letters
    room = 107 - len(os.path.join('', 's')) - len(os.sep)
    root = '\u00e9' * (room // 2) + 'x' * (room % 2 + extra)
    assert len(os.path.join(root, 's').encode()) == 107 + extra
    fake = Rooted(root)
    launch = make(tmp_path, fake, pipe=Pipe(fake))
    if not refused:
        launch.start(job='job')
        assert fake.created[0][2] == os.path.join(root, 's')
        launch.close()
        return
    with pytest.raises(isolation.IsolationUnavailable) as err:
        launch.start(job='job')
    assert err.value.reason == 'socket_path' and '107' in err.value.detail
    assert root[:8] not in str(err.value)
    assert fake.created is None and not fake.profiles and 'pipe_closed' in fake.log


def test_something_standing_where_the_socket_goes_is_refused(tmp_path):
    (tmp_path / 's').write_text('stale')
    fake = Rooted(str(tmp_path))
    with pytest.raises(isolation.IsolationUnavailable, match='socket_path') as err:
        make(tmp_path, fake, pipe=Pipe(fake)).start(job='job')
    assert str(tmp_path) not in str(err.value)
    assert fake.created is None and not fake.profiles
