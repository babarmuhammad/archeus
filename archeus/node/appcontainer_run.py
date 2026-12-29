"""One started AppContainer launch with its streams drained, deadline and output limits
(P20-18): shaped like the MXC launch to `mxc_context.MxcChild` and `mxc_verifier.ConfinedChild`.

The native streams are blocking pipes, so each has its own thread, over a duplicate of the
descriptor: the launch's ending closes the originals and must never wait for a read or a
write that has not returned. The MXC wire polls its handles instead, so none of its reading
is shared here.

An exit of the child's own ends in this order: the child has exited, both streams are read
to their end (or stay silent for `drain_s`, which `incomplete` then names), the launch is
told to end. Everything else ends the launch first. Either way the Job's end is what frees a
thread still blocked. No callback starts once the run is sealed, and `wait` joins the threads,
so it returns after the one in flight has. A callback that has not returned `JOIN_S` after the
launch ended is left running on its daemon thread, with a warning.

`pipe_over`, of a brokered run, is set when its pipe has ended. The relay's exit ends it too, so
a child that is still there `drain_s` later has lost its way to the model and the run ends.
"""
import logging
import os
import threading
import time

from . import mxc_native, staging

log = logging.getLogger(__name__)

CHUNK = 65536
#: how long an exited child's streams may stay silent before they are given up
DRAIN_S = 5.0
#: how long the stream threads may take to return once the launch is over
JOIN_S = 5.0
POLL_S = 0.02
_EXITED = 'child exited'


def _take(stream, mode):
    """An unbuffered duplicate of *stream*'s descriptor; *stream* itself is closed."""
    fd = os.dup(stream.fileno())
    try:
        stream.close()
        return os.fdopen(fd, mode, 0)
    except BaseException:
        os.close(fd)
        raise


