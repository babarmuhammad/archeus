"""Fyq878 (Qwen T-9394 items 5, 6, 9): the brief dismiss, session export and
project health GET handlers take a project path from the request and must
refuse one that is not a known project, the same way their siblings do."""

import pytest

from claude_sessions import brief, gui_api, health, transcript


@pytest.fixture
def layout(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    outside = tmp_path / 'outside'
    proj.mkdir()
    outside.mkdir()
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(proj), 'enc', None)])
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: str(tmp_path / 'folder'))
    return proj, outside


def test_brief_dismiss_refuses_a_path_that_is_not_a_known_project(layout, monkeypatch):
    _proj, outside = layout
    dismissed = []
    monkeypatch.setattr(brief, 'dismiss_scan_item', lambda *a: dismissed.append(a) or 1)
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_brief_dismiss, {},
                     {'path': str(outside), 'enc': 'e', 'text': 'x'})
    assert dismissed == []


def test_health_get_refuses_a_path_that_is_not_a_known_project(layout, monkeypatch):
    _proj, outside = layout
    checked = []
    monkeypatch.setattr(health, 'check_project', lambda *a: checked.append(a) or [])
    monkeypatch.setattr(health, 'frequent_bash_commands', lambda f: [])
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_health, {'path': str(outside), 'enc': 'e'}, {})
    assert checked == []


def test_session_export_refuses_a_path_that_is_not_a_known_project(layout, monkeypatch):
    _proj, outside = layout
    exported = []
    monkeypatch.setattr(transcript, 'export_transcript',
                        lambda *a: exported.append(a) or (True, 'ok'))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_session_export, {},
                     {'path': str(outside), 'enc': 'e', 'sid': 's'})
    assert exported == []


def test_session_export_passes_a_known_project_on(layout, monkeypatch):
    proj, _outside = layout
    exported = []
    monkeypatch.setattr(transcript, 'export_transcript',
                        lambda *a: exported.append(a) or (True, 'ok'))
    gui_api.call(gui_api.api_session_export, {},
                 {'path': str(proj), 'enc': 'e', 'sid': 's'})
    assert exported[0][2] == str(proj)
