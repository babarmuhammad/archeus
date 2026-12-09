"""fyq1268 (triage fyq1261 N-1, N-2, N-6): the statusline must never walk the
tree, never wait on the cache file lock, and the rotation offer is one claim."""
import os
import time

import pytest

from claude_sessions import config as cfg
from claude_sessions import proc
from claude_sessions import quota
from claude_sessions import repos
from claude_sessions import statusline


def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    os.makedirs(str(tmp_path / 'cfg'), exist_ok=True)


def _repo(path):
    os.makedirs(os.path.join(path, '.git'))
    with open(os.path.join(path, '.git', 'index'), 'wb') as f:
        f.write(b'x')
    return path


def test_statusline_on_a_roots_miss_never_walks(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    parent = tmp_path / 'parent'
    for i in range(50):
        os.makedirs(str(parent / ('d%02d' % i)))
    calls = []
    monkeypatch.setattr(repos, 'find_git_repos', lambda root, max_depth=4: calls.append(root) or [])

    assert statusline._git_bits(str(parent)) == ('', '')
    assert calls == []


def test_save_cache_does_not_wait_on_a_busy_file_lock(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    parent = tmp_path / 'parent'
    _repo(str(parent / 'a'))
    cache = repos._cache_file()
    with proc.file_lock(cache + '.lock', wait=1.0):
        t0 = time.monotonic()
        out = repos.summary(str(parent))
        elapsed = time.monotonic() - t0

    assert elapsed < 1.0
    assert out['repos'] == 1
    assert not os.path.exists(cache)


def test_mark_offered_is_a_claim_for_one_caller(tmp_path, monkeypatch):
    monkeypatch.setattr(quota, '_offer_stamp', lambda sid: str(tmp_path / ('stamp-' + sid)))

    assert quota.mark_offered('s1') is True
    assert quota.mark_offered('s1') is False
    assert quota.mark_offered('s2') is True


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: default summary() walks on a roots miss; tests/test_repos.py, '
    'test_gaps19_repos_a.py, test_gaps23_repos_a.py and v1/unit/test_gaps27_cs_search_repos_a.py '
    'pin that. Recommend: once the GUI board warms the roots list, make the walk opt-in'))
def test_default_summary_does_not_walk_on_a_roots_miss(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    calls = []
    monkeypatch.setattr(repos, 'find_git_repos', lambda root, max_depth=4: calls.append(root) or [])
    repos.summary(str(tmp_path / 'p'))
    assert calls == []
