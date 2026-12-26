"""Round 55 triage rows built on pv20-fyq376: one section per row.

Seams: monkeypatched start_job / thread stubs, fake locks, a socketserver
stub, symlinks where the platform allows them. No network, no real jobs.
"""

import inspect
import os
import re
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import gui, gui_api, memory  # noqa: E402

APP_JS = Path(__file__).resolve().parent.parent / 'claude_sessions' / 'web' / 'app.js'


def _link_dir(target, link):
    """A symlink, or on Windows a junction (needs no privilege); skip if neither works."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        if os.name != 'nt':
            pytest.skip('no symlink privilege')
        import subprocess
        if subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                          capture_output=True).returncode:
            pytest.skip('no junction support')


# ── 2297-F3: a queued connection whose thread fails to start is shut down ──

def test_2297_f3_failed_start_shuts_the_connection(monkeypatch):
    srv = gui.make_server(0)
    try:
        closed = []
        srv.shutdown_request = lambda req: closed.append(req)

        def boom(self, req, addr):
            raise RuntimeError('cannot start thread')
        monkeypatch.setattr(gui.ThreadingHTTPServer, 'process_request', boom)
        conn = object()
        assert srv._slots.acquire(blocking=False)
        with pytest.raises(RuntimeError):
            srv._start_request(conn, ('127.0.0.1', 1))
        assert closed == [conn]
        for _ in range(gui.MAX_CONNECTIONS):
            assert srv._slots.acquire(blocking=False)
    finally:
        srv.server_close()


# ── 2305-F8: a free slot is not taken past a parked waiter ──

def test_2305_f8_accept_thread_leaves_a_free_slot_to_a_parked_waiter(monkeypatch):
    srv = gui.make_server(0)
    try:
        started, closed = [], []
        monkeypatch.setattr(srv, '_start_request', lambda req, addr: started.append(req))
        srv.shutdown_request = lambda req: closed.append(req)
        srv._waiters = threading.BoundedSemaphore(1)
        srv._waiters.acquire()          # no queue room, so the only legal outcome is a refusal
        srv._parked = 1
        conn = object()
        srv.process_request(conn, ('127.0.0.1', 1))
        assert started == []
        assert closed == [conn]
    finally:
        srv.server_close()


# ── 2299-2: a busy GC reply is not shown as a successful sweep ──

def test_2299_2_gc_run_checks_busy_before_it_reports_success():
    src = APP_JS.read_text(encoding='utf-8')
    body = re.search(r'async function gcRun\(apply\)\{(.*?)\n\}', src, re.S).group(1)
    assert 'r.busy' in body
    assert body.index('r.busy') < body.index('deleted ')


# ── 2299-8: a cold dashboard poll does not wait on the single-flight lock forever ──

def test_2299_8_cold_dashboard_poll_returns_within_its_bound(monkeypatch):
    monkeypatch.setattr(gui_api, '_dash_cache', None)
    monkeypatch.setattr(gui_api, '_dash_cached_at', 0.0)
    monkeypatch.setattr(gui_api, '_DASH_WAIT', 0.2)
    release = threading.Event()
    holder = threading.Thread(target=lambda: (gui_api._DASH_LOCK.acquire(),
                                              release.wait(10),
                                              gui_api._DASH_LOCK.release()))
    holder.start()
    time.sleep(0.05)
    out = {}
    try:
        t = threading.Thread(target=lambda: out.update(v=gui_api.api_dashboard({}, {})),
                             daemon=True)
        t.start()
        t.join(3)
        assert not t.is_alive()
        assert out['v'] is None
    finally:
        release.set()
        holder.join(3)


# ── 2299-12: the GC lock comment states that it only covers this process ──

def test_2299_12_gc_lock_comment_states_one_process_scope():
    assert 'one GUI process' in inspect.getsource(gui_api.api_disk_gc)


# ── 2303-F2: a busy forget pass leaves work owed, it is not logged as an error ──

def test_2303_f2_busy_forget_pass_marks_work_owed(monkeypatch):
    monkeypatch.setattr(gui_api, '_auto_projects', lambda: [('/p', None, 'enc', None)])
    monkeypatch.setattr(memory, 'scan_lock_status', lambda path: None)
    monkeypatch.setattr(memory, 'is_stale', lambda path, folder: False)

    def busy(path, folder=None):
        raise memory.MemoryBusy('a memory scan is already running for this project')
    monkeypatch.setattr(memory, 'forget_pass', busy)
    logged = []
    monkeypatch.setattr(gui_api._c.log, 'exception', lambda *a, **k: logged.append(a))
    assert gui_api._auto_scan_pass() is True
    assert logged == []


# ── 2309-F3: a project-scoped skill install needs a project path ──

def test_2309_f3_project_scope_skill_git_install_needs_a_path(monkeypatch):
    started = []
    monkeypatch.setattr(gui_api, 'start_job', lambda *a, **k: started.append(a) or 'j')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_job_start({}, {'kind': 'skill_git_install', 'url': 'https://h/r',
                                   'scope': 'project', 'path': ''})
    assert started == []


# ── 2309-F5: a symlink to a known home is the same home for the cfgdir check ──

def test_2309_f5_symlinked_home_passes_the_cfgdir_check(tmp_path, monkeypatch):
    home = tmp_path / 'real-home'
    home.mkdir()
    link = tmp_path / 'link-home'
    _link_dir(home, link)
    monkeypatch.setattr(gui_api._harnesses, '_homes', lambda: [('claude', str(home))])
    assert gui_api._cfgdir_ok(str(link)) is True
    assert gui_api._cfgdir_ok(str(tmp_path / 'elsewhere')) is False


# ── 2309-F6: the job label is the name the project was registered under ──

def test_2309_f6_job_label_uses_the_registered_name(tmp_path, monkeypatch):
    real = tmp_path / 'real-repo'
    real.mkdir()
    link = tmp_path / 'registered-name'
    _link_dir(real, link)
    monkeypatch.setattr(gui_api, 'known_repo_dir', lambda raw: str(real))
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('claude', str(link), 'enc', None)])
    labels = []
    monkeypatch.setattr(gui_api, 'start_job', lambda label, fn: labels.append(label) or 'j')
    gui_api.api_job_start({}, {'kind': 'project_setup', 'path': str(real)})
    assert labels == ['Setting up registered-name']
