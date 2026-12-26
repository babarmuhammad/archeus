"""Q186: run_check stops a check whose output passes CHECK_OUTPUT_CAP and records it as
truncated. The cap is patched small so the test writes 4 MiB at most.
"""

import subprocess
import sys
import time

from archeus.node import local as L

_FLOOD_THEN_HANG = ('import sys, time\n'
                    'sys.stdout.write("x" * (4 << 20)); sys.stdout.flush()\n'
                    'time.sleep(60)\n')


def test_a_check_output_over_the_cap_is_stopped_and_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(L, 'CHECK_OUTPUT_CAP', 1 << 20, raising=False)
    out = tmp_path / 'check.out'
    t0 = time.monotonic()
    r = L.LocalNode.run_check(str(tmp_path), [sys.executable, '-c', _FLOOD_THEN_HANG],
                              timeout=20, out_path=str(out))
    assert time.monotonic() - t0 < 10, 'the child ran to the timeout, not to the cap'
    assert r['truncated'] is True
    assert r['error'] and 'output' in r['error']


def test_a_check_over_the_cap_that_exits_zero_keeps_its_exit_code(tmp_path, monkeypatch):
    """A child that exits 0 on its own is not killed by the cap watcher: its real
    exit code is reported, the output is marked truncated, and no error is set."""
    monkeypatch.setattr(L, 'CHECK_OUTPUT_CAP', 1 << 20, raising=False)
    killed = []
    monkeypatch.setattr(L.proc, 'kill_tree', lambda child: killed.append(child))

    class Exited:
        returncode = 0

        def __init__(self, argv, cwd=None, env=None, stdout=None, **kw):
            stdout.write(b'x' * (2 << 20))
            stdout.flush()

        def poll(self):
            return 0

        def wait(self, timeout=None):
            time.sleep(0.3)
            return 0

    monkeypatch.setattr(subprocess, 'Popen', Exited)
    r = L.LocalNode.run_check(str(tmp_path), ['tool'], timeout=20, out_path=str(tmp_path / 'o'))
    assert killed == []
    assert r['exit_code'] == 0
    assert r['error'] is None
    assert r['truncated'] is True
