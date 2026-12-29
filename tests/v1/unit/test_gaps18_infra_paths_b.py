"""T-1589: branch gaps of archeus/infra/paths.py lines 136-260 (the run, runtime, repos and
isolation directories, verifier keys, the consumed marker, the call directory and the
plain-directory check).

Candidate branches, highest risk first (file: archeus/infra/paths.py):
 1. :201-209  verify_key_parts: canonical decimal attempt, bounded, ASCII only
 2. :247-251  _plain_dir refuses a symlink, a junction (reparse point) and a file
 3. :212-221  isolation_state routes verifier keys by prefix and refuses other keys
 4. :224-230  verify_consumed path shape and the refusals of verify_key_parts
 5. :239-244  call_dir requires a route_decision id and names the directory after it
 6. :153-166  repo_store and seed_staging refuse the wrong id kind and build their paths
 7. :136-179  run_dir, runtime_dir, repos_dir, stop_sentinel, processes_registry names
 8. :188-191, :233-236  isolation_dir and quarantine_log under run/isolation
 9. :254-260  fresh_call_dir checks ARCHEUS_HOME first, then run, then the calls dir
10. :136-138  run_dir joins with os.path.join and hard-codes no separator

Only the os.lstat seam is faked (for the reparse flag). ARCHEUS_HOME is the conftest
archeus_home fixture, which points at tmp_path, so the file is platform neutral.
"""

import os
import stat
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.infra import paths


def _entry(mode, attributes=0):
    return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)


# ── 1. verifier keys: one attempt, one key, bounded ──

@pytest.mark.parametrize('attempt, expected', [('0', 0), ('7', 7), ('999999', 999999)],
                         ids=['zero', 'seven', 'largest'])
def test_verify_key_parts_accepts_canonical_decimal_attempts(attempt, expected):
    vid = ids.new_id('verification')
    assert paths.verify_key_parts('%s%s.%s' % (paths.VERIFY_KEY, vid, attempt)) == (vid, expected)


@pytest.mark.parametrize('attempt', ['07', '1e3', '١', '²', '1000000', '-1', ' 7'],
                         ids=['leading-zero', 'exponent', 'arabic-digit', 'superscript',
                              'at-the-bound', 'minus', 'space'])
def test_verify_key_parts_refuses_everything_but_the_canonical_decimal(attempt):
    vid = ids.new_id('verification')
    with pytest.raises(ValueError, match='not a verifier key'):
        paths.verify_key_parts('%s%s.%s' % (paths.VERIFY_KEY, vid, attempt))


def test_verify_key_parts_refuses_a_non_string_key():
    with pytest.raises(ValueError, match='not a verifier key'):
        paths.verify_key_parts(7)


# ── 2. _plain_dir refuses a link, a junction and a file ──

def test_plain_dir_accepts_a_plain_directory(tmp_path, monkeypatch):
    real = tmp_path / 'plain'
    real.mkdir()
    monkeypatch.setattr(paths.os, 'lstat', lambda p: _entry(stat.S_IFDIR | 0o755))
    paths._plain_dir(str(real))


@pytest.mark.parametrize('mode, attributes', [
    (stat.S_IFDIR | 0o755, stat.FILE_ATTRIBUTE_REPARSE_POINT),
    (stat.S_IFLNK | 0o777, 0),
    (stat.S_IFREG | 0o644, 0),
], ids=['junction-flag-on-a-directory', 'symlink', 'file'])
def test_plain_dir_refuses_reparse_and_non_directory(tmp_path, monkeypatch, mode, attributes):
    real = tmp_path / 'looks-plain'
    real.mkdir()
    monkeypatch.setattr(paths.os, 'lstat', lambda p: _entry(mode, attributes))
    with pytest.raises(OSError, match='not a plain directory'):
        paths._plain_dir(str(real))


# ── 3. isolation_state routing ──

