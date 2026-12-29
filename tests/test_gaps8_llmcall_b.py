"""T-1327: the highest-risk uncovered branches of claude_sessions/llmcall.py
`run_headless` — the card's source slice, lines 96-157 at tip 6b1a30b8, which
in this worktree is `run_headless` itself at lines 97-170 (the card's per-
candidate numbers run 4-9 lines short of this worktree, so every line below
is a WORKTREE line). Denial/fail-closed first, then boundaries, then error
paths. These are hand-picked candidate branches, not measured coverage.

Selected branches (worktree line -> what the probe pins):
1. 119-120   Popen failure: Result(None, '', '', 'could not start <argv0>: ...',
             False) and on_spawn never called.
2. 121-122   on_spawn receives the Popen object before communicate runs.
3. 142-151   non-zero exit: quota.note_failure gets the FULL stdout envelope,
             events.record exactly once, the Result carries the exit code.
4. 125-130   cancel set while running calls kill_tree; a process that already
             finished (poll() is not None) is never killed.
5. 153-159   TimeoutExpired: the tree is reaped, the timeout message recorded,
             a timed_out Result returned.
6. 160-162   a generic communicate exception kills the tree and its text is
             the error.
7. 167-170   finally sets done and joins the watcher on the success, timeout
             and exception paths (no watcher thread outlives the call).
8. 145       the error text sent to events is cut to 300 characters.
9. 152       exit 0 returns stripped stdout with empty error and no quota or
             events call.
10. 132-135  cancel None starts no watcher thread and the call completes
             normally (control).
Extra (outside the card's ten): 163-166 BaseException reaps the tree and
propagates.

Seams: a fake subprocess.Popen (communicate/poll/returncode plus the
stdin/stdout/stderr and kill/wait attributes _reap touches), fake
proc.kill_tree, fake quota.note_failure and events.record, a threading.Event
for cancel. No child process is started, nothing is written outside tmp_path,
no environment value is read, sleeps stay under 0.2 s and every started
thread is joined in a finally.

Covered elsewhere, not repeated: the argv/mark construction and the
failure_reason extraction (tests/test_gaps8_llmcall_a.py), the real-subprocess
success/failure/timeout/cancel smoke paths (tests/test_p05_seams.py), and
capture_output=False, cwd/env/timeout plumbing (tests/test_gaps21_llmcall_a.py).
"""

import subprocess
import threading

import pytest

from claude_sessions import events, llmcall, proc, quota


class FakeProc:
    """Everything `run_headless` and `_reap` touch on a Popen, and nothing else:
    the pipe attributes are None so `_close_pipes` skips them, and kill/wait
    record calls so the tests can prove `_reap`'s missed-kill branch did NOT
    run when it should not have."""

    def __init__(self, rc=0, stdout='', comm=None):
        self.pid = 4242
        self.returncode = rc
        self.running = False
        self.stdin = self.stdout = self.stderr = None
        self.kills = []
        self.waits = []
        self._stdout = stdout
        self._comm = comm

    def poll(self):
        return None if self.running else self.returncode

    def communicate(self, input=None, timeout=None):
        if self._comm is not None:
            return self._comm(self, timeout)
        return (self._stdout, None)

    def kill(self):
        self.kills.append('kill')

    def wait(self, timeout=None):
        self.waits.append(timeout)


@pytest.fixture
def rig(monkeypatch):
    class Rig:
        pass

    r = Rig()
    r.log, r.procs, r.killed, r.noted, r.recorded = [], [], [], [], []
    r.make = lambda cmd: FakeProc()
    r.spawn_error = None
    r.on_kill = None

    def fake_popen(cmd, **kw):
        r.log.append('popen')
        if r.spawn_error is not None:
            raise r.spawn_error
        p = r.make(cmd)
        r.procs.append(p)
        return p

    def fake_kill(p):
        r.killed.append(p)
        p.running = False
        p.returncode = -9
        if r.on_kill is not None:
            r.on_kill(p)

    monkeypatch.setattr(subprocess, 'Popen', fake_popen)
    monkeypatch.setattr(proc, 'kill_tree', fake_kill)
    monkeypatch.setattr(events, 'record', lambda src, msg, **kw: r.recorded.append((src, msg, kw)))
    monkeypatch.setattr(quota, 'note_failure', lambda args, env, text: r.noted.append((args, env, text)))
    return r


def _new_threads(before):
    return [t for t in threading.enumerate() if t not in before]


def _join_new(before):
    for t in _new_threads(before):
        t.join(2.0)


CMD = ['claude', '-p', '--max-turns', '20']


