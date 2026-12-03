"""fyq515 rows: corrupt manifest kept as a sidecar, size+mtime token above the hash cap,
worktree remove run from the main tree, unreachable repo shown as unavailable,
merge timeout told apart from conflict, board fan-out bounded by a deadline."""

import glob
import os
import sys
import time

import pytest

from claude_sessions import connections, proc, repos, workspace, worktrees as w


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def _live():
    return {
        'repo': {'head_sha': '', 'head_short': '', 'branch': ''},
        'file_hashes': {}, 'claude_md_files': [],
        'sessions': {'analyzed_count': 0, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [], 'mcp_ready': False, 'claim_conflicts': None,
    }


def _manifest_path(root):
    return os.path.join(str(root), workspace.MANIFEST_DIR, workspace.MANIFEST_NAME)


def test_corrupt_manifest_bytes_kept_as_sidecar_before_rewrite(isolated_home, monkeypatch):
    tmp_path = isolated_home
    monkeypatch.setattr(workspace, '_gather_live', lambda project, folder: _live())
    p = _manifest_path(tmp_path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(b'{not json')
    assert workspace.update_manifest(str(tmp_path), None, 'scaffold') is not None
    kept = glob.glob(p + '.corrupt-*')
    assert len(kept) == 1
    assert open(kept[0], 'rb').read() == b'{not json'


def test_hash_above_cap_is_size_mtime_token_not_full_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(workspace, '_HASH_CAP_BYTES', 10)
    p = tmp_path / 'big.bin'
    p.write_bytes(b'x' * 100)
    token = workspace._sha256_file(str(p))
    assert token.startswith('size-mtime:100:')
    p.write_bytes(b'y' * 200)
    assert workspace._sha256_file(str(p)) != token


def test_remove_runs_git_from_main_tree_beside_its_repo(monkeypatch, tmp_path):
    main = str(tmp_path / 'repo')
    wt = str(tmp_path / 'wt')
    calls = []
    monkeypatch.setattr(w, 'dirty', lambda p: (0, 0))
    monkeypatch.setattr(w, 'list_worktrees', lambda p: [
        {'path': main, 'main': True}, {'path': wt, 'main': False}])
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kw: calls.append((args, cwd)) or '')
    assert w.remove(wt) == (True, 'Removed wt')
    assert calls == [(['worktree', 'remove', wt], main)]


def test_board_unreachable_repo_is_unavailable_entry(isolated_home, monkeypatch, tmp_path):
    repo = str(tmp_path / 'repo')
    monkeypatch.setattr(repos, 'remember', lambda d: None)
    monkeypatch.setattr(w, '_git', lambda args, cwd, **kw: None)
    assert w.board(repo, by_cwd={})['repo'] == 'unavailable'
    monkeypatch.setattr(connections, '_discover_repos', lambda root, folder: [repo])
    monkeypatch.setattr(w, '_sessions_by_cwd', lambda root, folder: {})
    out = w.project_board(str(tmp_path))
    entry = [e for e in out['repos'] if e['path'] == repo]
    assert entry and entry[0]['unavailable'] is True


def test_merge_timeout_is_not_reported_as_conflict(monkeypatch, tmp_path):
    real_run = proc.run

    def fake_run(args, **kw):
        if 'merge' in args:
            args = [sys.executable, '-c', 'import time; time.sleep(30)']
            kw['timeout'] = 1
        return real_run(args, **kw)

    monkeypatch.setattr(proc, 'run', fake_run)
    ok, message = w.merge_into_main(str(tmp_path), 'feature')
    assert ok is False
    assert 'timed out' in message
    assert 'conflicts' not in message


def test_merge_timeout_without_merge_head_is_unconfirmed_not_nothing_merged(monkeypatch, tmp_path):
    # a merge can commit before a slow post-merge hook outlives the timeout, and then MERGE_HEAD
    # is already gone: the timeout must not claim that nothing was merged
    monkeypatch.setattr(w, '_git', lambda args, cwd, timeout=None: None)
    monkeypatch.setattr(proc, 'timed_out', lambda: True)
    ok, message = w.merge_into_main(str(tmp_path), 'feature')
    assert ok is False
    assert 'nothing was merged' not in message
    assert 'unconfirmed' in message


def test_merge_nonzero_exit_still_reports_conflict(monkeypatch, tmp_path):
    real_run = proc.run

    def fake_run(args, **kw):
        if 'merge' in args:
            args = [sys.executable, '-c', 'import sys; sys.exit(1)']
        return real_run(args, **kw)

    monkeypatch.setattr(proc, 'run', fake_run)
    ok, message = w.merge_into_main(str(tmp_path), 'feature')
    assert ok is False
    assert 'conflicts' in message


def test_board_fan_out_stops_at_deadline_and_flags_partial(isolated_home, monkeypatch, tmp_path):
    slow, fast = str(tmp_path / 'slow'), str(tmp_path / 'fast')
    monkeypatch.setattr(repos, 'remember', lambda d: None)
    monkeypatch.setattr(w, 'BOARD_DEADLINE_S', 0.5)
    monkeypatch.setattr(connections, '_discover_repos', lambda root, folder: [slow, fast])
    monkeypatch.setattr(w, '_sessions_by_cwd', lambda root, folder: {})

    def fake_board(path, folder=None, by_cwd=None):
        if path == slow:
            time.sleep(5)
        return {'worktrees': [{'path': path, 'main': True, 'branch': 'main', 'head': 'abc',
                               'dirty': 0, 'ahead': 0, 'behind': 0, 'session': None}],
                'repo': True, 'overlaps': []}

    monkeypatch.setattr(w, 'board', fake_board)
    started = time.monotonic()
    out = w.project_board(str(tmp_path))
    assert time.monotonic() - started < 3
    assert out['partial'] is True
    assert [e['path'] for e in out['repos']] == [fast]
