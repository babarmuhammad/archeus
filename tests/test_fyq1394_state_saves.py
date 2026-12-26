import builtins
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import Sandbox
from claude_sessions import config as _c, gui_api, jsonstore, sessions, stats


@pytest.fixture(autouse=True)
def _clean_jsonstore_state():
    def clear():
        jsonstore.unreadable.clear()
        jsonstore._os_error.clear()
        jsonstore.last_corruption.clear()
    clear()
    yield
    clear()


def test_account_switch_reports_a_refused_settings_save(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(_c, 'save_settings', lambda s: False)
    r = gui_api.api_accounts_post({}, {'action': 'switch', 'name': 'default'})
    assert r['ok'] is False and r['error']


def test_memory_budget_reports_a_refused_settings_save(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(_c, 'save_settings', lambda s: False)
    r = gui_api.api_memory_toggles({}, {'enc': 'x', 'budget': 900})
    assert r['ok'] is False and r['error']


def test_disk_cache_never_read_is_not_replaced(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    cache = stats.cache_file
    with open(cache, 'w', encoding='utf-8') as f:
        f.write('{"keep": 1}')
    real_open = builtins.open

    def refuse_cache(path, *a, **k):
        if os.path.abspath(str(path)) == os.path.abspath(cache):
            raise PermissionError(13, 'denied')
        return real_open(path, *a, **k)

    monkeypatch.setattr(builtins, 'open', refuse_cache)
    assert stats._load_disk_cache() == {}
    monkeypatch.setattr(builtins, 'open', real_open)
    stats._cache_dirty = True
    stats.save_disk_cache()
    with open(cache, encoding='utf-8') as f:
        assert f.read() == '{"keep": 1}'
    assert stats._cache_dirty is True


def test_disk_cache_saves_when_the_file_was_absent(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    session = tmp_path / 'session.jsonl'
    session.write_text('{}', encoding='utf-8')
    stats._disk_cache = {str(session): {'key': [1, 1], 'stats': {'count': 1}}}
    stats._cache_dirty = True
    stats.save_disk_cache()
    with open(stats.cache_file, encoding='utf-8') as f:
        assert str(session) in json.load(f)
    assert stats._cache_dirty is False


def test_last_session_wrong_type_is_quarantined_not_overwritten(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    path = sessions.last_session_file
    with open(path, 'w', encoding='utf-8') as f:
        f.write('"not a list"')
    sessions.save_last_session(str(tmp_path), 'enc-x', 'sid-x', cfgdir=str(tmp_path))
    moved = [n for n in os.listdir(os.path.dirname(path)) if n.startswith('last-session.json.corrupt-')]
    assert len(moved) == 1
    with open(os.path.join(os.path.dirname(path), moved[0]), encoding='utf-8') as f:
        assert f.read() == '"not a list"'
    with open(path, encoding='utf-8') as f:
        assert json.load(f)[0]['session_id'] == 'sid-x'


def test_last_session_wrong_type_not_overwritten_when_move_aside_fails(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    path = sessions.last_session_file
    with open(path, 'w', encoding='utf-8') as f:
        f.write('"not a list"')
    real_replace = os.replace

    def refuse_quarantine(src, dst):
        if '.corrupt-' in str(dst):
            raise PermissionError(13, 'denied')
        return real_replace(src, dst)

    monkeypatch.setattr(os, 'replace', refuse_quarantine)
    sessions.save_last_session(str(tmp_path), 'enc-x', 'sid-x', cfgdir=str(tmp_path))
    with open(path, encoding='utf-8') as f:
        assert f.read() == '"not a list"'
