"""T-3299 (pin only; no source file is edited): `run_check` reports `exit_code`
None when a check's output passes CHECK_OUTPUT_CAP (64 MiB) and the child exits 0.

Card: T-3299 "Pin: run_check reports exit_code None when output exceeds the cap
but the child exits 0" — backlog item "local.py:1479 check output over 64 MiB
with exit 0 reports exit_code None" (Verified live findings, checked by Haiku
against dcd60a84).

Source slice under test: archeus/node/local.py, `LocalNode.run_check`. The card
cites lines 1490-1542; in this checkout (baseline commit 6d399c89) that same
slice sits at lines 1499-1573, so both numbers are given:
  * the child Popen ............. card 1490        -> local.py:1519-1522
  * the watch() cap thread ...... card 1503-1513   -> local.py:1529-1542
  * capped/error accumulation ... card 1532-1533   -> local.py:1560-1561
  * the return dict ............. card 1542        -> local.py:1570
        'exit_code': None if error else child.returncode

Selected branch: the cap watcher at local.py:1531-1542. It stats the still-open
output file every 0.1 s; once the size passes CHECK_OUTPUT_CAP it asks
`child.poll()`, and only a child that has already been reaped (poll() is not
None) keeps its exit code ("a child that already exited keeps its code"). A child
that finished with code 0 but has not been reaped yet still polls as None, so the
watcher sets `capped` and calls kill_tree() on the already-exited child;
local.py:1561 then sets `error` to the "output passed ..." string and the
`None if error else child.returncode` at local.py:1570 throws the real 0 away and
reports exit_code None. The first test pins that race as xfail(strict=True): it
goes XPASS (a hard failure) the moment the return dict stops discarding the code.

Seam (all fakes, exactly as the card notes prescribe): `subprocess.Popen` is
monkeypatched to a recording fake, `proc.kill_tree`/`proc.terminate_tree` to
no-ops that record the call, and `os` inside archeus.node.local is wrapped so
`os.fstat` reports a size over the REAL CHECK_OUTPUT_CAP. Nothing writes 64 MiB,
no real subprocess or network is started, no sleep exceeds 0.2 s (the one bounded
`Event.wait` returns as soon as the watcher's kill lands), and every file lives
under tmp_path.

Sign: Qwen.
"""

import os
import subprocess
import threading

import pytest

from archeus.node import local as L

_CAP_ERROR = 'output passed %d bytes and the check was stopped' % L.CHECK_OUTPUT_CAP


class _Recorder:
    """Everything run_check did to the fake child, so a branch can be pinned by
    what it called and not by a timing accident."""

    def __init__(self):
        self.popens = []            # (argv, kwargs) per subprocess.Popen call
        self.killed = []            # children passed to proc.kill_tree
        self.terminated = []        # children passed to proc.terminate_tree
        self.polled = 0             # child.poll() calls (only the watcher makes them)
        self.stats = []             # sizes os.fstat answered with
        self.killed_called = threading.Event()

    def kill_tree(self, child):
        self.killed.append(child)
        self.killed_called.set()

    def terminate_tree(self, child, group=None):
        self.terminated.append(child)


class _Stat:
    """The stand-in for os.stat_result: the watcher reads only .st_size."""

    def __init__(self, st_size):
        self.st_size = st_size


class _OsShim:
    """archeus.node.local's `os` with fstat alone replaced.

    Everything else (makedirs, environ, path.getsize, name) is delegated to the
    real module, so the single thing the test changes is the size the cap watcher
    sees - which is how the 64 MiB branch is taken without writing 64 MiB.
    """

    def __init__(self, real, size, sink):
        self._real, self._size, self._sink = real, size, sink

    def fstat(self, fd):
        self._sink.append(self._size)
        return _Stat(self._size)

    def __getattr__(self, name):
        return getattr(self._real, name)


def _child_class(rec, *, exit_code, polls_as_running=0, wait_raises=None, gate_on_kill=False,
                 writes=b''):
    """Build the Popen replacement: a child whose output passes the cap, that
    polls as *still running* for the first `polls_as_running` calls, and that then
    exits with `exit_code` (or raises `wait_raises` from the first wait()).
    """

    class FakeChild:
        def __init__(self, argv, **kwargs):
            rec.popens.append((list(argv), kwargs))
            self.returncode = None
            self.waits = 0
            if writes:
                kwargs['stdout'].write(writes)
                kwargs['stdout'].flush()

        def poll(self):
            rec.polled += 1
            return None if rec.polled <= polls_as_running else exit_code

        def wait(self, timeout=None):
            self.waits += 1
            if wait_raises is not None and self.waits == 1:
                raise wait_raises
            if gate_on_kill:
                # the watcher's 0.1 s tick has to land before `finally: done.set()`
                # closes it; this returns as soon as kill_tree is recorded, and
                # 0.4 s is only the ceiling that keeps the pin from going flaky.
                rec.killed_called.wait(0.4)
            self.returncode = exit_code
            return exit_code

    return FakeChild


