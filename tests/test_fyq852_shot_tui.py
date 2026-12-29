import importlib
import os
import sys
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
ST = importlib.import_module('shot_tui')


class _Harness:
    ESC = []

    @staticmethod
    def run_flow(mp, keys, fn):
        return None, types.SimpleNamespace(text=str(fn())), False


class _Sandbox:
    def add_project(self, *a, **k):
        return ('', '', '', [])


def _main_with(monkeypatch, run):
    import claude_sessions
    monkeypatch.setattr(claude_sessions, 'main', types.SimpleNamespace(run=run), raising=False)
    return ST._main_screen(_Harness, None, _Sandbox())


def test_a_screen_exception_stops_the_main_capture(monkeypatch):
    def boom():
        raise ValueError('render broke')
    with pytest.raises(ValueError):
        _main_with(monkeypatch, boom)


def test_a_screen_that_quits_by_exit_is_still_captured(monkeypatch):
    def quit_():
        raise SystemExit(0)
    assert _main_with(monkeypatch, quit_) == 'None'
