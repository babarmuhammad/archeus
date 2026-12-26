"""brief.py session diff source (_last_session_stamp, _git_repos, session_diff_rows,
session_diff). Git, repo discovery and the clock are faked; the session log is
written under tmp_path and health.SESSION_LOG is pointed at a relative path,
because the real value is absolute and would read the user's profile.
"""

import os
import time

import pytest

from claude_sessions import brief, connections, health, repos


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    monkeypatch.setattr(brief, '_diff_cache', {})
    monkeypatch.setattr(health, 'SESSION_LOG',
                        os.path.join('.archeus', 'session-log.md'))
    monkeypatch.setattr(connections, '_discover_repos',
                        lambda root, proj_folder: [])
    monkeypatch.setattr(repos, '_git',
                        lambda args, cwd, timeout=15: '')


def _project(base, stamp=None):
    base.mkdir(parents=True, exist_ok=True)
    if stamp is not None:
        log = base / '.archeus' / 'session-log.md'
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(f'## {stamp} — s1\n- did things\n', encoding='utf-8')
    return str(base)


def _git_table(monkeypatch, table, calls=None):
    def fake(args, cwd, timeout=15):
        if calls is not None:
            calls.append((cwd, list(args)))
        key = 'status' if args[0] == 'status' else 'log'
        return table.get((cwd, key), '')
    monkeypatch.setattr(repos, '_git', fake)


def test_session_diff_rows_cache_and_refresh(monkeypatch, tmp_path):
    proj = _project(tmp_path / 'p', '2026-07-05 14:30')
    root = os.path.abspath(proj)
    monkeypatch.setattr(connections, '_discover_repos', lambda r, f: [root])
    calls = []
    _git_table(monkeypatch,
               {(root, 'log'): 'abc1 fix', (root, 'status'): ' M a.py'}, calls)

    first = brief.session_diff_rows(proj, None)
    assert first['repos'][0]['commits'] == ['abc1 fix']
    n = len(calls)
    assert brief.session_diff_rows(proj, None) is first
    assert len(calls) == n
    second = brief.session_diff_rows(proj, None, refresh=True)
    assert second is not first
    assert len(calls) > n


def test_session_diff_rows_ttl_expiry(monkeypatch, tmp_path):
    clock = [1000.0]
    monkeypatch.setattr(time, 'time', lambda: clock[0])
    proj = _project(tmp_path / 'p', '2026-07-05 14:30')
    root = os.path.abspath(proj)
    monkeypatch.setattr(connections, '_discover_repos', lambda r, f: [root])
    _git_table(monkeypatch, {(root, 'log'): 'abc1 fix'})

    first = brief.session_diff_rows(proj, None)
    clock[0] = 1000.0 + brief._DIFF_TTL - 0.5
    assert brief.session_diff_rows(proj, None) is first
    clock[0] = 1000.0 + brief._DIFF_TTL + 1
    assert brief.session_diff_rows(proj, None) is not first


def test_session_diff_log_args_follow_last_session(monkeypatch, tmp_path):
    with_log = _project(tmp_path / 'with', '2026-07-05 14:30')
    without = _project(tmp_path / 'without')
    root_with = os.path.abspath(with_log)
    root_without = os.path.abspath(without)
    monkeypatch.setattr(connections, '_discover_repos',
                        lambda r, f: [r])
    calls = []
    _git_table(monkeypatch, {}, calls)

    dated = brief.session_diff_rows(with_log, None)
    assert dated['since'] == '2026-07-05'
    assert [a for c, a in calls if c == root_with and a[0] == 'log'] == [
        ['log', '--oneline', '--since=2026-07-05']]

    undated = brief.session_diff_rows(without, None)
    assert undated['since'] == ''
    assert [a for c, a in calls if c == root_without and a[0] == 'log'] == [
        ['log', '--oneline', '-10']]


def test_session_diff_no_repo_note_keeps_since(tmp_path):
    proj = _project(tmp_path / 'p', '2026-07-05 14:30')
    assert brief.session_diff_rows(proj, None) == {
        'repos': [], 'since': '2026-07-05',
        'note': '(no git repo here or in sub-projects — nothing to diff)'}
    assert brief.session_diff(proj, None) == [
        '(no git repo here or in sub-projects — nothing to diff)']


