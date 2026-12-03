"""fyq631 2379-F3: a usage poller thread that cannot start must not make the callers raise.

usage._ensure_started re-raises RuntimeError on purpose (pinned by test_fyq432), so the
callers absorb it: refresh_now still runs its one fetch pass, windows_snapshot and
api_usage_plan answer from the cache. The thread failure is faked; no network, no real home.
"""
import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq631-usage-')
os.environ['ARCHEUS_HOME'] = os.path.join(_HOME, 'home')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from claude_sessions import gui_api, usage  # noqa: E402


class _ThreadThatCannotStart:
    def __init__(self, *args, **kwargs):
        pass

    def start(self):
        raise RuntimeError("can't start new thread")


@pytest.fixture
def no_thread(monkeypatch):
    monkeypatch.setattr(usage, '_started', False)
    monkeypatch.setattr(usage, '_acct_state', {})
    monkeypatch.setattr(usage.threading, 'Thread', _ThreadThatCannotStart)


def test_refresh_now_still_polls_when_the_poller_thread_cannot_start(monkeypatch, no_thread, tmp_path):
    d = str(tmp_path / 'acct')
    polled = []
    monkeypatch.setattr(usage, '_targets', lambda: [('acct', d)])
    monkeypatch.setattr(usage, '_poll_account', lambda name, dir_, active: polled.append(dir_) or True)
    usage.refresh_now()
    assert polled == [d]


def test_windows_snapshot_with_poll_answers_from_the_cache_when_the_thread_cannot_start(
        no_thread, tmp_path):
    assert usage.windows_snapshot(str(tmp_path / 'acct'), poll=True) == ([], None, 'unknown')


def test_plan_endpoint_returns_its_rows_when_the_poller_thread_cannot_start(monkeypatch, no_thread):
    monkeypatch.setattr(usage, '_targets', lambda: [])
    monkeypatch.setattr(gui_api, '_harness_plan_rows', lambda: [])
    assert gui_api.api_usage_plan({}, None) == {'accounts': []}


def test_plan_endpoint_refresh_returns_its_rows_when_the_refresh_thread_cannot_start(
        monkeypatch, no_thread):
    monkeypatch.setattr(usage, '_targets', lambda: [])
    monkeypatch.setattr(gui_api, '_harness_plan_rows', lambda: [])
    assert gui_api.api_usage_plan({'refresh': '1'}, None) == {'accounts': []}
