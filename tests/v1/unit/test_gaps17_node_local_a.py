"""T-1563: the uncovered branches of `archeus/node/local.py` lines 2302-2375 inclusive
(`_stream`, the byte core of `store_git`) at tip caa4071b, re-located at a872d1f7.
No source file is edited.

Ten candidates, the deadline and failure exits first, then the stdin feeder, then
cleanup:

1. 2355-2361 _stream: a fired timer with a late set raises StoreError 'ran past its
   deadline'; a non-zero exit raises 'git failed: <stderr decoded and stripped>'.
   Closest: test_gaps12_node_local_seed_a.py (deadline text, other function). Proposed:
   test_stream_deadline_and_exit_failure.
2. 2356-2357 _stream: a producer error in fed is re-raised after the wait, even when the
   child exited zero. Proposed: test_stream_feed_error_wins.
3. 2362-2368 _stream: on failure the sink is aborted and sink.end is not called; a sink
   that raises is the original error. Proposed: test_stream_failure_aborts_sink.
4. 2328-2335 _stream: a BaseException from the producer stops the feeder, kills the child
   and is re-raised. Proposed: test_stream_producer_exception_kills_child.
5. 2336-2339 _stream: OSError on stdin write breaks the feeder quietly; the child's exit
   decides. Proposed: test_stream_broken_pipe_is_child_end.
6. 2311-2313 and 2347 _stream: stdin None uses DEVNULL and starts only the drain thread;
   bytes stdin uses PIPE and starts drain and feed. Proposed: test_stream_stdin_modes.
7. 2320-2322 _stream: stderr kept only up to _STDERR_KEEP (4096). Proposed:
   test_stream_stderr_cap.
8. 2324-2327 and 2341 _stream: bytes and an iterable of chunks are fed in order, one write
   per chunk, and stdin is closed in the feeder. Proposed: test_stream_feed_order_and_close.
9. 2372-2373 _stream: stdin given but no feeder started closes stdin in the outer finally.
   Proposed: test_stream_close_when_feeder_not_started.
10. 2318, 2334, 2364 PREMISE (T-1563 card): expire calls Popen.kill (the direct child only);
    proc.kill_tree is what run_check uses (local.py:1419; claude_sessions/proc.py:569).
    A grandchild holding stdout keeps read1 (2351) and the joins (2355, 2370) waiting past
    the deadline. Fixed: _stream kills through proc.kill_group (the tree, past the has-exited shortcut of
    kill_tree); test_stream_deadline_kills_the_whole_tree.

Fakes: a FakePopen recording kill, wait and the stdin writes and closes, scripted stdout
and stderr pipes, a FakeTimer fired by hand, a recording sink, and kill_tree replaced by
a recorder. No real process, no git, no sleep, no network, no config dir.
"""

import subprocess
import threading

import pytest

from archeus.node import local
from archeus.node.local import StoreError

_RealThread = threading.Thread


class Boom(BaseException):
    pass


class FakeIn:
    def __init__(self, write_error=None):
        self.write_error, self.writes, self.closed = write_error, [], 0

    def write(self, chunk):
        if self.write_error is not None:
            raise self.write_error
        self.writes.append(chunk)

    def close(self):
        self.closed += 1


class FakePipe:
    def __init__(self, chunks, gate=None, reading=None):
        self.chunks, self.gate, self.reading = list(chunks), gate, reading
        self.before, self.closed = None, 0

    def read(self, n):
        return self.chunks.pop(0) if self.chunks else b''

    def read1(self, n):
        if self.before is not None:
            hook, self.before = self.before, None
            hook()
        if self.gate is not None:
            self.reading.set()
            self.gate.wait()
        return self.read(n)

    def close(self):
        self.closed += 1


class FakePopen:
    def __init__(self, argv, kw, script, env):
        self.argv, self.kw, self.pid = argv, kw, 4242
        self.kills, self.waits, self.returncode = 0, 0, script['code']
        self.stdin = FakeIn(script['stdin_write_error']) if kw['stdin'] == subprocess.PIPE \
            else None
        self.stdout = FakePipe(script['stdout'], script.get('gate'), script.get('reading'))
        self.stderr = FakePipe(script['stderr'])
        if script.get('fire_on_stdout'):
            self.stdout.before = lambda: env.timers[-1].fire()

    def kill(self):
        self.kills += 1

    def wait(self, timeout=None):
        self.waits += 1
        return self.returncode


