"""Strict xfail probes from the r52 GUI API hunt (claude_sessions/gui_api.py).

Each probe states the correct behaviour and fails for the stated reason on the
unfixed code. Nothing here spawns a process or touches the real home: every
file lives under tmp_path and the subprocess-side functions are replaced.
"""
import json

import pytest

from claude_sessions import config as _c
from claude_sessions import diskgc, gui_api, hooks


@pytest.mark.xfail(strict=True, reason='system-prompt save truncates the file before a non-string text fails')
def test_system_prompt_null_text_keeps_existing_file(tmp_path, monkeypatch):
    p = tmp_path / 'system-prompt.txt'
    p.write_text('keep this prompt\n', encoding='utf-8')
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: str(tmp_path))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_system_prompt_set, {}, {'enc': 'proj', 'text': None})
    assert p.read_text(encoding='utf-8') == 'keep this prompt\n'


@pytest.mark.xfail(strict=True, reason='disk gc treats the string "false" as apply=True and deletes')
def test_disk_gc_string_false_does_not_apply(monkeypatch):
    seen = []
    monkeypatch.setattr(diskgc, 'run', lambda **kw: seen.append(kw) or {})
    gui_api.call(gui_api.api_disk_gc, {}, {'apply': 'false', 'days': 1})
    assert seen and seen[0]['apply'] is False


@pytest.mark.xfail(strict=True, reason='hook remove with no index raises KeyError, so the caller gets a 500')
def test_hook_remove_missing_index_is_bad_request(monkeypatch):
    calls = []
    monkeypatch.setattr(hooks, 'remove_hook', lambda *a, **k: calls.append(a) or True)
    with pytest.raises(gui_api.BadRequest, match='missing parameter: index'):
        gui_api.call(gui_api.api_hooks_remove, {}, {'event': 'Stop'})
    assert calls == []


@pytest.mark.xfail(strict=True, reason='memory budget given as a list raises TypeError (500), not a 400')
def test_memory_budget_list_is_bad_request(monkeypatch):
    saves = []
    monkeypatch.setattr(_c, 'load_settings', lambda: {})
    monkeypatch.setattr(_c, 'save_settings', lambda s: saves.append(s) or True)
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_memory_toggles, {}, {'budget': [5]})
    assert saves == []


@pytest.mark.xfail(strict=True, reason='a cancel that lands before a confirm gate is undone: _gate sets status awaiting')
def test_gate_after_cancel_does_not_resurrect_job(monkeypatch):
    monkeypatch.setattr(gui_api, 'GATE_TIMEOUT', 0.2)
    job = gui_api.new_job('probe')
    monkeypatch.setitem(gui_api._JOBS, job['id'], job)
    assert gui_api.job_cancel(job['id'])
    gui_api._JOBCTX.job = job
    try:
        assert gui_api._gate(job, 'title', '', 'new', ['+new']) is False
    finally:
        gui_api._JOBCTX.job = None
    assert job['status'] == 'cancelled'
