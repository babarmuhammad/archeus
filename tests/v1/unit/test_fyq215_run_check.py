"""Strict xfail probe (fyq215, Q186): run_check has no cap on the on-disk size of a
check's output. The cap is patched small so the probe writes 4 MiB at most.
"""

import sys
import time

import pytest

from archeus.node import local as L

_FLOOD_THEN_HANG = ('import sys, time\n'
                    'sys.stdout.write("x" * (4 << 20)); sys.stdout.flush()\n'
                    'time.sleep(60)\n')


@pytest.mark.xfail(strict=True, reason=(
    'Q186: run_check streams the check output to disk with no size bound; a child that '
    'writes past the cap keeps running until CHECK_TIMEOUT_S, and the output is not '
    'marked truncated'))
def test_a_check_output_over_the_cap_is_stopped_and_recorded(tmp_path, monkeypatch):
    monkeypatch.setattr(L, 'CHECK_OUTPUT_CAP', 1 << 20, raising=False)
    out = tmp_path / 'check.out'
    t0 = time.monotonic()
    r = L.LocalNode.run_check(str(tmp_path), [sys.executable, '-c', _FLOOD_THEN_HANG],
                              timeout=20, out_path=str(out))
    assert time.monotonic() - t0 < 10, 'the child ran to the timeout, not to the cap'
    assert r['truncated'] is True
    assert r['error'] and 'output' in r['error']
