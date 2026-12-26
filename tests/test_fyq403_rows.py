import json
import os
import threading
import time

import pytest

from claude_sessions import config as _c
from claude_sessions import jsonstore
from claude_sessions import repos
from claude_sessions import worktrees as w

BRANCH = 'feature/x'
MERGE = ['merge', '--no-ff', '--no-edit', '--', BRANCH]
ABORT = ['merge', '--abort']
REV = ['rev-parse', '--verify', '--quiet', BRANCH + '^{commit}']
WEEK = 604800


def _repo(tmp_path):
    (tmp_path / '.git').mkdir()
    return str(tmp_path)


def _conflict(cwd):
    with open(os.path.join(cwd, '.git', 'MERGE_HEAD'), 'w', encoding='utf-8') as f:
        f.write('b' * 40 + '\n')


def _git_table(monkeypatch, answers, on_merge=None):
    calls = []

    def run(args, cwd, **kwargs):
        args = list(args)
        calls.append(args)
        if args == MERGE and on_merge:
            on_merge(cwd)
        for argv, value in answers:
            if args == argv:
                return value
        raise AssertionError(f'unexpected _git call: {args!r}')

    monkeypatch.setattr(w, '_git', run)
    return calls


def test_failed_merge_that_started_a_merge_is_rolled_back(monkeypatch, tmp_path):
    cwd = _repo(tmp_path)
    calls = _git_table(monkeypatch, [(MERGE, None), (REV, 'b' * 40), (ABORT, '')], on_merge=_conflict)
    ok, message = w.merge_into_main(cwd, BRANCH)
    assert ok is False
    assert calls == [MERGE, REV, ABORT]
    assert 'rolled back' in message


def test_failed_merge_during_a_merge_already_in_progress_is_not_aborted(monkeypatch, tmp_path):
    cwd = _repo(tmp_path)
    _conflict(cwd)
    calls = _git_table(monkeypatch, [(MERGE, None)])
    ok, _ = w.merge_into_main(cwd, BRANCH)
    assert ok is False
    assert calls == [MERGE]


def test_failed_merge_without_a_git_dir_makes_no_abort_call(monkeypatch, tmp_path):
    calls = _git_table(monkeypatch, [(MERGE, None)])
    ok, message = w.merge_into_main(str(tmp_path), BRANCH)
    assert ok is False and 'failed' in message
    assert calls == [MERGE]


def test_rollback_that_also_fails_reports_a_tree_still_mid_merge(monkeypatch, tmp_path):
    cwd = _repo(tmp_path)
    calls = _git_table(monkeypatch, [(MERGE, None), (REV, 'b' * 40), (ABORT, None)], on_merge=_conflict)
    ok, message = w.merge_into_main(cwd, BRANCH)
    assert ok is False
    assert calls == [MERGE, REV, ABORT]
    assert 'mid-merge' in message and 'git merge --abort' in message


def test_successful_merge_makes_one_call(monkeypatch, tmp_path):
    calls = _git_table(monkeypatch, [(MERGE, ' merged ')])
    assert w.merge_into_main(_repo(tmp_path), BRANCH) == (True, 'merged')
    assert calls == [MERGE]


@pytest.fixture
def cache(tmp_path, monkeypatch):
    path = tmp_path / 'repostate.json'
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / 'cfg'))
    monkeypatch.setattr(repos, '_cache_file', lambda: str(path))
    yield path
    jsonstore.unreadable.discard(os.path.abspath(str(path)))


def _entry(at=None):
    return {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': 'abc1234',
            'at': time.time() if at is None else at, 'idx': 0}


def _saved(path):
    return json.loads(path.read_text(encoding='utf-8'))


def test_stale_snapshot_save_keeps_the_key_another_writer_added(cache):
    first = repos._load_cache()
    second = repos._load_cache()
    first.setdefault('repos', {})['one'] = _entry()
    repos._save_cache(first)
    second.setdefault('repos', {})['two'] = _entry()
    repos._save_cache(second)
    assert set(_saved(cache)['repos']) == {'one', 'two'}


def test_stale_snapshot_save_keeps_the_newer_entry_for_the_same_key(cache):
    repos._save_cache({'repos': {'k': _entry(at=time.time())}})
    repos._save_cache({'repos': {'k': _entry(at=time.time() - 100)}})
    assert _saved(cache)['repos']['k']['at'] > time.time() - 50


def test_merge_still_prunes_entries_older_than_the_week(cache):
    cache.write_text(json.dumps({'repos': {'old': _entry(at=time.time() - WEEK - 10)}}),
                     encoding='utf-8')
    repos._save_cache({'repos': {'new': _entry()}})
    assert set(_saved(cache)['repos']) == {'new'}


def test_concurrent_saves_from_board_workers_keep_every_key(cache, monkeypatch):
    real_load = repos._load_cache

    def slow_load():
        c = real_load()
        time.sleep(0.05)
        return c

    monkeypatch.setattr(repos, '_load_cache', slow_load)
    n = 4
    gate = threading.Barrier(n)

    def worker(i):
        snap = {'repos': {f'repo-{i}': _entry()}}
        gate.wait(timeout=5)
        repos._save_cache(snap)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert set(_saved(cache)['repos']) == {f'repo-{i}' for i in range(n)}
