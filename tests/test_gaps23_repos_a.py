"""T-1724: branches of claude_sessions/repos.py that no test pins yet.

Strict xfails (source defects, not fixture mistakes):
- repos.py:265  state(): a 'repos' section that is a non-empty list raises AttributeError.
- repos.py:268  state(): a non-numeric cached 'at' raises TypeError on the statusline read path.
- repos.py:310  summary(): a roots entry whose 'list' holds a non-string raises TypeError.

Everything is under tmp_path. git is replaced by an in-process fake; the fake that is
installed by default fails the test if git is ever reached. No subprocess, no network.
"""

import json
import os
import time

import pytest

from claude_sessions import config, proc, repos


@pytest.fixture
def home(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(cfg))

    def no_git(args, cwd, timeout=15):
        raise AssertionError('git must not run in this probe')

    monkeypatch.setattr(proc, 'git', no_git)
    return tmp_path


def _git_answers(monkeypatch, out):
    monkeypatch.setattr(proc, 'git', lambda args, cwd, timeout=15: out)


def _repo(path):
    os.makedirs(os.path.join(path, '.git'))
    with open(os.path.join(path, '.git', 'HEAD'), 'w', encoding='utf-8') as f:
        f.write('ref: refs/heads/main\n')
    return path


def _cache(obj):
    with open(repos._cache_file(), 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def _key(path):
    return os.path.normcase(os.path.abspath(path))


def test_fields_reads_crlf_output_and_ignores_a_malformed_ahead_behind_line(home, monkeypatch):
    out = ('# branch.oid 0123456789abcdef0123\r\n'
           '# branch.ab +1\r\n'
           '1 .M N... 100644 100644 100644 x y z\r\n'
           '? new.txt\r\n')
    _git_answers(monkeypatch, out)
    r = _repo(str(home / 'r'))
    assert repos._fields(r) == {'dirty': 2, 'ahead': 0, 'behind': 0, 'head': '01234567'}


def test_head_branch_reads_crlf_and_nested_names_and_a_detached_head_is_empty(home):
    r = _repo(str(home / 'r'))
    head = os.path.join(r, '.git', 'HEAD')
    with open(head, 'wb') as f:
        f.write(b'ref: refs/heads/feature/x\r\n')
    assert repos.head_branch(r) == 'feature/x'
    with open(head, 'wb') as f:
        f.write(b'0123456789abcdef0123456789abcdef01234567\n')
    assert repos.head_branch(r) == ''


@pytest.mark.xfail(strict=True, reason=(
    "repos.py:268 time.time() - hit['at'] raises TypeError when 'at' is not a number, so "
    "state(refresh=False), the statusline read that must never fail, crashes"))
def test_state_survives_a_cache_entry_with_a_garbled_timestamp(home):
    r = _repo(str(home / 'r'))
    _cache({'repos': {_key(r): {'dirty': 3, 'ahead': 0, 'behind': 0, 'head': '',
                                'at': 'yesterday', 'idx': 0}}})
    st = repos.state(r, refresh=False)
    assert st['stale'] is True
    assert st['branch'] == 'main'


@pytest.mark.xfail(strict=True, reason=(
    "repos.py:265 (cache.get('repos') or {}).get raises AttributeError when 'repos' is a "
    "non-empty list; a torn file is survivable (test_repos.py), a wrong shape should be too"))
def test_state_survives_a_repos_section_that_is_not_a_mapping(home):
    r = _repo(str(home / 'r'))
    _cache({'repos': ['not', 'a', 'mapping']})
    st = repos.state(r, refresh=False)
    assert st['stale'] is True
    assert st['branch'] == 'main'


def test_discovery_stops_at_the_directory_budget(home, monkeypatch):
    root = home / 'root'
    for name in ('a', 'b', 'c'):
        _repo(str(root / name))
    monkeypatch.setattr(repos, 'MAX_DIRS', 2)
    assert [os.path.basename(p) for p in repos.find_git_repos(str(root))] == ['a']


def test_subproject_discovery_honours_the_same_budget(home, monkeypatch):
    root = home / 'root'
    for name in ('a', 'b'):
        (root / name).mkdir(parents=True)
        (root / name / 'package.json').write_text('{}', encoding='utf-8')
    monkeypatch.setattr(repos, 'MAX_DIRS', 2)
    assert [os.path.basename(p) for p in repos.find_subprojects(str(root))] == ['a']


@pytest.mark.xfail(strict=True, reason=(
    "repos.py:310 takes the roots entry's 'list' without checking it; a non-string entry makes "
    "state() raise TypeError inside the parent-directory roll-up on the statusline path"))
def test_summary_survives_a_roots_list_holding_a_non_path(home):
    root = str(home / 'root')
    os.makedirs(root)
    _cache({'roots': {_key(root): {'at': time.time(), 'list': [None]}}})
    out = repos.summary(root)
    assert set(out) == {'repos', 'dirty', 'stale'}
