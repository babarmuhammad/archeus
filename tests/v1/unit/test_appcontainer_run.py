"""AppContainerRun over fake bindings and ordinary anonymous pipes: no process is started."""
import os
import threading

import pytest

from archeus.node import appcontainer_launch as L
from archeus.node import appcontainer_run as R
from archeus.node import mxc_native, mxc_ledger

from .test_appcontainer_launch import LAUNCH, Child, Fake, rows

BIG = 1 << 20           # many times what a pipe buffer holds
WAIT = 10


class Ends:
    """The program's side of the three pipes."""

    def __init__(self, stdin, stdout, stderr):
        self.stdin, self.stdout, self.stderr = stdin, stdout, stderr


class Host(Fake):
    """`program(ends, killed)` runs on a thread and its return is its exit code. Its ends
    are closed when it returns, except those it put in `held`: a grandchild's, which only
    the Job's end closes."""

    def __init__(self, program, *, kill_frees=True, **kw):
        super().__init__(**kw)
        self.program, self.kill_frees = program, kill_frees
        self.code, self.killed, self.held, self.parents = None, threading.Event(), [], []
        self.thread = None

    def create_suspended(self, job, argv, env, cwd, sid, extra=None):
        super().create_suspended(job, argv, env, cwd, sid, extra)
        (ir, iw), (orr, ow), (er, ew) = os.pipe(), os.pipe(), os.pipe()
        child = Child()
        child.stdin, child.stdout, child.stderr = (
            os.fdopen(iw, 'wb'), os.fdopen(orr, 'rb'), os.fdopen(er, 'rb'))
        self.parents = [child.stdin, child.stdout, child.stderr]
        self.ends = Ends(os.fdopen(ir, 'rb', 0), os.fdopen(ow, 'wb', 0),
                         os.fdopen(ew, 'wb', 0))
        return child

    def _run(self):
        try:
            self.code = self.program(self.ends, self.killed)
        except OSError:
            self.code = 1
        finally:
            for f in (self.ends.stdin, self.ends.stdout, self.ends.stderr):
                if f not in self.held:
                    f.close()

    def resume(self, proc):
        super().resume(proc)
        self.thread = threading.Thread(target=self._run)
        self.thread.start()

    def wait(self, proc, timeout):
        self._hit('wait')
        return self.code

    def terminate_job(self, job):
        super().terminate_job(job)
        self.killed.set()
        if self.thread is not None:
            self.thread.join(WAIT)
        if self.kill_frees:
            self.release()

    def close_process(self, proc):
        super().close_process(proc)
        for f in self.parents:
            f.close()

    def release(self):
        for f in self.held:
            f.close()


class Sink:
    def __init__(self):
        self.data = {'stdout': bytearray(), 'stderr': bytearray()}
        self.got = threading.Event()

    def __call__(self, name, data):
        self.data[name] += data
        self.got.set()


def no_input(size):
    return b''


def start(tmp_path, host, *, stdin=no_input, sink=None, timeout=30, output_limit=4 * BIG,
          total_limit=None, drain_s=5, ledger=None, pipe_over=None):
    launch = L.AppContainerLaunch(
        host, spec=LAUNCH, execution_id='e1', process_seq=1,
        ledger=ledger or mxc_ledger.Ledger(str(tmp_path / 'ledger')), watchdog=host,
        seed_recheck=host.recheck, quiescence_wait=0, pause=lambda s: None)
    launch.start(job='job')
    run = R.AppContainerRun(launch, timeout=timeout, output_limit=output_limit,
                            total_limit=total_limit, drain_s=drain_s,
                            pipe_over=pipe_over)
    sink = sink or Sink()
    run.process.attach(sink, stdin)
    return run, launch, sink


def settled(host, before):
    """No thread of the run or the program is left and no parent end is open."""
    for t in set(threading.enumerate()) - before:
        t.join(WAIT)
    assert set(threading.enumerate()) <= before
    assert all(f.closed for f in host.parents)


@pytest.fixture
def taken(monkeypatch):
    """Every duplicate the run makes: each must be closed by the end of a test."""
    files, real = [], R._take

    def take(stream, mode):
        files.append(real(stream, mode))
        return files[-1]
    monkeypatch.setattr(R, '_take', take)
    yield files
    assert all(f.closed for f in files)