def _install(monkeypatch, rec, *, child_cls, stat_size):
    """The three seams: the child, the kill, and the size the watcher stats."""
    monkeypatch.setattr(subprocess, 'Popen', child_cls)
    monkeypatch.setattr(L.proc, 'kill_tree', rec.kill_tree)
    monkeypatch.setattr(L.proc, 'terminate_tree', rec.terminate_tree)
    monkeypatch.setattr(L, 'os', _OsShim(os, stat_size, rec.stats))


@pytest.fixture
def rec():
    return _Recorder()


@pytest.mark.xfail(
    strict=True,
    reason='local.py:1542: exit_code None when capped.is_set() is True and the child '
           'actually exited with code 0; the return code is discarded by '
           '`None if error else child.returncode`',
)
def test_output_over_the_cap_from_a_child_that_exits_zero_keeps_the_zero(tmp_path, monkeypatch,
                                                                         rec):
    """The race: the child wrote over 64 MiB and exited 0 before the watcher could
    kill it, but it had not been reaped, so poll() said "still running". Its 0 is
    the answer the check gave; local.py:1570 reports None instead."""
    _install(monkeypatch, rec,
             child_cls=_child_class(rec, exit_code=0, polls_as_running=1, gate_on_kill=True),
             stat_size=L.CHECK_OUTPUT_CAP + 1)
    out = tmp_path / 'check.out'

    r = L.LocalNode.run_check(str(tmp_path), ['tool', '--check'], timeout=5, out_path=str(out))

    assert rec.polled == 1, 'the cap watcher never asked the child for its code'
    assert len(rec.killed) == 1, 'kill_tree did not run on the already-exited child'
    assert r['error'] == _CAP_ERROR, 'the capped branch did not set the "output passed" error'
    assert r['truncated'] is True
    assert r['exit_code'] == 0, 'the cap threw away the exit code the child really returned'


def test_the_cap_watcher_is_what_sets_capped_and_kills(tmp_path, monkeypatch, rec):
    """The premise of the pin above, held up on its own so the xfail cannot go
    green by the watcher quietly never firing: over the cap + poll() None does set
    capped, does set the error, does call kill_tree once, and does not terminate."""
    _install(monkeypatch, rec,
             child_cls=_child_class(rec, exit_code=0, polls_as_running=1, gate_on_kill=True),
             stat_size=L.CHECK_OUTPUT_CAP + 1)

    r = L.LocalNode.run_check(str(tmp_path), ['tool', '--check'], timeout=5,
                              out_path=str(tmp_path / 'check.out'))

    assert rec.polled == 1
    assert len(rec.killed) == 1 and rec.terminated == []
    assert r['error'] == _CAP_ERROR
    assert r['truncated'] is True
    assert rec.stats and rec.stats[0] > L.CHECK_OUTPUT_CAP


def test_a_real_timeout_still_reports_exit_code_none(tmp_path, monkeypatch, rec):
    """Where exit_code None is the right answer: the child never finished, so the
    timeout branch (local.py:1546-1552) killed it and there is no code of the
    command's to report. Today this passes, and it must keep passing when the
    capped branch is fixed."""
    _install(monkeypatch, rec,
             child_cls=_child_class(rec, exit_code=-9,
                                    wait_raises=subprocess.TimeoutExpired(cmd='tool', timeout=5)),
             stat_size=1024)

    r = L.LocalNode.run_check(str(tmp_path), ['tool', '--check'], timeout=5,
                              out_path=str(tmp_path / 'check.out'))

    assert r['error'] == 'timed out after 5s'
    assert r['exit_code'] is None
    assert r['truncated'] is False
    assert len(rec.killed) == 1 and rec.terminated == []


def test_a_normal_check_reports_the_exit_code_it_returned(tmp_path, monkeypatch, rec):
    """No cap, no timeout: whatever the child returned is what run_check reports
    (local.py:1570 `else child.returncode`), with the tail of its output."""
    _install(monkeypatch, rec,
             child_cls=_child_class(rec, exit_code=5, writes=b'4 tests failed\n'),
             stat_size=1024)

    r = L.LocalNode.run_check(str(tmp_path), ['tool', '--check'], timeout=5,
                              out_path=str(tmp_path / 'check.out'))

    assert r['error'] is None
    assert r['exit_code'] == 5
    assert r['truncated'] is False
    assert r['output'] == b'4 tests failed\n'
    assert r['output_bytes'] == len(b'4 tests failed\n')
    assert rec.killed == [] and rec.terminated == []
