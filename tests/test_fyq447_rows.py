"""Audit rows T-9243 F4 and F5 (gui_api budget and timeout bounds; quit cancels running jobs)."""

import pytest

from claude_sessions import gui, gui_api


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


@pytest.fixture
def loops(monkeypatch):
    calls = []
    monkeypatch.setattr(gui_api, 'start_auto_memory_scheduler', lambda: calls.append('start'))
    monkeypatch.setattr(gui_api, 'stop_auto_memory_scheduler', lambda: calls.append('stop'))
    from claude_sessions import usage
    monkeypatch.setattr(usage, 'stop_background', lambda: calls.append('usage'))
    monkeypatch.setattr(gui, 'QUIT_HOOK', None)
    return calls


def test_provider_probe_rejects_unbounded_numbers_before_any_job_starts(monkeypatch):
    started = []
    monkeypatch.setattr(gui_api, 'start_job', lambda *a, **k: started.append(a) or 'jid')
    for name in ('want', 'budget', 'timeout'):
        with pytest.raises(gui_api.BadRequest):
            gui_api.api_job_start({}, {'kind': 'provider_probe', name: 10 ** 9})
    assert started == []


def test_provider_probe_with_defaults_still_starts(monkeypatch):
    started = []
    monkeypatch.setattr(gui_api, 'start_job', lambda *a, **k: started.append(a) or 'jid')
    gui_api.api_job_start({}, {'kind': 'provider_probe'})
    assert len(started) == 1


def test_server_close_cancels_a_running_job_and_its_process(monkeypatch, loops):
    killed = []
    monkeypatch.setattr(gui_api._proc, 'kill_tree', killed.append)
    job = gui_api.new_job('fyq447 running job')
    proc = object()
    job['procs'].append(proc)
    with gui_api._JOBS_LOCK:
        gui_api._JOBS[job['id']] = job
    try:
        srv = gui.make_server(0)
        srv.server_close()
    finally:
        with gui_api._JOBS_LOCK:
            gui_api._JOBS.pop(job['id'], None)
    assert killed == [proc]
    assert job['status'] == 'cancelled'
    assert loops == ['stop', 'usage']