def test_isolation_state_routes_verify_keys_and_refuses_others(archeus_home):
    exe = ids.new_id('execution')
    vid = ids.new_id('verification')
    iso = os.path.join(str(archeus_home), 'run', 'isolation')
    assert paths.isolation_state(exe) == os.path.join(iso, '%s.json' % exe)
    assert paths.isolation_state('%s%s.4' % (paths.VERIFY_KEY, vid)) == \
        os.path.join(iso, 'verify', '%s.4.json' % vid)
    for bad in (vid, 'not-an-id', None, paths.VERIFY_KEY + 'x'):
        with pytest.raises(ValueError):
            paths.isolation_state(bad)


# ── 4. the consumed marker ──

def test_verify_consumed_path_shape(archeus_home):
    vid = ids.new_id('verification')
    iso = os.path.join(str(archeus_home), 'run', 'isolation', 'verify')
    assert paths.verify_consumed('%s%s.12' % (paths.VERIFY_KEY, vid)) == \
        os.path.join(iso, '%s.12.consumed' % vid)


@pytest.mark.parametrize('key', [
    '%s%s.07' % (paths.VERIFY_KEY, ids.new_id('verification')),
    ids.new_id('execution'), paths.VERIFY_KEY, 3],
    ids=['leading-zero', 'execution-id', 'prefix-only', 'number'])
def test_verify_consumed_refuses_what_verify_key_parts_refuses(key):
    with pytest.raises(ValueError, match='not a verifier key'):
        paths.verify_consumed(key)


# ── 5. the call directory ──

def test_call_dir_requires_route_decision_id(archeus_home):
    rd = ids.new_id('route_decision')
    assert paths.call_dir(rd) == os.path.join(str(archeus_home), 'run', 'calls', rd)
    with pytest.raises(ValueError, match='not a route decision id'):
        paths.call_dir(ids.new_id('execution'))


# ── 6. repo store and seed staging ──

def test_repo_store_and_seed_staging_paths(archeus_home):
    pid = ids.new_id('project')
    exe = ids.new_id('execution')
    repos = os.path.join(str(archeus_home), 'repos')
    assert paths.repo_store(pid) == os.path.join(repos, '%s.git' % pid)
    assert paths.seed_staging(exe) == os.path.join(repos, '.seed', exe)
    with pytest.raises(ValueError, match='not a project id'):
        paths.repo_store(exe)
    with pytest.raises(ValueError, match='not an execution id'):
        paths.seed_staging(pid)


# ── 7 and 8. the run tree names, exactly ──

def test_run_tree_names_are_exact(archeus_home):
    home = os.path.abspath(str(archeus_home))
    assert paths.run_dir() == os.path.join(home, 'run')
    assert paths.runtime_dir() == os.path.join(home, 'runtime')
    assert paths.repos_dir() == os.path.join(home, 'repos')
    assert paths.stop_sentinel() == os.path.join(home, 'run', 'STOP')
    assert paths.processes_registry() == os.path.join(home, 'run', 'processes.jsonl')


def test_isolation_dir_and_quarantine_log(archeus_home):
    run = os.path.join(str(archeus_home), 'run')
    assert paths.isolation_dir() == os.path.join(run, 'isolation')
    assert paths.quarantine_log() == os.path.join(run, 'isolation', 'quarantine.jsonl')


# ── 9. fresh_call_dir order ──

def test_fresh_call_dir_checks_home_first(archeus_home, monkeypatch):
    checked = []
    monkeypatch.setattr(paths, '_plain_dir', lambda p: checked.append(p))
    rd = ids.new_id('route_decision')
    leaf = paths.fresh_call_dir(rd)
    home = os.path.abspath(str(archeus_home))
    assert checked[0] == home
    assert checked[1] == os.path.join(home, 'run')
    assert checked[2] == os.path.join(home, 'run', 'calls')
    assert checked[-1] == leaf
    assert os.path.isdir(leaf)


# ── 10. run_dir joins, it does not concatenate ──

def test_run_dir_uses_os_path_join(archeus_home):
    assert paths.run_dir() == os.path.join(paths.archeus_home(), 'run')
