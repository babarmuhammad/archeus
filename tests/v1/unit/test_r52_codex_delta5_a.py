"""Probes for the r52 int29 delta5 finding on llmcall._reap.

A child that survives the kill must be killed directly, reaped with a bounded wait,
and have its pipes closed, without hanging the caller.
"""

import os
import subprocess
import sys
import time

from claude_sessions import llmcall, proc


class _StuckChild:
    """A child that ignores the kill: communicate and wait both time out."""

    pid = 424242
    returncode = None

    def __init__(self):
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        err_r, err_w = os.pipe()
        self.stdin = os.fdopen(in_w, 'w')
        self.stdout = os.fdopen(out_r, 'r')
        self.stderr = os.fdopen(err_r, 'r')
        os.close(in_r)
        os.close(out_w)
        os.close(err_w)
        self.wait_timeouts = []
        self.kills = 0

    def poll(self):
        return None

    def kill(self):
        self.kills += 1

    def communicate(self, input=None, timeout=None):
        raise subprocess.TimeoutExpired(['child'], timeout)

    def wait(self, timeout=None):
        self.wait_timeouts.append(timeout)
        raise subprocess.TimeoutExpired(['child'], timeout)


def test_reap_closes_pipes_and_bounds_the_wait_when_the_child_survives_the_kill(monkeypatch):
    child = _StuckChild()
    monkeypatch.setattr(proc, 'kill_tree', lambda p: None)
    llmcall._reap(child)
    assert child.kills == 1, 'the child that survived the tree kill was not killed directly'
    assert child.wait_timeouts and all(t is not None for t in child.wait_timeouts), \
        'the child was waited on without a timeout'
    assert child.stdin.closed and child.stdout.closed and child.stderr.closed, \
        'the pipes are still open after a child that survived the kill'


def test_reap_returns_when_a_grandchild_holds_the_stdout_pipe(monkeypatch):
    grandchild = 'import time; time.sleep(30)'
    child_src = ("import subprocess, sys, time\n"
                 "subprocess.Popen([sys.executable, '-c', %r])\n"
                 "time.sleep(30)\n") % grandchild
    p = subprocess.Popen([sys.executable, '-c', child_src], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    monkeypatch.setattr(proc, 'kill_tree', lambda q: q.kill())
    start = time.time()
    llmcall._reap(p)
    assert time.time() - start < 20, 'the reap waited on the grandchild that holds the pipe'
    assert p.stdout.closed and p.returncode is not None
