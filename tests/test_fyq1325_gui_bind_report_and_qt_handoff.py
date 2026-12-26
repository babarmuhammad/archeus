"""pv20-fyq1325 (P24 fix, T-2652 F1, F2): a failed GUI bind is printed to stderr as well
as logged, and the Qt shell reports a bind failure and returns, so the browser shell
does not bind the port a second time.
"""
import sys
from unittest import mock

import pytest

from claude_sessions import gui


class _Log:
    def __init__(self):
        self.errors = []

    def error(self, msg, *args):
        self.errors.append(msg % args)

    def exception(self, msg, *args):
        self.errors.append(msg)

    def warning(self, *args):
        pass


@pytest.fixture
def quiet(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    log = _Log()
    monkeypatch.setattr(gui._c, 'log', log)
    monkeypatch.setattr('claude_sessions.gui_api.start_auto_memory_scheduler', lambda: None)
    return log


@pytest.fixture
def qt_stubs(monkeypatch):
    for name in ('PySide6', 'PySide6.QtWidgets', 'PySide6.QtWebEngineWidgets',
                 'PySide6.QtGui', 'PySide6.QtCore'):
        monkeypatch.setitem(sys.modules, name, mock.MagicMock())


def _no_port(binds):
    def make(port=0):
        binds.append(port)
        raise OSError('no free port')
    return make


def test_browser_bind_failure_prints_one_line_to_stderr(quiet, monkeypatch, capsys):
    monkeypatch.setattr(gui, 'make_server', _no_port([]))

    assert gui._serve_gui('browser', False) == 1

    err = capsys.readouterr().err
    assert err.count('cannot bind a local port') == 1
    assert len(quiet.errors) == 1


def test_qt_bind_failure_is_reported_once_and_port_is_not_bound_twice(
        quiet, qt_stubs, monkeypatch, capsys):
    binds = []
    monkeypatch.setattr(gui, 'make_server', _no_port(binds))
    monkeypatch.setattr(gui, 'load_settings', lambda: {'gui_shell': 'qt'})

    assert gui.run_gui(open_browser=False) == 1

    assert len(binds) == 1
    assert capsys.readouterr().err.count('cannot bind a local port') == 1
    assert quiet.errors == ['gui: cannot bind a local port: no free port']
