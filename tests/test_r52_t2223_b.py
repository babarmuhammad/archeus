"""T-2223 probes, second pass (findings 6-10 of the Qwen gui_api review).

Strict xfail probes state the behaviour a fix must produce; a strict marker
turns a fixed defect into a failure that says the marker must go. Refuted
findings carry plain passing pins. Nothing here touches a real home, a real
transcript or a real CLI: every spawn and every settings read is stubbed.
"""

import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import gui_api, hooks, mcp as mcp_mod  # noqa: E402
from claude_sessions import events, memory, usage as usage_mod  # noqa: E402


def _stub_scan(monkeypatch, tmp_path, primary_cfgdir):
    from claude_sessions import gui
    monkeypatch.setattr(gui, 'list_projects', lambda: [{
        'path': str(tmp_path), 'encoded': 'enc', 'primary_cfgdir': primary_cfgdir}])
    monkeypatch.setattr(memory, 'auto_enabled', lambda path, enc: True)
    monkeypatch.setattr(memory, 'scan_lock_status', lambda path: None)
    monkeypatch.setattr(memory, 'is_stale', lambda path, folder: True)
    monkeypatch.setattr(gui_api._store, 'project_folder', lambda cfgdir, enc: 'FOLDER-' + str(cfgdir))
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)


def test_a7_scheduled_pass_refreshes_under_the_owning_account(monkeypatch, tmp_path):
    _stub_scan(monkeypatch, tmp_path, 'ACCOUNT-B')
    seen = []
    monkeypatch.setattr(gui_api, '_refresh_project',
                        lambda path, folder, auto_cap=6, cfgdir=None: seen.append(cfgdir) or True)
    gui_api._auto_scan_pass()
    assert seen == ['ACCOUNT-B']


@pytest.mark.xfail(strict=True, reason='api_memory_autoscan has the body cfgdir in hand but calls '
               '_refresh_async without it, so the background refresh spends the active account')
def test_a7_open_project_refresh_forwards_the_body_cfgdir(monkeypatch, tmp_path):
    _stub_scan(monkeypatch, tmp_path, None)
    seen = []
    monkeypatch.setattr(gui_api, '_refresh_async',
                        lambda path, folder, auto_cap=6, cfgdir=None: seen.append(cfgdir))
    gui_api.api_memory_autoscan({}, {'path': str(tmp_path), 'enc': 'enc',
                                     'cfgdir': 'ACCOUNT-B', 'force': True})
    assert seen == ['ACCOUNT-B']


def test_a10_reaped_job_has_an_end_time(monkeypatch):
    job = gui_api.new_job('stuck test')
    job['status'] = 'running'
    job['started'] = time.time() - gui_api._STUCK_AFTER - 60
    job['beat'] = None
    with gui_api._JOBS_LOCK:
        gui_api._JOBS[job['id']] = job
    try:
        with gui_api._JOBS_LOCK:
            gui_api._reap_locked()
        status = gui_api.job_status(job['id'])
        assert status['status'] == 'error'
        assert status['ended'] > 0
    finally:
        with gui_api._JOBS_LOCK:
            gui_api._JOBS.pop(job['id'], None)


def _argv_recorder(monkeypatch):
    calls = []

    def fake(args, cfgdir=None, timeout=60):
        calls.append(list(args))
        return True, ''
    monkeypatch.setattr(mcp_mod, 'mcp_cli', fake)
    return calls


@pytest.mark.xfail(strict=True, reason='api_mcp_add splits the stdio command on whitespace, so a quoted '
               'path with spaces reaches the CLI as fragments and the add reports ok')
def test_a8_quoted_command_path_stays_one_argument(monkeypatch):
    calls = _argv_recorder(monkeypatch)
    gui_api.api_mcp_add({}, {'name': 'srv', 'transport': 'stdio',
                             'command': 'node "C:\\Program Files\\mcp\\index.js" --stdio'})
    argv = calls[0]
    assert any('Program' in a and 'Files' in a for a in argv), argv