def test_an_exit_by_itself_has_every_byte_first_and_writes_the_completion(tmp_path, taken):
    out, err = os.urandom(BIG), os.urandom(BIG)

    def program(ends, killed):
        other = threading.Thread(target=ends.stderr.write, args=(err,))
        other.start()
        view = memoryview(out)
        while view:
            view = view[ends.stdout.write(view):]
        other.join()
        return 7
    before = set(threading.enumerate())
    host = Host(program)
    run, launch, sink = start(tmp_path, host)
    assert run.wait() == 7
    assert bytes(sink.data['stdout']) == out and bytes(sink.data['stderr']) == err
    assert run.incomplete == () and launch.end_state['state'] == mxc_ledger.DEAD_CLEAN
    assert rows(launch)[-1]['op'] == 'completion'
    assert run.cancel()['reason'] == 'child exited'
    settled(host, before)


def test_output_arrives_while_the_child_runs_and_the_prompt_reaches_it_whole(tmp_path, taken):
    prompt, sink, got = os.urandom(BIG), Sink(), bytearray()

    def program(ends, killed):
        ends.stdout.write(b'ready')
        if not sink.got.wait(WAIT):         # held back by a read that waits for more
            return 3
        while True:
            chunk = ends.stdin.read(65536)
            if not chunk:
                return 0
            got.extend(chunk)
    parts = [prompt[:10], None, prompt[10:], b'']
    before = set(threading.enumerate())
    host = Host(program)
    run, _, _ = start(tmp_path, host, stdin=lambda size: parts.pop(0), sink=sink)
    assert run.wait() == 0
    assert bytes(got) == prompt
    settled(host, before)


def test_a_child_that_never_reads_its_stdin_still_ends_clean(tmp_path, taken):
    parts = [b'x' * BIG, b'']
    before = set(threading.enumerate())
    host = Host(lambda ends, killed: 0)
    run, _, _ = start(tmp_path, host, stdin=lambda size: parts.pop(0))
    assert run.wait() == 0
    settled(host, before)


def test_a_sink_slower_than_the_bound_is_not_a_held_open_stream(tmp_path, taken):
    sink, entered = Sink(), threading.Event()

    def slow(name, data):
        entered.set()
        threading.Event().wait(1.5)         # the sink's own slowness, longer than the bound
        sink(name, data)

    def program(ends, killed):
        ends.stdout.write(b'out')
        return 0 if entered.wait(WAIT) else 3       # exit only with the sink busy
    before = set(threading.enumerate())
    host = Host(program)
    run, _, _ = start(tmp_path, host, sink=slow, drain_s=0.5)
    assert run.wait() == 0
    assert run.incomplete == () and bytes(sink.data['stdout']) == b'out'
    settled(host, before)


def test_a_held_open_stream_ends_within_the_bound_and_is_said(tmp_path, taken, caplog):
    sink = Sink()

    def program(ends, killed):
        ends.stderr.write(b'late')
        host.held.append(ends.stderr)
        return 0 if sink.got.wait(WAIT) else 3
    before = set(threading.enumerate())
    host = Host(program)
    run, launch, _ = start(tmp_path, host, sink=sink, drain_s=1)
    assert run.wait() == 0
    assert run.incomplete == ('stderr',) and bytes(sink.data['stderr']) == b'late'
    assert launch.end_state['state'] == mxc_ledger.DEAD_CLEAN
    assert 'still open: stderr' in caplog.text
    settled(host, before)


def test_a_child_that_exited_after_its_pipe_ended_reports_its_exit(tmp_path, taken):
    def program(ends, killed):
        host.held.append(ends.stderr)       # the streams drain for longer than `drain_s`
        return 3
    host, over = Host(program), threading.Event()
    over.set()
    run, launch, _sink = start(tmp_path, host, drain_s=0.3, pipe_over=over)
    assert run.wait() == 3 and run.incomplete == ('stderr',)


def test_a_stream_the_end_of_the_job_does_not_free_holds_nothing_up(tmp_path, monkeypatch):
    def program(ends, killed):
        host.held.append(ends.stdout)
        return 0
    monkeypatch.setattr(R, 'JOIN_S', 1)
    before = set(threading.enumerate())
    host = Host(program, kill_frees=False)
    run, launch, _ = start(tmp_path, host, drain_s=1)
    assert run.wait() == 0
    assert run.incomplete == ('stdout',) and all(f.closed for f in host.parents)
    host.release()                          # only now can the reader left behind return
    settled(host, before)


def test_the_deadline_ends_the_run_with_its_own_reason(tmp_path, taken):
    def program(ends, killed):
        killed.wait(WAIT)
        return 1
    before = set(threading.enumerate())
    host = Host(program)
    run, launch, _ = start(tmp_path, host, timeout=0.2)
    with pytest.raises(TimeoutError):
        run.wait()
    assert launch.end_state['reason'] == 'the run passed its deadline'
    assert rows(launch)[-1]['op'] == 'quarantine'
    settled(host, before)


