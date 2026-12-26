"""fyq698 triage: tools/probe_layout_qt.py exits 1 when its own verdict is MISSING
(review T-9337 #1). The Qt shell and the page are faked; nothing is shown."""

import importlib
import json
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _run(monkeypatch, res):
    qtcore = types.ModuleType('PySide6.QtCore')
    qtcore.QTimer = types.SimpleNamespace(singleShot=lambda ms, fn: fn())
    monkeypatch.setitem(sys.modules, 'PySide6', types.ModuleType('PySide6'))
    monkeypatch.setitem(sys.modules, 'PySide6.QtCore', qtcore)

    class Page:
        def runJavaScript(self, js, cb=None):
            if cb is None:
                return
            cb(True if 'window.NAV' in js else json.dumps(res))

    class View:
        def page(self):
            return Page()

    class App:
        def quit(self):
            pass

    gui_qt = importlib.import_module('claude_sessions.gui_qt')

    def fake_run_desktop(on_ready=None):
        on_ready(View(), App())

    monkeypatch.setattr(gui_qt, 'run_desktop', fake_run_desktop)
    probe = importlib.import_module('tools.probe_layout_qt')
    return probe.main()


CLEAN = {'ua': 'x', 'supports': {'container': True}, 'cardIsContainer': 'inline-size',
         'contentIsContainer': True, 'contentCols': 1, 'pile': 'ok', 'wideTables': []}


def test_probe_exits_zero_on_a_clean_layout(monkeypatch, capsys):
    assert _run(monkeypatch, CLEAN) == 0


def test_probe_exits_nonzero_when_its_verdict_is_missing(monkeypatch, capsys):
    bad = dict(CLEAN, cardIsContainer='none')
    assert _run(monkeypatch, bad) == 1
    assert 'MISSING' in capsys.readouterr().out