class FakeTimer:
    def __init__(self, env, interval, fn):
        self.fn, self.started, self.cancelled = fn, 0, 0
        env.timers.append(self)

    def start(self):
        self.started += 1

    def cancel(self):
        self.cancelled += 1

    def fire(self):
        self.fn()


class Sink:
    def __init__(self):
        self.calls, self.fail_feed = [], None

    def feed(self, chunk):
        if self.fail_feed is not None:
            raise self.fail_feed
        self.calls.append(('feed', chunk))

    def end(self):
        self.calls.append(('end',))

    def abort(self):
        self.calls.append(('abort',))


class Env:
    def __init__(self):
        self.script = {'stdout': [], 'stderr': [], 'code': 0, 'stdin_write_error': None,
                       'fire_on_stdout': False}
        self.popens, self.timers, self.tree_kills, self.sink = [], [], [], Sink()

    def popen(self, argv, **kw):
        p = FakePopen(argv, kw, dict(self.script), self)
        self.popens.append(p)
        return p


@pytest.fixture
def env(monkeypatch):
    e = Env()
    monkeypatch.setattr(local.proc, 'no_window_flags', 0)
    monkeypatch.setattr(local.subprocess, 'Popen', e.popen)
    monkeypatch.setattr(local.threading, 'Timer', lambda t, fn: FakeTimer(e, t, fn))
    monkeypatch.setattr(local.proc, 'kill_tree',
                        lambda child: (e.tree_kills.append(child), child.kill()))
    return e


def stream(env, stdin=None, timeout=30):
    return local._stream(['git', 'status'], None, None, stdin, env.sink, timeout)


