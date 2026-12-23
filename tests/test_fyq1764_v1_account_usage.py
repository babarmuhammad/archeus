"""An account registered only with Archeus V1 has its plan windows read: the poller used to
ask only about the accounts of the released app's settings, so such an account never had a
figure and every task on it asked to run as a fallback."""
import threading
from types import SimpleNamespace

import pytest

from archeus.core.execution import manager as M
from claude_sessions import config, usage


@pytest.fixture
def poller(monkeypatch, tmp_path):
    asked = []
    monkeypatch.setattr(usage, '_acct_state', {})
    monkeypatch.setattr(usage, '_asked', set())
    monkeypatch.setattr(usage, '_ensure_started', lambda: None)
    monkeypatch.setattr(usage, 'fetch_usage', lambda d: asked.append(d) or ('ok', {}, 0))
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [('default', str(tmp_path / 'roster'))])
    return asked


@pytest.mark.parametrize('roster', [True, False])
def test_a_home_asked_for_is_polled_with_the_roster_and_only_once(poller, tmp_path, roster):
    home = str(tmp_path / ('roster' if roster else 'mine'))
    for _ in range(2):
        usage.windows_snapshot(home, poll=True)
    assert [d for _n, d in usage._targets()] == [str(tmp_path / 'roster')] + (
        [] if roster else [home])


def test_an_empty_roster_stays_empty(poller, monkeypatch, tmp_path):
    usage.windows_snapshot(str(tmp_path / 'mine'), poll=True)
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [])
    assert usage._targets() == []


def test_a_home_asked_for_while_the_poller_sleeps_is_read_at_once(poller, monkeypatch, tmp_path):
    monkeypatch.setattr(usage, '_started', True)
    home = str(tmp_path / 'mine')
    usage.windows_snapshot(home, poll=True)
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(5)
    assert poller == [home]
    assert usage.windows_snapshot(home, poll=True)[2] == 'ok'


def test_the_usage_pass_reads_every_account_in_use(monkeypatch):
    rows = [SimpleNamespace(entity=SimpleNamespace(id=i, harness_id='claude_code', home_ref=None,
                                                   health=h))
            for i, h in (('a', 'AVAILABLE'), ('b', 'DISABLED'), ('c', 'UNVERIFIED'))]
    monkeypatch.setattr(M.rows, 'listed', lambda r, cls: rows)

    class Read:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    read = []
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.db = SimpleNamespace(read=Read)
    m.usage = SimpleNamespace(read=lambda a: read.append(a['id']))
    m._ask_usage()
    assert read == ['a', 'c']
