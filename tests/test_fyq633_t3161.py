"""T-3161: Daemon.claim_spawn grants the spawn when the claim file cannot be created.

claude_sessions/proxy_base.py claim_spawn: the `except Exception` arm around
os.open returns True, so a caller whose claim cannot be written spawns anyway.
The loop fall-through already returns False at base.
"""
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import proxy_base


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'claude' / 'settings.json'))


def _daemon():
    return proxy_base.Daemon('fyq633', '--fyq633')


def _refuse_our_lock(monkeypatch, d):
    real_open = os.open

    def fail_for_our_lock(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(d.lock_path()):
            raise PermissionError('no lock for you')
        return real_open(path, *a, **k)

    monkeypatch.setattr(os, 'open', fail_for_our_lock)


def test_fyq633_t3161_loser_of_both_attempts_is_refused(tmp_path):
    # green pin of the loop fall-through (proxy_base.py:200): an unreadable,
    # fresh claim makes both attempts lose, so claim_spawn says no
    d = _daemon()
    os.makedirs(os.path.dirname(d.lock_path()), exist_ok=True)
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        f.write('{not json')
    now = time.time()
    os.utime(d.lock_path(), (now, now))
    assert d.claim_spawn(4321) is False


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: proxy_base.py:193-194 spawns without a claim when the lock cannot be '
    'created; pinned by tests/v1/unit/test_gaps27_proxy_base_a.py:287-300 '
    '("better to spawn than not")'))
def test_fyq633_t3161_unwritable_claim_is_refused(tmp_path, monkeypatch):
    d = _daemon()
    _refuse_our_lock(monkeypatch, d)
    assert d.claim_spawn(4321) is False
