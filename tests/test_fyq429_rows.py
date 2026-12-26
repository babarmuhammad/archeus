"""Triage r56 rows built on the pv20-fyq429 branch: the tool-call hook denies when its
signal handlers cannot be installed (T-2345 row 1), a claim spawn keeps a fresh empty
claim (T-2333 row 4), a rename line with the porcelain double space still reports its
automation source (T-2335 row 2), and a saturated origin backend logs one line per
saturation (T-2335 row 6).

Seams: the signal install is replaced by a fake that raises; the claim is a tmp_path
lock file; the origin slots are taken and released by the test itself.
"""

import logging
import os
import signal

import pytest

from archeus.api import origin as api_origin
from archeus.core.execution import origin
from archeus.harnesses import hook
from claude_sessions import config as _c
from claude_sessions import proxy_base


@pytest.fixture(autouse=True)
def _pin_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))


def test_guarded_denies_without_running_when_signal_install_fails(monkeypatch):
    def refuse(signum, handler):
        raise OSError('no signal for you')

    monkeypatch.setattr(signal, 'signal', refuse)
    ran = []
    assert hook.guarded(lambda: ran.append(1) or 0) == hook.DENY_EXIT
    assert ran == []


def test_claim_spawn_keeps_a_fresh_empty_claim():
    d = proxy_base.Daemon('mine', '--mine')
    with open(d.lock_path(), 'w', encoding='utf-8'):
        pass
    assert d.claim_spawn(4321) is False
    assert os.path.exists(d.lock_path())


def test_rename_source_with_porcelain_double_space_is_checked_for_automation():
    got = origin.classify(['R  .claude/settings.json -> a.txt'], 1)
    assert got['automation_touched'] == ['.claude/settings.json']


def test_saturated_origin_backend_logs_once_per_saturation(caplog):
    assert api_origin.bounded(lambda: None) is None      # a free slot clears any earlier saturation
    taken = 0
    try:
        for _ in range(api_origin.MAX_HUNG_CALLS):
            assert api_origin._slots.acquire(blocking=False)
            taken += 1
        with caplog.at_level(logging.WARNING, logger='archeus.api.origin'):
            for _ in range(3):
                with pytest.raises(TimeoutError, match='saturated'):
                    api_origin.bounded(lambda: None)
        lines = [r for r in caplog.records if 'saturated' in r.getMessage()]
        assert len(lines) == 1
    finally:
        for _ in range(taken):
            api_origin._slots.release()
