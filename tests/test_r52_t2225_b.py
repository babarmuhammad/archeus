"""T-2225 probes, second pass (F7..F12 of the Qwen transcript/render/ui review).

Strict xfail probes state the behaviour a fix must produce; a strict marker
turns a fixed defect into a failure that says the marker must go. Nothing here
reads a real settings file or a real transcript: settings and menus are stubbed.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as _c, ui  # noqa: E402


def _budget_entry(monkeypatch, typed):
    saved = []
    picks = iter(['headless_budget_usd', 'back'])
    monkeypatch.setattr(ui, 'load_settings', lambda: dict(_c._DEFAULT_SETTINGS))
    monkeypatch.setattr(ui, 'save_settings', lambda s: saved.append(dict(s)) or True)
    monkeypatch.setattr(ui, 'menu', lambda items, title='', **kw: next(picks))
    monkeypatch.setattr(ui, 'text_input', lambda *a, **k: typed)
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)
    for name in ('_automode_label', '_failover_label', '_update_label', '_theme_picker'):
        monkeypatch.setattr(ui, name, lambda *a, **k: '')
    ui.settings_menu()
    return saved


def test_f12_typed_nan_budget_is_refused(monkeypatch):
    saved = _budget_entry(monkeypatch, 'nan')
    assert saved == []


def test_f12_typed_number_budget_is_stored(monkeypatch):
    saved = _budget_entry(monkeypatch, '2.5')
    assert saved and saved[-1]['headless_budget_usd'] == 2.5