@pytest.mark.parametrize('limits', [dict(output_limit=1000),
                                    dict(output_limit=BIG, total_limit=1000)])
def test_an_output_limit_ends_the_run_with_its_own_reason(tmp_path, taken, limits):
    def program(ends, killed):
        ends.stdout.write(b'x' * 800)
        ends.stderr.write(b'y' * 1500)
        killed.wait(WAIT)
        return 1
    before = set(threading.enumerate())
    host = Host(program)
    run, launch, sink = start(tmp_path, host, **limits)
    with pytest.raises(mxc_native.MxcUnavailable, match='output limit'):
        run.wait()
    assert launch.end_state['reason'] == 'the run passed its output limit'
    assert len(sink.data['stderr']) <= 1000
    settled(host, before)


@pytest.mark.parametrize('how', ['cancel', 'cancelled'])
def test_a_cancel_during_a_blocked_read_returns(tmp_path, taken, how):
    def program(ends, killed):
        ends.stdout.write(b'.')
        killed.wait(WAIT)
        return 1
    before = set(threading.enumerate())
    host = Host(program)
    run, launch, sink = start(tmp_path, host)
    stop, raised = threading.Event(), []

    def drain():
        try:
            run.wait(cancelled=stop.is_set)
        except Exception as err:
            raised.append(err)
    thread = threading.Thread(target=drain)
    thread.start()
    assert sink.got.wait(WAIT)
    if how == 'cancel':
        run.cancel('stopped')
    else:
        run.stop_reason = 'stopped'
        stop.set()
    thread.join(WAIT)
    assert not thread.is_alive() and isinstance(raised[0], mxc_native.MxcUnavailable)
    assert launch.end_state['reason'] == 'stopped'
    settled(host, before)


def test_a_cancel_before_the_wait_closes_everything(tmp_path, taken):
    def program(ends, killed):
        killed.wait(WAIT)
        return 1
    before = set(threading.enumerate())
    host = Host(program)
    run, launch, _ = start(tmp_path, host)
    assert run.cancel()['reason'] == 'cancelled'
    with pytest.raises(mxc_native.MxcUnavailable, match='cancelled'):
        run.wait()
    settled(host, before)


def test_a_fault_reported_after_the_last_look_is_never_a_completion(tmp_path, taken):
    go = threading.Event()

    def program(ends, killed):
        go.wait(WAIT)
        ends.stdout.write(b'x' * 1500)
        return 0
    before = set(threading.enumerate())
    host = Host(program)
    run, launch, _ = start(tmp_path, host, output_limit=1000)
    real = launch.exited

    def exited():
        go.set()                    # inside the watch, after it looked for a fault
        host.thread.join(WAIT)
        for name in ('stdout', 'stderr'):
            run._threads[name].join(WAIT)
        return real()
    launch.exited = exited
    with pytest.raises(mxc_native.MxcUnavailable, match='output limit'):
        run.wait()
    assert launch.end_state['state'] == mxc_ledger.DEAD_UNVERIFIED
    assert 'completion' not in [r['op'] for r in rows(launch)]
    settled(host, before)


def test_a_launch_ended_underneath_after_the_exit_is_not_the_exit(tmp_path, taken):
    before = set(threading.enumerate())
    host = Host(lambda ends, killed: 0)
    run, launch, _ = start(tmp_path, host)
    real = launch.exited

    def exited():
        code = real()
        if code is not None:
            launch.cancel(reason='elsewhere')
        return code
    launch.exited = exited
    with pytest.raises(mxc_native.MxcUnavailable, match='underneath'):
        run.wait()
    settled(host, before)


class Stuck:
    """A sink whose first call does not return until `release`."""

    def __init__(self):
        self.entered, self.release, self.calls = threading.Event(), threading.Event(), []

    def __call__(self, name, data):
        self.calls.append(name)
        self.entered.set()
        self.release.wait(WAIT * 3)
        self.calls.append('returned')


def writes_both(wrote):
    def program(ends, killed):
        ends.stdout.write(b'out')
        ends.stderr.write(b'err')
        wrote.set()
        killed.wait(WAIT)
        return 1
    return program


def waiting(run, stop):
    raised = []

    def drain():
        try:
            run.wait(cancelled=stop.is_set)
        except Exception as err:
            raised.append(err)
    thread = threading.Thread(target=drain)
    thread.start()
    return thread, raised


