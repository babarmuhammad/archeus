"""T-2088: follow-ups from Qwen's review T-1966 (round-44 fixes), verified against the worktree.

1. runtime.py:425-427: a LockHeld from start() runs stop() on the activation the Core
   was built with (test_pv20_activate.py:659 pins that teardown). A close error raised
   there replaces the LockHeld (runtime.py:708-709), so run() misses its "already
   running" branch (runtime.py:721).
"""
import pytest

from archeus.core import runtime
from archeus.infra import discovery


class _Activation:
    closed = False

    def quiesce(self, *, deadline=None):
        pass

    def close(self):
        raise RuntimeError('close failed')


def test_a_close_error_does_not_replace_a_lock_held_refusal(monkeypatch):
    def held(retry_s=2.0):
        raise discovery.LockHeld('core.lock')

    monkeypatch.setattr(runtime.discovery, 'acquire', held)
    core = runtime.Core(port=7337, pv20=_Activation())
    with pytest.raises(discovery.LockHeld):
        core.start()
    assert core.lock is None and core._done.is_set()
