import pytest

from claude_sessions import gui_api, health, memory


@pytest.fixture()
def folder(monkeypatch, tmp_path):
    proj_folder = str(tmp_path / 'folder')
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: proj_folder)
    return proj_folder


def test_autoscan_refuses_a_path_that_is_not_a_known_repo(monkeypatch, folder, tmp_path):
    started = []
    monkeypatch.setattr(memory, 'scan_lock_status', lambda p: None)
    monkeypatch.setattr(memory, 'refresh_on_open', lambda p, e: True)
    monkeypatch.setattr(memory, 'is_stale', lambda p, f: True)
    monkeypatch.setattr(gui_api, '_refresh_async', lambda *a, **k: started.append(a))
    body = {'path': str(tmp_path / 'cloned'), 'enc': 'e', 'force': True}
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_memory_autoscan, {}, body)
    assert started == []


def test_allowlist_refuses_a_path_that_is_not_a_known_project(monkeypatch, folder, tmp_path):
    proposed = []
    monkeypatch.setattr(health, 'propose_allowlist', lambda p, f: proposed.append(p) or (0, ''))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_health_allowlist, {}, {'path': str(tmp_path / 'x'), 'enc': 'e'})
    assert proposed == []