@pytest.mark.xfail(strict=True, reason='an empty command registers a stdio server with no command and '
               'reports ok')
def test_a8_empty_command_is_refused(monkeypatch):
    calls = _argv_recorder(monkeypatch)
    out = gui_api.api_mcp_add({}, {'name': 'srv', 'transport': 'stdio', 'command': '   '})
    assert out['ok'] is False
    assert calls == []


def test_a9_usage_refresh_is_single_flight(monkeypatch):
    release = threading.Event()
    started = []

    def slow_refresh():
        started.append(1)
        release.wait(5)
    monkeypatch.setattr(usage_mod, 'refresh_now', slow_refresh)
    monkeypatch.setattr(usage_mod, '_targets', lambda: [])
    try:
        for _ in range(5):
            gui_api.api_usage_plan({'refresh': '1'}, {})
        time.sleep(0.3)
        assert len(started) == 1
    finally:
        release.set()


def test_a9_plain_usage_read_does_not_refresh(monkeypatch):
    started = []
    monkeypatch.setattr(usage_mod, 'refresh_now', lambda: started.append(1))
    monkeypatch.setattr(usage_mod, '_ensure_started', lambda: None)
    monkeypatch.setattr(usage_mod, '_targets', lambda: [])
    gui_api.api_usage_plan({}, {})
    time.sleep(0.1)
    assert started == []


def test_a9_successive_refresh_clicks_each_get_a_pass(monkeypatch):
    """T-3199 companion pin: the single-flight dedups CONCURRENT requests, not
    successive clicks — once a held pass finishes, the next ?refresh=1 starts a
    fresh one (and the thread body's finally is what lets it). Every wait is
    bounded, the gate is set in finally, and no thread the test does not own
    is ever joined."""
    gate = threading.Event()
    inside = threading.Event()
    started = []

    def slow_refresh():
        started.append(1)
        inside.set()
        gate.wait(5)                    # bounded; released in the finally below
    monkeypatch.setattr(usage_mod, 'refresh_now', slow_refresh)
    monkeypatch.setattr(usage_mod, '_targets', lambda: [])
    deadline = time.time() + 5
    try:
        # click 1: poll the arm until a pass is taken (a call is deduped while
        # some earlier pass drains, and that drain is itself bounded)
        while not inside.wait(0.05) and time.time() < deadline:
            gui_api.api_usage_plan({'refresh': '1'}, {})
        assert len(started) == 1, started            # pass 1 taken, parked in refresh
        gui_api.api_usage_plan({'refresh': '1'}, {})  # concurrent with it: deduped
        assert len(started) == 1, started
        gate.set()                                   # pass 1 finishes and clears the flag
        while time.time() < deadline:                # so the next click gets its own pass
            gui_api.api_usage_plan({'refresh': '1'}, {})
            if len(started) == 2:
                break
            time.sleep(0.05)
        assert len(started) == 2, started
    finally:
        gate.set()


def test_a6_label_with_negative_index_touches_nothing(monkeypatch):
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {'hooks': {'PreToolUse': ['first', 'last']}})
    monkeypatch.setattr(hooks, '_cmd_keys', lambda e: e)
    labelled = []
    monkeypatch.setattr(hooks, 'set_label', lambda event, cmds, **kw: labelled.append(cmds))
    out = gui_api.api_hooks_label({}, {'event': 'PreToolUse', 'index': -1, 'name': 'x'})
    assert out['ok'] is False
    assert labelled == []


def test_a6_toggle_and_remove_refuse_a_negative_index(monkeypatch):
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {'hooks': {'PreToolUse': ['first', 'last']}})
    saved = []
    monkeypatch.setattr(hooks, '_save', lambda *a, **k: saved.append(a) or True)
    assert hooks.remove_hook('PreToolUse', -1, True, 'FAKE-CFG') is False
    assert hooks.set_hook_enabled('PreToolUse', -1, False, 'FAKE-CFG') is False
    assert saved == []