class AppContainerRun:
    def __init__(self, launch, *, timeout, output_limit, total_limit=None, drain_s=DRAIN_S,
                 clock=time.monotonic, pipe_over=None):
        self.launch, self.pid, self.process = launch, launch.pid, self
        self.output_limit = output_limit
        self.total_limit = 2 * output_limit if total_limit is None else total_limit
        self.clock, self.drain_s, self.pipe_over = clock, drain_s, pipe_over
        self.deadline = clock() + timeout
        self.stop_reason, self.incomplete = None, ()
        self._sink = self._stdin_reader = self._code = self._fault = None
        self._seen = {'stdout': 0, 'stderr': 0}
        self._threads = {}
        self._cancelled, self._over = threading.Event(), threading.Event()
        self._wake = threading.Event()
        self._io = threading.Lock()         # the sink and the stdin reader: one call at a time
        self._files_lock = threading.Lock()
        self._sealed = self._waiting = False
        self._files = {}
        try:
            for name, mode in (('stdin', 'wb'), ('stdout', 'rb'), ('stderr', 'rb')):
                self._files[name] = _take(getattr(launch, name), mode)
        except BaseException:
            self._close_files()
            raise

    def attach(self, sink, stdin_reader):
        self._sink, self._stdin_reader = sink, stdin_reader

    def wait(self, timeout=None, *, cancelled=None):
        """The child's exit code, once its output is at the sink and the launch is over."""
        if self._code is not None:
            return self._code
        if self._waiting:
            raise mxc_native.AlreadyDraining('the run is already being waited for')
        self._waiting = True
        deadline = self.deadline if timeout is None else self.clock() + timeout
        try:
            self._start()
            code = self._watch(deadline, cancelled)
            # a reader that has ended has said all it will; one given up as `incomplete`
            # may still fail during the ending, over output that is a survivor's
            if self._fault is not None:
                raise self._fault
            state = self._end(_EXITED, code)
            if state is None or state['reason'] != _EXITED:
                raise mxc_native.MxcUnavailable('the launch was ended underneath the run')
            if self._fault is not None:
                raise self._fault
        except BaseException as err:
            self._sealed = True     # not under the lock: a hung sink must not keep the Job
            self._end(self.stop_reason or str(err) or type(err).__name__, None)
            if (not isinstance(err, Exception)
                    or isinstance(err, (OSError, mxc_native.MxcUnavailable, staging.StageError))):
                raise
            raise mxc_native.MxcUnavailable('the run failed: %s' % type(err).__name__) from err
        finally:
            self._sealed = True
        self._code = code
        return code

    def cancel(self, reason='cancelled'):
        if self._code is None:
            self.stop_reason = self.stop_reason or reason
        self._cancelled.set()
        self._wake.set()
        state = self.launch.cancel(reason=self.stop_reason or reason)
        self._close_files()
        return state

    def _start(self):
        with self._files_lock:
            if self._cancelled.is_set():
                raise mxc_native.MxcUnavailable('the run was cancelled')
            if self._sink is None:
                raise mxc_native.MxcUnavailable('nothing is attached to the run')
            for name in ('stdout', 'stderr', 'stdin'):
                target = self._write if name == 'stdin' else self._read
                thread = threading.Thread(target=target, args=(name, self._files[name]),
                                          daemon=True)
                thread.start()
                self._threads[name] = thread        # the file is the thread's to close now
                del self._files[name]

    def _watch(self, deadline, cancelled):
        code = seen = quiet_until = lost_at = None
        while True:
            if self._cancelled.is_set() or cancelled is not None and cancelled():
                raise mxc_native.MxcUnavailable('the run was cancelled')
            if self._fault is not None:
                raise self._fault
            if self.clock() >= deadline:
                raise TimeoutError('the run passed its deadline')
            if code is None:
                code = self.launch.exited()
            if code is None and self.pipe_over is not None and self.pipe_over.is_set():
                lost_at = lost_at or self.clock() + self.drain_s
                if self.clock() >= lost_at:
                    raise mxc_native.MxcUnavailable('the pipe to the run ended under it')
            if code is not None:
                open_ = tuple(n for n in ('stdout', 'stderr') if self._threads[n].is_alive())
                if not open_:
                    return code
                total = sum(self._seen.values())
                if total != seen or self._io.locked():      # a slow sink is not silence
                    seen, quiet_until = total, self.clock() + self.drain_s
                elif self.clock() >= quiet_until:
                    self.incomplete = open_
                    log.warning('the child of %s exited and left still open: %s',
                                self.launch.journal, ', '.join(open_))
                    return code
            self._wake.wait(POLL_S)
            self._wake.clear()

    def _end(self, reason, outcome):
        try:
            return self.launch.cancel(reason=reason, outcome=outcome)
        finally:
            self._over.set()
            limit = time.monotonic() + JOIN_S
            for thread in self._threads.values():
                thread.join(max(0.0, limit - time.monotonic()))
            left = [n for n, t in self._threads.items() if t.is_alive()]
            if left:
                log.warning('%s: still blocked after the launch ended: %s', self.launch.journal,
                            ', '.join(left))
            self._close_files()

    def _close_files(self):
        with self._files_lock:
            while self._files:
                self._files.popitem()[1].close()

    def _read(self, name, stream):
        try:
            with stream:
                while True:
                    data = stream.read(CHUNK)
                    if not data:
                        return
                    with self._io:
                        if self._sealed:
                            return
                        self._seen[name] += len(data)
                        if (self._seen[name] > self.output_limit
                                or sum(self._seen.values()) > self.total_limit):
                            raise mxc_native.MxcUnavailable('the run passed its output limit')
                        self._sink(name, data)
        except BaseException as err:
            self._fault = self._fault or err
        finally:
            self._wake.set()

    def _write(self, name, stream):
        try:
            with stream:
                while not self._over.is_set() and not self._cancelled.is_set():
                    with self._io:
                        if self._sealed:
                            return
                        data = self._stdin_reader(CHUNK) if self._stdin_reader else b''
                    if data == b'':
                        return
                    if data is None:
                        self._over.wait(POLL_S)
                        continue
                    view = memoryview(data)
                    while view:
                        try:
                            view = view[stream.write(view):]
                        except OSError:
                            return          # the child closed its stdin, or is gone
        except BaseException as err:
            self._fault = self._fault or err
        finally:
            self._wake.set()