def test_popen_failure_names_the_program_and_never_spawns_on_spawn(rig):
    # branch 119-120: catches deleting the early return or calling on_spawn
    # from the Popen-failure path
    rig.spawn_error = OSError('no such file')
    spawned = []
    res = llmcall.run_headless(['no-such-exe-xyz'], 'x', on_spawn=spawned.append)
    assert res.returncode is None and res.stdout == '' and not res.timed_out
    assert res.error.startswith('could not start ') and 'no such file' in res.error
    assert spawned == []                      # on_spawn must never see a failed spawn
    assert rig.log == ['popen'] and rig.killed == [] and rig.recorded == []


def test_popen_failure_error_names_argv0_without_brackets(rig):
    # branch 120: catches building the message from the whole argv or from ''
    rig.spawn_error = OSError('no such file')
    res = llmcall.run_headless(['no-such-exe-xyz'], 'x')
    assert res.error.startswith('could not start no-such-exe-xyz: ')


def test_on_spawn_gets_the_popen_before_communicate(rig):
    # branch 121-122: catches moving on_spawn after communicate, or inverting
    # the `is not None` guard so it never runs
    seen = []

    def comm(p, timeout):
        seen.append('communicate')
        return ('ok', None)

    rig.make = lambda cmd: FakeProc(comm=comm)
    res = llmcall.run_headless(CMD, 'x', on_spawn=lambda p: seen.append(('on_spawn', p)))
    assert seen == [('on_spawn', rig.procs[0]), 'communicate']
    assert res == (0, 'ok', '', '', False)


def test_nonzero_exit_records_once_with_the_full_envelope(rig):
    # branch 142-151: catches dropping note_failure, passing the extracted
    # sentence instead of the envelope, recording twice or losing detail
    envelope = '{"result": "limit hit", "usage": {"input_tokens": 1}}'
    rig.make = lambda cmd: FakeProc(rc=3, stdout=envelope)
    res = llmcall.run_headless(CMD, 'x')
    assert res.returncode == 3 and not res.timed_out
    assert res.reason == 'limit hit'
    assert res.error == 'claude exited 3: limit hit'
    assert rig.noted == [(CMD, None, envelope)]          # the FULL envelope, env included
    assert rig.recorded == [('subprocess', 'claude exited 3: limit hit', {'detail': 'claude -p'})]
    assert rig.killed == []                               # a dead exit code kills no tree


def test_cancel_while_running_kills_the_tree_once(rig):
    # branch 125-130: deleting kill_tree, or inverting the poll() guard so a
    # finished process is killed, fails this test
    cancel = threading.Event()
    killed = threading.Event()
    rig.on_kill = lambda p: killed.set()

    def comm(p, timeout):
        cancel.set()
        killed.wait(2.0)
        return ('', None)

    def make(cmd):
        p = FakeProc(comm=comm)
        p.running = True
        return p

    rig.make = make
    before = set(threading.enumerate())
    try:
        llmcall.run_headless(CMD, 'x', cancel=cancel)
    finally:
        cancel.set()
        _join_new(before)
    assert rig.killed == [rig.procs[0]]


def test_cancel_after_the_process_finished_kills_nothing(rig):
    # branch 129: inverting or dropping `p.poll() is None` into a plain kill
    # fails this test — communicate holds the call open (one 0.1 s event wait)
    # so the watcher really reaches the poll() guard before `done` is set
    cancel = threading.Event()

    def comm(p, timeout):
        cancel.set()
        threading.Event().wait(0.1)      # the watcher checks poll() while done is still clear
        return ('ok', None)

    rig.make = lambda cmd: FakeProc(comm=comm)
    before = set(threading.enumerate())
    try:
        res = llmcall.run_headless(CMD, 'x', cancel=cancel)
    finally:
        cancel.set()
        _join_new(before)
    assert res == (0, 'ok', '', '', False)
    assert rig.killed == []


def test_timeout_kills_the_tree_and_records_the_timeout(rig):
    # branch 153-159: dropping _reap, the events.record or the timed_out
    # flag each fail this test
    def comm(p, timeout):
        raise subprocess.TimeoutExpired(CMD, timeout)

    rig.make = lambda cmd: FakeProc(comm=comm)
    res = llmcall.run_headless(CMD, 'x', timeout=7)
    assert res.returncode is None and res.stdout == '' and res.timed_out
    assert res.error.startswith('timed out after 7s') and 'OmniRoute' in res.error
    assert rig.killed == [rig.procs[0]]
    assert rig.recorded == [('subprocess', res.error, {'detail': 'claude -p'})]


