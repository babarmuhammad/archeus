"""Strict xfail probe (fyq215, Q194): proc.run ignores its timeout when the direct child
exits first and a grandchild keeps the stdout pipe open. The grandchild here sleeps
20 s; a run honouring timeout=2 returns in about 2 s.
"""

import sys
import time

import pytest

from claude_sessions import proc

_PARENT_LEAVES_A_HOLDER = ('import subprocess, sys\n'
                           'subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])\n'
                           'print("parent done")\n')


@pytest.mark.xfail(strict=True, reason=(
    'Q194: proc.run waits for the pipes after a timeout; kill_tree returns early when the '
    'direct child has already exited, so the grandchild holding stdout runs to its end'))
def test_a_run_returns_at_its_timeout_when_a_grandchild_holds_stdout(tmp_path):
    t0 = time.monotonic()
    r = proc.run([sys.executable, '-c', _PARENT_LEAVES_A_HOLDER], timeout=2, cwd=str(tmp_path))
    elapsed = time.monotonic() - t0
    assert elapsed < 10, 'run() waited %.1f s for a grandchild past timeout=2' % elapsed
    assert r is None
