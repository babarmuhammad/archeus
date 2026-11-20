"""Strict probe for the r52 int29 delta5 finding on llmcall._reap.

A child that survives the kill keeps its pipes open and is never reaped, because
_reap swallows the second TimeoutExpired. The probe flips to a plain pass when the
fix lands in its own commit.
"""

import os
import subprocess

import pytest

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

    def poll(self):
        return None

    def kill(self):
        pass

    def communicate(self, input=None, timeout=None):
        raise subprocess.TimeoutExpired(['child'], timeout)

    def wait(self, timeout=None):
        self.wait_timeouts.append(timeout)
        raise subprocess.TimeoutExpired(['child'], timeout)


@pytest.mark.xfail(strict=True, reason="_reap swallows the second TimeoutExpired: a child that survives "
                                       "the kill is never reaped and its pipes stay open")
def test_reap_closes_pipes_and_bounds_the_wait_when_the_child_survives_the_kill(monkeypatch):
    child = _StuckChild()
    monkeypatch.setattr(proc, 'kill_tree', lambda p: None)
    llmcall._reap(child)
    assert child.stdin.closed and child.stdout.closed and child.stderr.closed, \
        'the pipes are still open after a child that survived the kill'
    assert child.wait_timeouts and all(t is not None for t in child.wait_timeouts), \
        'the child was never waited on with a bounded timeout, so it is not reaped'
