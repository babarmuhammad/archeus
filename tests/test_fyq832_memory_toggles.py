import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import Sandbox
from claude_sessions import gui_api, memhub


def _record(monkeypatch):
    calls = []
    monkeypatch.setattr(memhub, 'set_prompt_hook', lambda enc, on: calls.append(('hook', on)) or on)
    monkeypatch.setattr(memhub, 'set_memory_rules', lambda on, *a, **k: calls.append(('rules', on)) or on)
    return calls


def test_an_invalid_rules_flag_writes_nothing(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    calls = _record(monkeypatch)
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_memory_toggles({}, {'enc': 'x', 'hook': True, 'rules': 'yes'})
    assert calls == []


def test_a_hook_flag_that_did_not_stick_is_an_error(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(memhub, 'set_prompt_hook', lambda enc, on: False)
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_memory_toggles({}, {'enc': 'x', 'hook': True})