def test_timeout_with_cancel_still_joins_the_watcher(rig):
    # branch 167-170 on the timeout path: without done.set()/join the watcher
    # thread outlives the call (and a watcher that killed unasked would show
    # up as a second kill_tree entry)
    cancel = threading.Event()

    def comm(p, timeout):
        raise subprocess.TimeoutExpired(CMD, timeout)

    def make(cmd):
        p = FakeProc(comm=comm)
        p.running = True
        return p

    rig.make = make
    before = set(threading.enumerate())
    try:
        res = llmcall.run_headless(CMD, 'x', timeout=7, cancel=cancel)
        assert res.timed_out
        assert rig.killed == [rig.procs[0]]     # exactly the _reap kill, never the watcher's
        assert not any(t.is_alive() for t in _new_threads(before))
    finally:
        cancel.set()
        _join_new(before)


def test_generic_communicate_exception_kills_the_tree_and_returns_its_text(rig):
    # branch 160-162: dropping _reap or returning a canned error instead of
    # str(e) fails this test
    def comm(p, timeout):
        raise RuntimeError('pipe broke')

    rig.make = lambda cmd: FakeProc(comm=comm)
    res = llmcall.run_headless(CMD, 'x')
    assert res == (None, '', '', 'pipe broke', False)
    assert rig.killed == [rig.procs[0]]
    assert rig.procs[0].kills == []             # p.kill() belongs to the timeout fallback only
    assert rig.noted == [] and rig.recorded == []


def test_generic_exception_with_cancel_still_joins_the_watcher(rig):
    # branch 167-170 on the exception path: without done.set()/join the
    # watcher thread outlives the call
    cancel = threading.Event()

    def comm(p, timeout):
        raise RuntimeError('pipe broke')

    rig.make = lambda cmd: FakeProc(comm=comm)
    before = set(threading.enumerate())
    try:
        res = llmcall.run_headless(CMD, 'x', cancel=cancel)
        assert res == (None, '', '', 'pipe broke', False)
        assert rig.killed == [rig.procs[0]]     # the _reap kill only
        assert not any(t.is_alive() for t in _new_threads(before))
    finally:
        cancel.set()
        _join_new(before)


def test_watcher_thread_is_stopped_when_the_call_returns(rig):
    # branch 167-170 on the success path: deleting done.set() or the join
    # leaves the watcher alive here
    cancel = threading.Event()
    rig.make = lambda cmd: FakeProc(rc=0, stdout='ok')
    before = set(threading.enumerate())
    try:
        llmcall.run_headless(CMD, 'x', cancel=cancel)
        assert not any(t.is_alive() for t in _new_threads(before))
        assert rig.killed == []
    finally:
        cancel.set()
        _join_new(before)


def test_base_exception_kills_the_tree_and_propagates(rig):
    # branch 163-166 (extra): dropping _reap lets a Ctrl-C child live;
    # swallowing the exception instead of re-raising fails the raises
    def comm(p, timeout):
        raise KeyboardInterrupt

    rig.make = lambda cmd: FakeProc(comm=comm)
    with pytest.raises(KeyboardInterrupt):
        llmcall.run_headless(CMD, 'x')
    assert rig.killed == [rig.procs[0]]
    assert rig.noted == [] and rig.recorded == []


def test_error_text_is_cut_to_300_characters(rig):
    # branch 145: widening [:300] to the whole reason fails this test, while
    # `reason` itself stays whole (it is what the user sees, not the log line)
    rig.make = lambda cmd: FakeProc(rc=1, stdout='x' * 500)
    res = llmcall.run_headless(CMD, 'x')
    assert res.reason == 'x' * 500
    assert res.error == 'claude exited 1: ' + 'x' * 300
    assert rig.recorded[0][1] == res.error


def test_exit_zero_returns_stripped_stdout_and_no_failure_side_effects(rig):
    # branch 152: recording or noting on the green path, or returning the
    # unstripped stdout, fails this test
    rig.make = lambda cmd: FakeProc(rc=0, stdout='  hello \n')
    res = llmcall.run_headless(CMD, 'x')
    assert res == (0, 'hello', '', '', False)
    assert rig.noted == [] and rig.recorded == []


def test_no_cancel_starts_no_watcher_thread(rig, monkeypatch):
    # branch 132-135 (control): starting the watcher regardless of cancel
    # fails here — on the Thread construction itself, not only on a live
    # thread check (an unasked watcher could crash itself and hide that)
    rig.make = lambda cmd: FakeProc(rc=0, stdout='ok')
    built = []
    real_thread = threading.Thread

    def spy_thread(*args, **kwargs):
        t = real_thread(*args, **kwargs)
        built.append(t)
        return t

    monkeypatch.setattr(llmcall.threading, 'Thread', spy_thread)
    before = set(threading.enumerate())
    res = llmcall.run_headless(CMD, 'x')
    assert res == (0, 'ok', '', '', False)
    assert built == []
    assert _new_threads(before) == []
    assert rig.killed == []