@pytest.mark.parametrize('how', ['deadline', 'cancelled'])
def test_the_job_ends_while_a_sink_hangs_and_the_wait_returns(tmp_path, monkeypatch, caplog,
                                                              how):
    monkeypatch.setattr(R, 'JOIN_S', 0.5)
    wrote, stop, sink = threading.Event(), threading.Event(), Stuck()
    before = set(threading.enumerate())
    host = Host(writes_both(wrote))
    run, launch, _ = start(tmp_path, host, sink=sink,
                           timeout=1 if how == 'deadline' else 30)
    thread, raised = waiting(run, stop)
    try:
        assert sink.entered.wait(WAIT) and wrote.wait(WAIT)
        if how == 'cancelled':
            stop.set()
        assert host.killed.wait(WAIT), 'the Job lives while the sink hangs'
        thread.join(WAIT)
        assert not thread.is_alive() and launch.end_state is not None
        assert 'still blocked after the launch ended' in caplog.text
        assert isinstance(raised[0], TimeoutError if how == 'deadline'
                          else mxc_native.MxcUnavailable)
    finally:
        sink.release.set()
        thread.join(WAIT)
    settled(host, before)
    assert sink.calls == ['stdout', 'returned'] or sink.calls == ['stderr', 'returned']


def test_no_callback_runs_once_the_wait_has_returned(tmp_path, taken):
    wrote, stop, sink = threading.Event(), threading.Event(), Stuck()
    before = set(threading.enumerate())
    host = Host(writes_both(wrote))
    run, _, _ = start(tmp_path, host, sink=sink)
    thread, _ = waiting(run, stop)
    try:
        assert sink.entered.wait(WAIT) and wrote.wait(WAIT)
        stop.set()
        assert host.killed.wait(WAIT)
        thread.join(0.3)
        assert thread.is_alive(), 'the wait returned with a callback still running'
    finally:
        sink.release.set()
        thread.join(WAIT)
    assert not thread.is_alive() and len(sink.calls) == 2       # one call, and it returned
    settled(host, before)


def boom(*a):
    raise OSError('boom')


def waits_for_the_kill(ends, killed):
    ends.stdout.write(b'.')
    killed.wait(WAIT)
    return 1


@pytest.mark.parametrize('step', ['sink', 'stdin', 'wait', 'thread', 'terminate_job',
                                  'close_process', 'delete_profile'])
def test_a_failure_at_each_step_of_the_run_leaves_nothing(tmp_path, taken, monkeypatch, step):
    fails_in_the_bindings = step in ('wait', 'terminate_job', 'close_process',
                                     'delete_profile')
    program = waits_for_the_kill if step in ('sink', 'stdin', 'wait', 'thread') \
        else (lambda ends, killed: 0)
    before = set(threading.enumerate())
    host = Host(program, fail=step if fails_in_the_bindings else None)
    run, launch, _ = start(tmp_path, host, sink=boom if step == 'sink' else None,
                           stdin=boom if step == 'stdin' else no_input)
    if step == 'thread':
        real, started = threading.Thread.start, []

        def second_fails(thread):
            if started:
                raise RuntimeError('no thread')
            started.append(thread)
            real(thread)
        monkeypatch.setattr(threading.Thread, 'start', second_fails)
    if step in ('sink', 'stdin', 'wait'):
        with pytest.raises(OSError):
            run.wait()
    elif step == 'thread':
        with pytest.raises(mxc_native.MxcUnavailable):
            run.wait()
    else:           # the exit is the child's own; the ending is what could not be verified
        assert run.wait() == 0
    monkeypatch.undo()
    assert launch.end_state is not None
    if step != 'sink' and step != 'stdin' and step != 'thread':
        assert launch.end_state['state'] == mxc_ledger.DEAD_UNVERIFIED
    host.killed.set()
    host.release()
    for t in set(threading.enumerate()) - before:
        t.join(WAIT)
    assert set(threading.enumerate()) <= before
    if step != 'close_process':         # that fake failed before it closed anything
        assert all(f.closed for f in host.parents)


def test_a_stream_that_cannot_be_taken_closes_the_ones_already_taken(tmp_path, monkeypatch):
    made, real = [], R._take

    def second_fails(stream, mode):
        if made:
            raise OSError('no descriptor')
        made.append(real(stream, mode))
        return made[-1]
    monkeypatch.setattr(R, '_take', second_fails)

    def program(ends, killed):
        killed.wait(WAIT)
        return 1
    host = Host(program)
    with pytest.raises(OSError, match='no descriptor'):
        start(tmp_path, host)
    assert made[0].closed
    host.terminate_job('job')
