"""One archeus GUI per ARCHEUS_HOME (Q113, owner answer 2026-12-09 (a)).

A second run_gui finds the first instance's claim, opens its page url and exits 0
without starting the scheduler or a server. Every server, scheduler, window and
browser call here is a stand-in.
"""
import json
import os
import sys
import time
import types

import pytest

from claude_sessions import gui

LIVE_URL = 'http://127.0.0.1:5555/?k=first-instance'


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
            seen['during'] = _read(gui._claim_path())

        def shutdown(self):
            pass

        def server_close(self):
            seen['closed'] = True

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


def _read(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _write_claim(text):
    with open(gui._claim_path(), 'w', encoding='utf-8') as f:
        f.write(text)


def test_second_gui_with_live_claim_opens_first_url_and_starts_nothing(
        home, served, opened, monkeypatch, capsys):
    _write_claim(json.dumps({'pid': 4242, 'url': LIVE_URL}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: True)

    assert gui.run_gui(open_browser=False) == 0

    assert home == [] and served['made'] == 0
    assert opened == [LIVE_URL]
    assert 'archeus GUI already running' in capsys.readouterr().out
    assert _read(gui._claim_path()) == {'pid': 4242, 'url': LIVE_URL}


def test_stale_claim_is_replaced_and_the_run_proceeds(home, served, opened, monkeypatch):
    _write_claim(json.dumps({'pid': 4242, 'url': LIVE_URL}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: False)

    assert not gui.run_gui(open_browser=False)

    assert home == [1] and served['made'] == 1
    assert served['during']['pid'] == os.getpid()
    assert served['during']['url'].startswith('http://127.0.0.1:5555/?k=')
    assert not os.path.exists(gui._claim_path())
    assert opened == []


@pytest.mark.xfail(strict=True, reason=(
    'Q150 (fyq1494, owner): an unreadable claim is not proof the holder is gone; it is '
    'refused and logged, never evicted. This pin asserted the old takeover.'))
def test_old_unparseable_claim_is_stale(home, served, monkeypatch):
    _write_claim('{not json')
    old = time.time() - 60
    os.utime(gui._claim_path(), (old, old))

    assert not gui.run_gui(open_browser=False)

    assert home == [1] and served['made'] == 1
    assert not os.path.exists(gui._claim_path())


@pytest.mark.xfail(strict=True, reason=(
    'Q150 (fyq1494, owner): an unreadable claim, even an empty one just written, is refused '
    'and logged rather than waited for. This pin asserted the old wait-and-report.'))
def test_fresh_empty_claim_is_a_starting_instance_not_a_stale_one(
        home, served, opened, monkeypatch, capsys):
    _write_claim('')
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 0.05)

    assert gui.run_gui(open_browser=False) == 0

    assert home == [] and served['made'] == 0
    assert opened == []
    assert 'archeus GUI already running' in capsys.readouterr().out


def test_live_claim_without_url_gives_up_after_the_wait(
        home, served, opened, monkeypatch, capsys):
    _write_claim(json.dumps({'pid': 4242}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 0.05)

    assert gui.run_gui(open_browser=False) == 0

    assert home == [] and served['made'] == 0
    assert opened == []
    assert 'archeus GUI already running' in capsys.readouterr().out


def test_claim_covers_the_qt_shell_and_is_removed_on_return(home, monkeypatch):
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'auto'})
    seen = {}
    stub = types.ModuleType('claude_sessions.gui_qt')

    def run_desktop():
        seen['during'] = _read(gui._claim_path())
    stub.run_desktop = run_desktop
    monkeypatch.setitem(sys.modules, 'claude_sessions.gui_qt', stub)

    assert not gui.run_gui(open_browser=False)

    assert seen['during']['pid'] == os.getpid()
    assert home == [1]
    assert not os.path.exists(gui._claim_path())


def test_live_pid_whose_page_does_not_answer_is_stale(home, served, opened, monkeypatch):
    _write_claim(json.dumps({'pid': 4242, 'url': LIVE_URL}))
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: False)

    gui.run_gui(open_browser=False)

    assert served['made'] == 1 and opened == []
