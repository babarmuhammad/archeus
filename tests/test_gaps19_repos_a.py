"""T-1610 — claude_sessions/repos.py cache file, freshness rules and summary
roll-up (lines 200-319: _cache_file, _load_cache, _save_cache, _index_stamp,
_fields, state, remember, summary).

The cache lives under tmp_path (config.config_dir is redirected), repos are
hand-written .git directories, and git is replaced by fakes. Nothing reads
~/.claude, no real git runs and no subprocess is started.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import config as cfg
from claude_sessions import repos

DAY = 86400


def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    os.makedirs(str(tmp_path / 'cfg'), exist_ok=True)


def _repo(path, index=b'idx'):
    os.makedirs(os.path.join(path, '.git'), exist_ok=True)
    with open(os.path.join(path, '.git', 'HEAD'), 'w', encoding='utf-8') as f:
        f.write('ref: refs/heads/main\n')
    with open(os.path.join(path, '.git', 'index'), 'wb') as f:
        f.write(index)
    return path


def _read_cache():
    with open(repos._cache_file(), encoding='utf-8') as f:
        return json.load(f)


def _write_cache(data):
    os.makedirs(os.path.dirname(repos._cache_file()), exist_ok=True)
    with open(repos._cache_file(), 'w', encoding='utf-8') as f:
        json.dump(data, f)


def _no_git(monkeypatch):
    def boom(*a, **k):
        raise AssertionError('git must not run here')
    monkeypatch.setattr(repos, '_fields', boom)


def _fake_fields(monkeypatch, value=None, calls=None):
    def fake(repo):
        if calls is not None:
            calls.append(repo)
        return value
    monkeypatch.setattr(repos, '_fields', fake)


GOOD = {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': 'abc12345'}


# ── roots map: pruned like repos ─────────────────────────

def test_repos_entries_are_pruned_after_a_week(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    old = time.time() - 8 * DAY
    _write_cache({'repos': {'/old': dict(GOOD, at=old, idx=0)}})
    repos.remember({})
    assert '/old' not in _read_cache()['repos']


def test_roots_entries_are_pruned_after_a_week(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    root = str(tmp_path / 'parent')
    os.makedirs(root)
    repos.summary(root)
    cache = _read_cache()
    key = os.path.normcase(os.path.abspath(root))
    cache['roots'][key]['at'] = time.time() - 8 * DAY
    _write_cache(cache)
    repos.remember({})
    assert key not in (_read_cache().get('roots') or {})


# ── freshness and refresh rules ───────────────────────────────

def test_max_age_zero_forces_refetch(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    r = _repo(str(tmp_path / 'r'))
    calls = []
    _fake_fields(monkeypatch, GOOD, calls)
    repos.state(r, max_age=0, refresh=True)
    repos.state(r, max_age=0, refresh=True)
    assert len(calls) == 2


def test_index_mismatch_forces_refetch(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    r = _repo(str(tmp_path / 'r'))
    calls = []
    _fake_fields(monkeypatch, GOOD, calls)
    repos.state(r, refresh=True)
    index = os.path.join(r, '.git', 'index')
    with open(index, 'wb') as f:
        f.write(b'changed index, different size')
    # NTFS stamps mtime on the system tick (~15 ms): a rewrite in the same tick
    # keeps the old st_mtime_ns, so the index looks unchanged. Set it explicitly.
    t = os.stat(index).st_mtime_ns + 2 * 10**9
    os.utime(index, ns=(t, t))
    repos.state(r, refresh=True)
    assert len(calls) == 2


def test_failed_refresh_keeps_old_values_marked_stale(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    r = _repo(str(tmp_path / 'r'))
    repos.remember({r: dict(GOOD, dirty=3)})
    before = open(repos._cache_file(), 'rb').read()
    _fake_fields(monkeypatch, None)
    st = repos.state(r, max_age=0, refresh=True)
    assert st['dirty'] == 3 and st['stale'] is True
    assert open(repos._cache_file(), 'rb').read() == before


def test_no_cache_is_zero_and_stale(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    r = _repo(str(tmp_path / 'r'))
    _no_git(monkeypatch)
    st = repos.state(r, refresh=False)
    assert st == {'branch': 'main', 'dirty': 0, 'ahead': 0, 'behind': 0,
                  'head': '', 'stale': True}


# ── remember ──────────────────────────────────────────────────

def test_remember_key_is_normcased_absolute(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    _no_git(monkeypatch)
    monkeypatch.chdir(tmp_path)
    before = time.time()
    repos.remember({'repo': dict(GOOD, dirty=1)})
    key = os.path.normcase(os.path.abspath(str(tmp_path / 'repo')))
    entry = _read_cache()['repos'][key]
    assert entry['dirty'] == 1 and entry['head'] == 'abc12345'
    assert entry['at'] >= before


# ── summary roll-up and its list TTL ──────────────────────────

def test_summary_list_reuse_within_ttl(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    _no_git(monkeypatch)
    parent = tmp_path / 'parent'
    _repo(str(parent / 'a'))
    assert repos.summary(str(parent))['repos'] == 1
    _repo(str(parent / 'b'))
    assert repos.summary(str(parent))['repos'] == 1

    cache = _read_cache()
    key = os.path.normcase(os.path.abspath(str(parent)))
    cache['roots'][key]['at'] = time.time() - repos.LIST_TTL - 1
    _write_cache(cache)
    assert repos.summary(str(parent))['repos'] == 2


# ── index stamp and _fields parsing ───────────────────────────

def test_missing_index_stamp_is_zero(tmp_path):
    r = str(tmp_path / 'noindex')
    os.makedirs(os.path.join(r, '.git'))
    assert repos._index_stamp(r) == 0


def test_non_dict_cache_is_replaced_on_next_save(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    _no_git(monkeypatch)
    _write_cache([1, 2, 3])
    repos.remember({str(tmp_path / 'r'): dict(GOOD)})
    cache = _read_cache()
    assert isinstance(cache, dict) and len(cache['repos']) == 1


def test_fields_ahead_behind_and_dirty(monkeypatch, tmp_path):
    out = ('# branch.oid 0123456789abcdef0123\n'
           '# branch.head main\n'
           '# branch.ab +2 -3\n'
           '1 .M N... 100644 100644 100644 aaa bbb file.txt\n'
           '? untracked.txt\n')
    monkeypatch.setattr(repos, '_git', lambda *a, **k: out)
    d = repos._fields(str(tmp_path))
    assert d == {'dirty': 2, 'ahead': 2, 'behind': 3, 'head': '01234567'}


def test_fields_without_upstream_is_zero_ahead_behind(monkeypatch, tmp_path):
    out = '# branch.oid 0123456789abcdef\n# branch.head main\n'
    monkeypatch.setattr(repos, '_git', lambda *a, **k: out)
    d = repos._fields(str(tmp_path))
    assert (d['ahead'], d['behind'], d['dirty']) == (0, 0, 0)