def test_session_diff_quiet_repos_note(monkeypatch, tmp_path):
    dated = _project(tmp_path / 'dated', '2026-07-05 14:30')
    root = os.path.abspath(dated)
    sub = os.path.join(root, 'api')
    monkeypatch.setattr(connections, '_discover_repos',
                        lambda r, f: [root, sub])
    _git_table(monkeypatch, {})
    assert brief.session_diff_rows(dated, None) == {
        'repos': [], 'since': '2026-07-05',
        'note': '(no changes since 2026-07-05)'}

    undated = _project(tmp_path / 'undated')
    root2 = os.path.abspath(undated)
    monkeypatch.setattr(connections, '_discover_repos', lambda r, f: [root2])
    assert brief.session_diff_rows(undated, None) == {
        'repos': [], 'since': '',
        'note': '(no changes since the last session)'}


def test_session_diff_row_shape_and_label(monkeypatch, tmp_path):
    proj = _project(tmp_path / 'p', '2026-07-05 14:30')
    root = os.path.abspath(proj)
    sub = os.path.join(root, 'api')
    commits = '\n'.join(f'c{i} change' for i in range(12))
    monkeypatch.setattr(connections, '_discover_repos',
                        lambda r, f: [root, sub])
    _git_table(monkeypatch, {
        (root, 'log'): commits,
        (root, 'status'): ' M a\n M b\n?? c',
        (sub, 'log'): 'd1 api fix',
    })
    main, api = brief.session_diff_rows(proj, None, refresh=True)['repos']
    assert main == {'label': os.path.basename(root), 'path': root,
                    'commits': [f'c{i} change' for i in range(10)],
                    'dirty': 3}
    assert api == {'label': 'api', 'path': sub,
                   'commits': ['d1 api fix'], 'dirty': 0}

    monkeypatch.setattr(connections, '_discover_repos', lambda r, f: [root])
    single = brief.session_diff_rows(proj, None, refresh=True)
    assert single['repos'][0]['label'] == ''


def test_last_session_stamp_newest_header(monkeypatch, tmp_path):
    proj = tmp_path / 'p'
    proj.mkdir()
    log = proj / '.archeus' / 'session-log.md'
    log.parent.mkdir()
    log.write_text('## 2026-07-01 09:00 — old\nbody\n'
                   '## 2026-07-05 14:30 — new\nmore\n', encoding='utf-8')
    assert brief._last_session_stamp(str(proj)) == '2026-07-05'
    assert brief._last_session_stamp(str(tmp_path / 'empty')) == ''


def test_git_repos_dedupes_and_survives_errors(monkeypatch, tmp_path):
    root = os.path.abspath(str(tmp_path / 'p'))
    sub = os.path.join(root, 'api')
    monkeypatch.setattr(connections, '_discover_repos',
                        lambda r, f: [root, sub, root, sub])
    assert brief._git_repos(str(tmp_path / 'p'), None) == [root, sub]

    def boom(r, f):
        raise RuntimeError('discovery failed')
    monkeypatch.setattr(connections, '_discover_repos', boom)
    assert brief._git_repos(str(tmp_path / 'p'), None) == []


def test_session_diff_formatter_lines(monkeypatch, tmp_path):
    proj = _project(tmp_path / 'p', '2026-07-05 14:30')
    root = os.path.abspath(proj)
    sub = os.path.join(root, 'api')
    monkeypatch.setattr(connections, '_discover_repos',
                        lambda r, f: [root, sub])
    _git_table(monkeypatch, {
        (root, 'log'): 'c1 one\nc2 two',
        (root, 'status'): ' M a\n M b',
        (sub, 'status'): '?? x',
    })
    assert brief.session_diff(proj, None) == [
        f'▸ {os.path.basename(root)}', '  c1 one', '  c2 two',
        '  (2 uncommitted file(s))', '',
        '▸ api', '  (1 uncommitted file(s))', '']

    brief._diff_cache.clear()
    monkeypatch.setattr(connections, '_discover_repos', lambda r, f: [root])
    _git_table(monkeypatch, {(root, 'log'): 'c1 one\nc2 two'})
    assert brief.session_diff(proj, None) == [
        'commits:', '  c1 one', '  c2 two', '']
