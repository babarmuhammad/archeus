"""Card fyq1327 (P24): GUI claim takeover, health symlink gate, scan-lock clear.

gui: a holder with no url and an undeterminable pid is stale after the wait; the wait
loop opens a url only when it answers; a live holder whose page misses one probe is kept.
health: a symlinked .claude directory leaves the project, so its settings are not read.
memory: an empty (undescribable) scan lock still inside its claim window is kept.

Browsers, servers and pid probes are stand-ins; symlinks are skipped where the host
refuses them.
"""
import json
import subprocess
import os
import time

import pytest

from claude_sessions import gui, health, memory

LIVE_URL = 'http://127.0.0.1:5555/?k=first-instance'
SECRET = 'hunter2-fyq1327'


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'browser'})
    started = []
    monkeypatch.setattr('claude_sessions.gui_api.start_auto_memory_scheduler',
                        lambda: started.append(1))
    os.makedirs(os.path.dirname(gui._claim_path()), exist_ok=True)
    return started


@pytest.fixture
def served(monkeypatch):
    seen = {'made': 0}

    class _Srv:
        server_address = ('127.0.0.1', 5555)

        def serve_forever(self):
            pass

        def shutdown(self):
            pass

        def server_close(self):
            pass

    def make(port=0):
        seen['made'] += 1
        return _Srv()
    monkeypatch.setattr(gui, 'make_server', make)
    return seen


@pytest.fixture
def opened(monkeypatch):
    urls = []
    monkeypatch.setattr('webbrowser.open', lambda u, *a, **k: urls.append(u) or True)
    return urls


def _write_claim(text):
    with open(gui._claim_path(), 'w', encoding='utf-8') as f:
        f.write(text)


def _age(seconds):
    old = time.time() - seconds
    os.utime(gui._claim_path(), (old, old))


def test_no_url_claim_with_undeterminable_pid_is_taken_over_after_the_wait(
        home, served, opened, monkeypatch, capsys):
    _write_claim(json.dumps({'pid': 4242}))
    _age(60)
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: None)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 0.05)

    assert not gui.run_gui(open_browser=False)

    assert home == [1] and served['made'] == 1
    assert 'already running' not in capsys.readouterr().out
    assert not os.path.exists(gui._claim_path())


def test_young_no_url_claim_with_undeterminable_pid_is_still_waited_for(
        home, served, opened, monkeypatch, capsys):
    _write_claim(json.dumps({'pid': 4242}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: None)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 0.05)

    assert gui.run_gui(open_browser=False) == 0

    assert home == [] and served['made'] == 0
    assert 'archeus GUI already running' in capsys.readouterr().out


def test_wait_loop_does_not_open_a_url_that_does_not_answer(
        home, served, opened, monkeypatch, capsys):
    _write_claim(json.dumps({'pid': 4242}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: False)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 2.0)

    def holder_publishes_url(_seconds):
        _write_claim(json.dumps({'pid': 4242, 'url': LIVE_URL}))
    monkeypatch.setattr(gui.time, 'sleep', holder_publishes_url)

    assert gui.run_gui(open_browser=False) == 0

    assert opened == []
    assert home == [] and served['made'] == 0


def test_live_holder_is_kept_when_one_probe_misses(
        home, served, opened, monkeypatch):
    _write_claim(json.dumps({'pid': 4242, 'url': LIVE_URL}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_PROBE_GAP_S', 0.01, raising=False)
    calls = {'n': 0}

    def first_probe_misses(url, *a):
        calls['n'] += 1
        return calls['n'] > 1
    monkeypatch.setattr(gui, '_answers', first_probe_misses)

    assert gui.run_gui(open_browser=False) == 0

    assert home == [] and served['made'] == 0
    assert opened == [LIVE_URL]
    assert _claim_is_there()


def _claim_is_there():
    return os.path.exists(gui._claim_path())


def test_live_holder_whose_page_misses_two_probes_is_taken_over(
        home, served, opened, monkeypatch):
    _write_claim(json.dumps({'pid': 4242, 'url': LIVE_URL}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_PROBE_GAP_S', 0.01, raising=False)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: False)

    assert not gui.run_gui(open_browser=False)

    assert home == [1] and served['made'] == 1
    assert opened == []


@pytest.mark.parametrize('link_name', ['settings.json'])
def test_settings_read_through_a_symlinked_claude_dir_is_refused(tmp_path, monkeypatch, link_name):
    from claude_sessions import repos
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')
    outside = tmp_path / 'outside_claude'
    outside.mkdir()
    (outside / link_name).write_text(
        json.dumps({'permissions': {'allow': ['Bash(PGPASSWORD=%s psql)' % SECRET]}}),
        encoding='utf-8')
    proj = tmp_path / 'proj'
    proj.mkdir()
    link = str(proj / '.claude')
    try:
        os.symlink(str(outside), link, target_is_directory=True)
    except (OSError, NotImplementedError):
        # Windows without the symlink privilege: an NTFS junction is the same redirect
        if subprocess.run(['cmd', '/c', 'mklink', '/J', link, str(outside)],
                          capture_output=True).returncode != 0:
            pytest.skip('host allows neither directory symlinks nor junctions')

    found = health.settings_hygiene(str(proj))

    assert found == [], found
    assert SECRET not in json.dumps(found)


def test_empty_scan_lock_inside_its_claim_window_is_kept(tmp_path):
    proj = str(tmp_path / 'proj')
    p = memory._scan_lock_path(proj)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w').close()

    memory.clear_scan_lock(proj)

    assert os.path.isfile(p)


def test_old_empty_scan_lock_is_removed(tmp_path):
    proj = str(tmp_path / 'proj')
    p = memory._scan_lock_path(proj)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w').close()
    old = time.time() - 3600
    os.utime(p, (old, old))

    memory.clear_scan_lock(proj)

    assert not os.path.exists(p)
