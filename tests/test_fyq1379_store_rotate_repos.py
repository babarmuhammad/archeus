"""fyq1379 (triage r67-1372 T-2692 F1/F2/F3, T-2690 F1/F2): jsonstore save fault
flags, the rotation exclusion of the active account, the repo cache busy lock.
OWNER pins are strict xfails; the pinned tests they clash with are not edited.
"""
import builtins
import errno
import json
import os

import pytest

from claude_sessions import config as cfg
from claude_sessions import events
from claude_sessions import jsonstore
from claude_sessions import proc
from claude_sessions import repos
from claude_sessions import rotate


@pytest.fixture
def fresh_flags(monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, '_os_error', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)


def _fault_reads_of(monkeypatch, path):
    """Make open() of *path* fail with a lock-style OS error; returns the real open."""
    real_open = builtins.open

    def deny(file, *a, **k):
        if os.fspath(file) == str(path):
            raise PermissionError(errno.EACCES, 'synthetic lock', str(path))
        return real_open(file, *a, **k)
    monkeypatch.setattr(builtins, 'open', deny)
    return real_open


def _transient_fault(monkeypatch, path):
    """A present file whose one read fails with an OS error: the flags are set."""
    path.write_text('{"attempts": [1]}', encoding='utf-8')
    real_open = _fault_reads_of(monkeypatch, path)
    assert jsonstore.load(str(path), {'attempts': []}) == {'attempts': []}
    monkeypatch.setattr(builtins, 'open', real_open)


def test_save_refuses_a_present_file_whose_stat_fails_with_another_os_error(
        monkeypatch, tmp_path, fresh_flags):
    p = tmp_path / 'state.json'
    _transient_fault(monkeypatch, p)
    real_lstat = os.lstat

    def broken_lstat(path, *a, **k):
        if os.fspath(path) == str(p):
            raise OSError(errno.EIO, 'synthetic stat fault', str(p))
        return real_lstat(path, *a, **k)
    monkeypatch.setattr(os, 'lstat', broken_lstat)
    assert jsonstore.save(str(p), {'attempts': [4]}) is False
    monkeypatch.setattr(os, 'lstat', real_lstat)
    assert json.loads(p.read_text(encoding='utf-8')) == {'attempts': [1]}
    assert os.path.abspath(str(p)) in jsonstore.unreadable


def test_a_refused_save_is_reported_as_an_event(monkeypatch, tmp_path, fresh_flags):
    p = tmp_path / 'state.json'
    _transient_fault(monkeypatch, p)
    seen = []
    monkeypatch.setattr(events, 'record', lambda src, msg, **k: seen.append(src) or True)
    assert jsonstore.save(str(p), {'attempts': [4]}) is False
    assert seen == ['jsonstore']


def test_a_later_good_read_reopens_a_save_refused_after_a_transient_fault(
        monkeypatch, tmp_path, fresh_flags):
    p = tmp_path / 'state.json'
    _transient_fault(monkeypatch, p)
    assert jsonstore.save(str(p), {'attempts': [4]}) is False
    assert jsonstore.load(str(p), {'attempts': []}) == {'attempts': [1]}
    assert jsonstore.save(str(p), {'attempts': [1, 4]}) is True
    assert json.loads(p.read_text(encoding='utf-8')) == {'attempts': [1, 4]}


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: load() success clears a refusal for every reader, so a writer that built '
    'on the default after its own failed read can overwrite the file; see triage-fyq1379.md'))
def test_a_reader_good_read_does_not_reopen_a_writer_built_on_the_default(
        monkeypatch, tmp_path, fresh_flags):
    p = tmp_path / 'state.json'
    p.write_text('{"attempts": [1, 2, 3]}', encoding='utf-8')
    real_open = _fault_reads_of(monkeypatch, p)
    writer = jsonstore.load(str(p), {'attempts': []})
    monkeypatch.setattr(builtins, 'open', real_open)
    assert writer == {'attempts': []}
    assert jsonstore.load(str(p)) == {'attempts': [1, 2, 3]}
    assert jsonstore.save(str(p), {'attempts': [4]}) is False
    assert json.loads(p.read_text(encoding='utf-8')) == {'attempts': [1, 2, 3]}


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: test_rotate_live.py:324 pins next_account(exclude=owner) == the live account; '
    'the statusline row and offer can then fork into the active account; see triage-fyq1379.md'))
def test_next_account_never_names_the_active_account(monkeypatch, tmp_path):
    owner, active, spare = (str(tmp_path / n) for n in ('owner', 'active', 'spare'))
    accounts = [('owner', owner, 0), ('active', active, 5), ('spare', spare, 50)]

    def headroom_minus(exclude=None):
        return [a for a in accounts if not exclude or rotate._norm(a[1]) != rotate._norm(exclude)]
    monkeypatch.setattr(cfg, 'config_dir', active)
    monkeypatch.setattr(rotate, 'candidates', headroom_minus)
    assert rotate.next_account(exclude=owner) == spare


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: fyq1330 pins stale=True when the cache save is skipped by a busy lock; '
    'see triage-fyq1379.md'))
def test_a_busy_cache_lock_does_not_mark_a_freshly_measured_row_stale(monkeypatch, tmp_path):
    cfg_dir = str(tmp_path / 'cfg')
    os.makedirs(cfg_dir)
    monkeypatch.setattr(cfg, 'config_dir', cfg_dir)
    monkeypatch.setattr(repos, '_fields',
                        lambda repo: {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': 'abc'})
    monkeypatch.setattr(repos, 'head_branch', lambda repo: 'main')
    repo = str(tmp_path / 'r')
    os.makedirs(repo)
    with proc.file_lock(repos._cache_file() + '.lock', wait=1.0):
        out = repos.state(repo)
    assert out['stale'] is False
