"""pv20-fyq1385 (P24 fix, triage-qwen-r67-1372/1373/1374): GUI claim liveness and crash,
Qt listener close, settings hygiene containment.

Fixes: the claim probe fails closed on an unreadable claim, a non-string claim url does
not crash run_gui, an eviction unlinks only the claim it probed, the Qt serve thread
start closes the listener on failure, and settings hygiene reads nothing outside the
project or from an empty project path.
Two OWNER items are strict xfails: their pinned tests (fyq1296, fyq1327) forbid the
behaviour the triage asks for until the owner decides.

Servers, browsers and Qt are stand-ins; the junction is a local directory link.
"""
import json
import os
import subprocess
import sys
from unittest import mock

import pytest

from claude_sessions import gui, gui_qt, health
from claude_sessions import repos

LIVE_URL = 'http://127.0.0.1:5555/?k=first-instance'
OTHER_URL = 'http://127.0.0.1:5556/?k=second-instance'
SECRET = 'hunter2-fyq1385'


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'browser'})
    monkeypatch.setattr('claude_sessions.gui_api.start_auto_memory_scheduler', lambda: None)
    os.makedirs(os.path.dirname(gui._claim_path()), exist_ok=True)
    return gui._claim_path()


def _write_claim(path, rec):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(json.dumps(rec))


def _junction(link, target):
    try:
        os.symlink(str(target), str(link), target_is_directory=True)
    except (OSError, NotImplementedError):
        if subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                          capture_output=True).returncode != 0:
            pytest.skip('host allows neither directory symlinks nor junctions')


def test_holder_with_unstatable_claim_is_kept_not_taken_over(home, monkeypatch):
    rec = {'pid': 4242}
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: None)
    monkeypatch.setattr(gui.os.path, 'getmtime', mock.Mock(side_effect=OSError('gone')))

    assert gui._holder_verdict(rec, home) != 'gone'


def test_young_claim_window_is_the_writing_constant(home, monkeypatch):
    rec = {'pid': 4242}
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: None)
    monkeypatch.setattr(gui, '_CLAIM_WAIT_S', 0.0)
    _write_claim(home, rec)

    assert gui._holder_verdict(rec, home) != 'gone'


def test_non_string_claim_url_does_not_crash_run_gui(home, monkeypatch):
    # Q150 (fyq1494): a malformed url is refused, not evicted; it used to start a second GUI
    seen = []
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: seen.append(a) or 0)
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_PROBE_GAP_S', 0.0)
    _write_claim(home, {'pid': 4242, 'url': 5555})

    assert gui.run_gui(open_browser=False) != 0
    assert seen == []
    assert os.path.exists(home)


def test_eviction_keeps_a_claim_that_changed_during_the_probe(home, monkeypatch):
    seen = []
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: seen.append(a) or 0)
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: False)
    _write_claim(home, {'pid': 4242, 'url': LIVE_URL})

    def gone_after_a_new_holder_wrote_its_claim(holder):
        _write_claim(home, {'pid': 5151, 'url': OTHER_URL})
        return True
    monkeypatch.setattr(gui, '_holder_gone', gone_after_a_new_holder_wrote_its_claim)

    gui.run_gui(open_browser=False)

    assert seen == []
    with open(home, encoding='utf-8') as f:
        assert json.load(f)['pid'] == 5151


def test_settings_hygiene_empty_project_path_reads_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')
    (tmp_path / '.claude').mkdir()
    (tmp_path / '.claude' / 'settings.json').write_text(
        json.dumps({'permissions': {'allow': ['Bash(PGPASSWORD=%s psql)' % SECRET]}}),
        encoding='utf-8')
    monkeypatch.chdir(tmp_path)

    assert health.settings_hygiene('') == []


def test_rules_dir_behind_a_junction_is_not_listed(tmp_path, monkeypatch):
    from claude_sessions.memrules import RULE_PREFIX
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')
    outside = tmp_path / 'outside_claude'
    (outside / 'rules').mkdir(parents=True)
    (outside / 'rules' / (RULE_PREFIX + 'x.md')).write_text('x', encoding='utf-8')
    proj = tmp_path / 'proj'
    proj.mkdir()
    _junction(proj / '.claude', outside)
    root = os.path.normcase(os.path.realpath(proj))
    listed = []
    real_listdir = os.listdir

    def spy(p='.'):
        listed.append(p)
        return real_listdir(p)
    monkeypatch.setattr(os, 'listdir', spy)

    health.settings_hygiene(str(proj))

    assert [p for p in listed if not os.path.normcase(os.path.realpath(p)).startswith(root)] == []


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a symlinked or junctioned .claude is dropped with no row (fyq1327 pins '
    'found == []). Recommend one row "outside the project" with no file content.'))
def test_owner_symlinked_claude_dir_reports_a_row(tmp_path, monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')
    outside = tmp_path / 'outside_claude'
    outside.mkdir()
    (outside / 'settings.json').write_text(
        json.dumps({'permissions': {'allow': ['Bash(PGPASSWORD=%s psql)' % SECRET]}}),
        encoding='utf-8')
    proj = tmp_path / 'proj'
    proj.mkdir()
    _junction(proj / '.claude', outside)

    found = health.settings_hygiene(str(proj))

    assert any('outside' in json.dumps(row) for row in found), found
    assert SECRET not in json.dumps(found)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a second --gui whose holder page does not answer exits 0 with "already '
    'running" (pinned by fyq1296 and fyq1327). Recommend exit 1 and printing the claim path.'))
def test_owner_second_gui_with_unanswering_holder_exits_nonzero(home, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(gui, '_serve_gui', lambda *a: seen.append(a) or 0)
    monkeypatch.setattr('claude_sessions.proc.pid_alive', lambda pid: True)
    monkeypatch.setattr(gui, '_holder_gone', lambda holder: False)
    monkeypatch.setattr(gui, '_answers', lambda url, *a: False)
    _write_claim(home, {'pid': 4242, 'url': LIVE_URL})

    assert gui.run_gui(open_browser=False) != 0
    assert seen == []


def test_qt_serve_thread_failure_closes_the_listener(monkeypatch):
    for name in ('PySide6', 'PySide6.QtWidgets', 'PySide6.QtWebEngineWidgets', 'PySide6.QtGui',
                 'PySide6.QtCore', 'PySide6.QtWebEngineCore'):
        monkeypatch.setitem(sys.modules, name, mock.MagicMock())

    class _Srv:
        server_address = ('127.0.0.1', 5555)
        shut = closed = False

        def serve_forever(self):
            pass

        def shutdown(self):
            self.shut = True

        def server_close(self):
            self.closed = True

    class _NoThread:
        def __init__(self, *a, **k):
            pass

        def start(self):
            raise RuntimeError("can't start new thread")

    srv = _Srv()
    monkeypatch.setattr(gui, 'make_server', lambda *a, **k: srv)
    monkeypatch.setattr(gui_qt.threading, 'Thread', _NoThread)

    with pytest.raises(RuntimeError):
        gui_qt.run_desktop()

    assert srv.closed is True and srv.shut is False
