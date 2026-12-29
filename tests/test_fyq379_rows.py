"""Codex delta18 rows fixed on fyq379, one section per row. Seams: the process layer's
kill and liveness probes are replaced by fakes; every ledger lives under tmp_path.
"""

import os
from types import SimpleNamespace

from archeus.node import local as L
from archeus.node import mxc_ledger
from claude_sessions import loops, proc


# ── delta18-1: a launch that ends during a sweep is not quarantined ──

def test_delta18_1_a_launch_that_ends_during_the_sweep_is_not_quarantined(tmp_path, monkeypatch):
    seed = mxc_ledger.Ledger(str(tmp_path))
    seed.append('e1', 'intent', requested_policy_digest='0' * 64, planned=[], applied=[],
                observed={})
    claims = {(os.path.normcase(os.path.abspath(str(tmp_path))), 'e1')}
    monkeypatch.setattr(L, '_MXC_CLAIMS', claims)

    class EndingLedger(mxc_ledger.Ledger):
        def journals(self, *args):
            result = super().journals(*args)
            claims.clear()          # the launch ends after the sweep has read its snapshot
            return result

    L.mxc_reconcile(EndingLedger(str(tmp_path)), lambda pid: None, lambda execution_id, owner: None)
    assert b'quarantine' not in seed.journal('e1')


# ── delta18-2: a live loop with no create time is stopped and its stop confirmed ──

def test_delta18_2_stop_of_a_loop_without_create_time_is_confirmed(tmp_path, monkeypatch):
    cfg = str(tmp_path)
    loops._save([{'id': 'L1', 'kind': 'session', 'pid': 4242}], cfg)
    killed = []

    def kill_group(p, sig=15, group=None):
        killed.append(p.pid)
        alive[0] = False
    alive = [True]
    monkeypatch.setattr(proc, 'kill_group', kill_group)
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: alive[0])
    monkeypatch.setattr(loops, 'time', SimpleNamespace(time=lambda: 1.0, sleep=lambda s: None))
    ok, msg = loops.stop('L1', cfg)
    assert ok is True, msg
    assert killed == [4242]
    assert loops._load(cfg)[0].get('stopped')
