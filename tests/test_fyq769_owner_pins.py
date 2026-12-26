import os
from types import SimpleNamespace

import pytest

from archeus.core.application import automations as A
from archeus.core.automation import worker as W
from archeus.core.world import inspection
from claude_sessions import repos


@pytest.mark.xfail(strict=True, reason='OWNER: one walk budget per command, not per root (F4)')
def test_discover_walks_at_most_max_dirs_across_all_roots(tmp_path, monkeypatch):
    monkeypatch.setattr(repos, 'MAX_DIRS', 4)
    roots = []
    for i in range(3):
        r = tmp_path / ('root%d' % i)
        for j in range(10):
            (r / ('d%d' % j)).mkdir(parents=True)
        roots.append(str(r))
    calls = []
    real = os.scandir
    monkeypatch.setattr(os, 'scandir', lambda p='.': (calls.append(p), real(p))[1])
    inspection.discover(roots)
    assert len(calls) <= 4


@pytest.mark.xfail(strict=True, reason='OWNER: a quarantined schedule is never retried (F5, see w6)')
def test_a_quarantined_schedule_is_asked_again_after_its_row_changes(monkeypatch):
    monkeypatch.setattr(A, 'due', lambda conn, now: [SimpleNamespace(id='a1')])
    calls = []

    def claim(tx, *, actor, automation_id):
        calls.append(automation_id)
        raise RuntimeError('faults')
    monkeypatch.setattr(A, 'fire_due', claim)
    db = SimpleNamespace(read=lambda: _Ctx(), writer=SimpleNamespace(execute=lambda c, k: c(None, **k)))
    auto = W.Automations(db, actor='x', clock=lambda: 0.0, retry_s=0.0)
    for _ in range(W.MAX_ATTEMPTS):
        auto._fire_due()
    calls.clear()
    auto.clock = lambda: 1e9
    auto._fire_due()
    assert calls == ['a1']


class _Ctx:
    def __enter__(self):
        return None

    def __exit__(self, *exc):
        return False
