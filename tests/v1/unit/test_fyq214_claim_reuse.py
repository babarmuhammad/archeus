"""fyq214 probe for a stale start claim whose pid was reused (owner question 114).

A claim is written by the caller that spawns the daemon, with that caller's pid
and creation time. Past READY_TIMEOUT the claim is stale, but stop() and
claim_spawn() still refuse it while its pid is alive, so a pid reused by an
unrelated live process blocks them until that process exits. The probes write a
claim whose recorded creation time differs from the live process's, which is
what a reused pid looks like. The plain tests pin what must still block: a fresh
claim, and a stale claim whose pid is the genuine claimant.
"""

import json
import os
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import proc
from claude_sessions import proxy_base

LABEL = 'mine'
PORT = 4321
REUSED_CTIME = -1.0             # never the creation time of a live process


@pytest.fixture(autouse=True)
def _pin_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))


def _daemon():
    return proxy_base.Daemon(LABEL, '--mine')


def _write_claim(d, **fields):
    data = {'pid': os.getpid(), 'port': PORT, 'claim': True}
    data.update(fields)
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        json.dump(data, f)


def test_stop_clears_a_stale_claim_whose_pid_was_reused():
    d = _daemon()
    _write_claim(d, started=0, ctime=REUSED_CTIME)
    assert d.stop() == (True, 'no mine recorded')
    assert not os.path.exists(d.lock_path())


def test_claim_spawn_takes_over_a_stale_claim_whose_pid_was_reused():
    d = _daemon()
    _write_claim(d, started=0, ctime=REUSED_CTIME)
    assert d.claim_spawn(PORT) is True


def test_stop_keeps_a_fresh_claim_even_when_its_pid_was_reused():
    d = _daemon()
    _write_claim(d, started=time.time(), ctime=REUSED_CTIME)
    assert d.stop() == (False, 'mine is still starting')
    assert os.path.exists(d.lock_path())


def test_stop_keeps_a_stale_claim_whose_pid_is_the_genuine_claimant():
    d = _daemon()
    _write_claim(d, started=0, ctime=proc.process_create_time(os.getpid()))
    assert d.stop() == (False, 'mine is still starting')
    assert os.path.exists(d.lock_path())


def test_claim_spawn_keeps_a_fresh_claim_whose_pid_is_the_genuine_claimant():
    d = _daemon()
    _write_claim(d, started=time.time(), ctime=proc.process_create_time(os.getpid()))
    assert d.claim_spawn(PORT) is False


def test_r53_stop_clears_a_claim_with_no_creation_time_older_than_a_day():
    d = _daemon()
    _write_claim(d, started=0, ctime=None)
    assert d.stop() == (True, 'no mine recorded')
    assert not os.path.exists(d.lock_path())


def test_r53_claim_spawn_takes_over_a_claim_with_no_creation_time_older_than_a_day():
    d = _daemon()
    _write_claim(d, started=0, ctime=None)
    assert d.claim_spawn(PORT) is True


def test_r53_stop_keeps_a_young_claim_with_no_creation_time():
    d = _daemon()
    _write_claim(d, started=time.time(), ctime=None)
    assert d.stop() == (False, 'mine is still starting')
    assert os.path.exists(d.lock_path())
