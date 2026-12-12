"""fyq1579 (owner answer Q314, 2026-12-12): every session row that has a cfgdir carries its key.

fyq1574 sent one key per home (harnesses.home_key) for account homes, harness homes and launch
targets. A session row's own cfgdir still had no key, so the page compared it with its local
pathKey. This file pins:

- every session row the server sends (live, archived, recent) carries cfgdir_key = home_key(cfgdir),
  the fold computed once per payload;
- a row with no cfgdir carries '' (nothing to key);
- the node side (tests/test_fyq1579_page_session_keys.py) reads these keys, not the path spelling.
"""
import os

import pytest

from claude_sessions import denygen, harnesses as _h


def _fake_project(tmp_path):
    """One account folder laid out the way account_folders_for names it."""
    cfg = tmp_path / 'cfg'
    folder = cfg / 'projects' / 'enc'
    folder.mkdir(parents=True)
    return str(cfg), str(folder)


def test_helper_keys_each_row_with_its_cfgdir_and_folds_once(tmp_path):
    cfg = str(tmp_path / 'Cfg')
    rows = [{'sid': 'a', 'cfgdir': cfg}, {'sid': 'b', 'cfgdir': ''}, {'sid': 'c'}]
    out = _h.with_home_keys(rows)
    fold = denygen._case_insensitive_fs()
    assert out is rows
    assert rows[0]['cfgdir_key'] == _h.home_key(cfg, fold)
    assert rows[0]['cfgdir_key']
    assert rows[1]['cfgdir_key'] == ''
    assert rows[2]['cfgdir_key'] == ''


def test_live_session_rows_carry_their_home_key(tmp_path, monkeypatch):
    from claude_sessions import gui, sessions, stats
    cfg, folder = _fake_project(tmp_path)
    monkeypatch.setattr(sessions, 'account_folders_for', lambda enc: [('work', folder)])
    monkeypatch.setattr(sessions, 'scan_sessions', lambda f: [(1.0, 'sid1', 'hello', 3)])
    monkeypatch.setattr(sessions, 'load_name', lambda f, s: '')
    monkeypatch.setattr(sessions, 'get_session_title', lambda p: 'T')
    monkeypatch.setattr(sessions, 'load_session_providers', lambda f: {})
    monkeypatch.setattr(sessions, 'resolve_provider', lambda rec, sid, st: False)
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(stats, '_sum_usage', lambda st: {})
    monkeypatch.setattr(stats, 'fmt_tok', lambda n: '')
    rows = gui.list_sessions('enc')
    assert rows and rows[0]['cfgdir'] == cfg
    assert rows[0]['cfgdir_key'] == _h.home_key(cfg, denygen._case_insensitive_fs())


def test_archived_session_rows_carry_their_home_key(tmp_path, monkeypatch):
    from claude_sessions import gui_api, session_menu, sessions, stats
    cfg, folder = _fake_project(tmp_path)
    monkeypatch.setattr(sessions, 'account_folders_for', lambda enc: [('work', folder)])
    monkeypatch.setattr(session_menu, '_arch_of', lambda f: f)
    monkeypatch.setattr(sessions, 'scan_sessions', lambda f: [(1.0, 'sid1', 'hello', 3)])
    monkeypatch.setattr(sessions, 'load_name', lambda f, s: '')
    monkeypatch.setattr(sessions, 'load_session_providers', lambda f: {})
    monkeypatch.setattr(sessions, 'resolve_provider', lambda rec, sid, st: False)
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    rows = gui_api.api_archived({'enc': 'enc'}, None)['sessions']
    assert rows and rows[0]['cfgdir'] == cfg
    assert rows[0]['cfgdir_key'] == _h.home_key(cfg, denygen._case_insensitive_fs())


def test_recent_session_rows_carry_their_home_key(tmp_path, monkeypatch):
    from claude_sessions import gui, sessions
    cfg, folder = _fake_project(tmp_path)
    monkeypatch.setattr(sessions, 'load_recent_sessions', lambda n: [{
        'encoded_name': 'enc', 'project_path': str(tmp_path / 'proj'), 'session_id': 'sid1',
        'cfgdir': cfg, 'timestamp': None, 'preview': 'p'}])
    monkeypatch.setattr(sessions, 'load_name', lambda f, s: 'n')
    monkeypatch.setattr(sessions, 'get_session_title', lambda p: '')
    monkeypatch.setattr(sessions, 'format_age', lambda t: '')
    monkeypatch.setattr(gui, 'list_projects', lambda: [])
    monkeypatch.setattr(gui, 'all_config_dirs', lambda: [])
    payload = gui.state_payload()
    rows = payload['recent']
    assert rows and rows[0]['cfgdir'] == cfg
    assert rows[0]['cfgdir_key'] == _h.home_key(cfg, denygen._case_insensitive_fs())


def test_account_rows_of_the_state_carry_their_home_key(tmp_path, monkeypatch):
    # review of fyq1579: with pathKey gone, ST.accounts was the last server list without a
    # key, so an account home compared as written until the Plugins page had been opened
    from claude_sessions import gui, sessions
    monkeypatch.setattr(sessions, 'load_recent_sessions', lambda n: [])
    monkeypatch.setattr(gui, 'list_projects', lambda: [])
    home = str(tmp_path / 'Work')
    monkeypatch.setattr(gui, 'all_config_dirs', lambda: [('work', home)])
    accts = gui.state_payload()['accounts']
    assert accts == [{'name': 'work', 'dir': home,
                      'key': _h.home_key(home, denygen._case_insensitive_fs())}]
