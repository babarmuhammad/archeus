"""T-2218 (Qwen defect hunt on archeus/api), unit probe for F4.

F4: a re-arm whose command commits before a concurrent e-stop clears the sentinel after
the e-stop has engaged it, so the durable record says stopped while hooks run again.
The writer is replaced by a stub that runs the e-stop in the middle of the re-arm.
Strict xfail until the clear is ordered against the last committed command.
"""

from types import SimpleNamespace

import pytest

from archeus.api import routes
from archeus.node import local


@pytest.fixture
def sentinel(tmp_path, monkeypatch):
    monkeypatch.setattr(local, 'run_dir', lambda: str(tmp_path))
    monkeypatch.setattr(local, 'stop_sentinel', lambda: str(tmp_path / 'stop.json'))
    return tmp_path / 'stop.json'


@pytest.mark.xfail(strict=True, reason='F4: the re-arm clears the e-stop sentinel after a '
                   'concurrent e-stop engaged it and committed last, so the sentinel is '
                   'clear while the record says stopped')
def test_a_rearm_that_overlaps_an_estop_leaves_the_sentinel_engaged(sentinel, monkeypatch):
    monkeypatch.setattr(routes, '_with_step_up', lambda req, step_up, fn: fn(None))
    estop_req = SimpleNamespace(
        run=lambda fn, kw: fn(kw), body={}, replayed=False,
        api=SimpleNamespace(executions=SimpleNamespace(estop=lambda kw: {'stopped': True})))

    def overlap(fn, kw):
        out = fn(kw)                      # the re-arm's command commits
        routes.estop(estop_req)           # the e-stop engages, and its command commits last
        return out

    rearm_req = SimpleNamespace(
        run=overlap, body={'step_up': None}, replayed=False,
        api=SimpleNamespace(executions=SimpleNamespace(rearm=lambda kw: {'armed': True})))
    assert routes.rearm(rearm_req) == (200, {'armed': True})
    assert local.LocalNode.disarmed()