def test_stream_deadline_and_exit_failure(env, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(local.proc, 'kill_group',
                        lambda child: (env.tree_kills.append(child), child.kill(), gate.set()))
    env.script.update(stdout=[b'out'], code=0, gate=gate, reading=threading.Event())
    with pytest.raises(StoreError) as deadline:
        stream(env, timeout=0.2)                # the reader holds the pipe until the kill
    assert str(deadline.value) == "git %s ran past its deadline" % (['status'],)
    assert env.sink.calls == [('feed', b'out'), ('abort',)]
    assert env.popens[0].kills == 2 and len(env.tree_kills) == 2

    env.popens.clear(), env.tree_kills.clear(), env.sink.calls.clear()
    env.script.update(stdout=[], gate=None, reading=None, code=128, stderr=[b'  fatal: boom\n'])
    with pytest.raises(StoreError) as failed:
        stream(env)
    assert str(failed.value) == 'git failed: fatal: boom'
    assert env.sink.calls == [('abort',)] and env.popens[0].kills == 1


def test_stream_feed_error_wins(env):
    def producer():
        yield b'one'
        raise ValueError('bad producer')
    env.script.update(code=0)
    with pytest.raises(ValueError, match='^bad producer$'):
        stream(env, stdin=producer())
    p = env.popens[0]
    assert p.stdin.writes == [b'one'] and p.stdin.closed == 1
    assert env.sink.calls == [('abort',)] and p.kills == 2


def test_stream_failure_aborts_sink(env):
    env.script.update(stdout=[b'out'], code=0)
    env.sink.fail_feed = OSError(28, 'disk full')
    with pytest.raises(OSError, match='disk full'):
        stream(env)
    assert env.sink.calls == [('abort',)] and env.popens[0].kills == 1


def test_stream_producer_exception_kills_child(env):
    boom = Boom('producer died')

    def producer():
        raise boom
        yield b''
    env.script.update(code=0)
    with pytest.raises(Boom) as raised:
        stream(env, stdin=producer())
    assert raised.value is boom
    p = env.popens[0]
    assert p.stdin.writes == [] and p.stdin.closed == 1 and p.kills == 2
    assert env.sink.calls == [('abort',)]


def test_stream_broken_pipe_is_child_end_when_it_exits_zero(env):
    env.script.update(stdout=[b'out'], code=0, stdin_write_error=OSError(32, 'broken pipe'))
    stream(env, stdin=iter([b'x', b'y']))
    p = env.popens[0]
    assert env.sink.calls == [('feed', b'out'), ('end',)]
    assert p.stdin.writes == [] and p.stdin.closed == 1 and p.kills == 0


def test_stream_broken_pipe_is_child_end_when_it_exits_non_zero(env):
    env.script.update(stdout=[b'out'], stderr=[b'gone\n'], code=1,
                      stdin_write_error=OSError(32, 'broken pipe'))
    with pytest.raises(StoreError) as failed:
        stream(env, stdin=iter([b'x', b'y']))
    assert str(failed.value) == 'git failed: gone'
    p = env.popens[0]
    assert env.sink.calls == [('feed', b'out'), ('abort',)]
    assert p.stdin.writes == [] and p.stdin.closed == 1 and p.kills == 1


class RecordingThread(_RealThread):
    names = []

    def __init__(self, *a, target=None, **k):
        RecordingThread.names.append(target.__name__)
        super().__init__(*a, target=target, **k)


@pytest.mark.parametrize('stdin,mode,threads,writes', [
    (None, subprocess.DEVNULL, ['drain', 'read'], []),
    (b'abc', subprocess.PIPE, ['drain', 'feed', 'read'], [b'abc']),
])
def test_stream_stdin_modes(env, monkeypatch, stdin, mode, threads, writes):
    monkeypatch.setattr(local.threading, 'Thread', RecordingThread)
    RecordingThread.names = []
    env.script.update(stdout=[b'out'], code=0)
    stream(env, stdin=stdin)
    p = env.popens[0]
    assert p.kw['stdin'] == mode
    assert RecordingThread.names == threads
    assert (p.stdin.writes if p.stdin else []) == writes
    assert env.sink.calls == [('feed', b'out'), ('end',)]


def test_stream_stderr_cap(env):
    env.script.update(stderr=[b'x' * 3000, b'y' * 6000, b'z' * 10], code=1)
    with pytest.raises(StoreError) as failed:
        stream(env)
    assert str(failed.value) == 'git failed: ' + 'x' * 3000 + 'y' * 1096
    assert env.popens[0].stderr.chunks == []


def test_stream_feed_order_and_close(env):
    env.script.update(stdout=[b'out'], code=0)
    stream(env, stdin=iter([b'a', b'bc', b'd']))
    p = env.popens[0]
    assert p.stdin.writes == [b'a', b'bc', b'd'] and p.stdin.closed == 1
    assert env.sink.calls == [('feed', b'out'), ('end',)]


def test_stream_close_when_feeder_not_started(env, monkeypatch):
    class FailingThread(_RealThread):
        def start(self):
            raise RuntimeError('no thread for you')

    monkeypatch.setattr(local.threading, 'Thread', FailingThread)
    env.script.update(code=0)
    with pytest.raises(RuntimeError, match='no thread for you'):
        stream(env, stdin=b'abc')
    p = env.popens[0]
    assert p.stdin.writes == [] and p.stdin.closed == 1
    assert p.kills == 1 and env.sink.calls == [('abort',)]


def test_stream_deadline_kills_the_whole_tree(env, monkeypatch):
    gate, reading = threading.Event(), threading.Event()
    env.script.update(code=0, gate=gate, reading=reading)
    monkeypatch.setattr(local.proc, 'kill_group',
                        lambda child: (env.tree_kills.append(child), gate.set()))

    def run():
        try:
            stream(env, timeout=0.2)
        except BaseException:
            pass
    t = _RealThread(target=run, daemon=True)
    t.start()
    try:
        assert reading.wait(5)
        t.join(1)
        assert not t.is_alive(), 'the deadline passed and the reader is still on the pipe'
        assert env.tree_kills[0] is env.popens[0]
    finally:
        gate.set()
        t.join(5)
