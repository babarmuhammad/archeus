"""Triage r55 rows built on the fyq377 branch: the seed reports a failed fsync as SeedError
(T-2297 F8), a staging refusal carries errno EEXIST at all three sites (T-2301 #7), a
today-tokens read does not let a RuntimeError pass as a skipped record and a cache hit
hands out a copy (T-2301 #9), a gen_metrics git timeout leaves the page alone (T-2298
F4), a corrupt repo-state cache is never overwritten (T-2302 F6), and the hook reaps a
stale request part and leaves no PreCompact tmp behind (T-2302 F7).

Seams: every path is a tmp_path folder or file; the OS calls that fail are monkeypatched
for one call each.
"""

import errno
import hashlib
import importlib.util
import os
import subprocess
import time

import pytest

from archeus.harnesses import hook
from archeus.node import seed
from archeus.node import staging
from claude_sessions import config as cfg
from claude_sessions import jsonstore
from claude_sessions import repos
from claude_sessions import sessions
from claude_sessions import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXEC_ID = 'exe_01ARZ3NDEKTSV4RRFFQ69G5FAV'


def _gen_metrics():
    spec = importlib.util.spec_from_file_location(
        'tool_fyq377_gen_metrics', os.path.join(ROOT, 'tools', 'gen_metrics.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# T-2297 F8: a failed fsync must surface as SeedError naming the file, not a raw OSError

def test_fsync_failure_during_copy_is_a_seed_error(tmp_path, monkeypatch):
    src = tmp_path / 'src.bin'
    src.write_bytes(b'payload')

    def full_disk(fd):
        raise OSError(errno.ENOSPC, 'No space left on device')

    monkeypatch.setattr(seed.os, 'fsync', full_disk)
    with pytest.raises(seed.SeedError, match='one.txt'):
        seed._copy(str(src), str(tmp_path / 'dst.bin'), 'one.txt')


# T-2301 #7: StageError carries errno EEXIST for every existing-name refusal in a stage

def _pinned_stage(src, dst):
    digest = hashlib.sha256(b'x').hexdigest()
    return staging._stage_pinned(str(src), str(dst), {'a.txt': digest},
                                 verify_tree=lambda root, pins: None)


@pytest.fixture
def stage_src(tmp_path, monkeypatch):
    src = tmp_path / 'runtime'
    src.mkdir()
    (src / 'a.txt').write_bytes(b'x')
    monkeypatch.setattr(staging, 'scan_grants', lambda grants: None)
    return src


def test_second_stage_into_the_same_destination_raises_eexist(tmp_path, stage_src):
    dst = tmp_path / 'stage'
    _pinned_stage(stage_src, dst)
    with pytest.raises(staging.StageError) as err:
        _pinned_stage(stage_src, dst)
    assert err.value.errno == errno.EEXIST


def test_existing_file_at_a_copy_site_raises_eexist(tmp_path, stage_src, monkeypatch):
    def taken(dst, chunks):
        raise FileExistsError(errno.EEXIST, 'File exists', dst)

    monkeypatch.setattr(staging, '_write', taken)
    with pytest.raises(staging.StageError) as err:
        _pinned_stage(stage_src, tmp_path / 'stage')
    assert err.value.errno == errno.EEXIST


def test_makedirs_refusal_at_a_copy_site_raises_eexist(tmp_path, stage_src, monkeypatch):
    def taken(path, exist_ok=False):
        raise FileExistsError(errno.EEXIST, 'File exists', path)

    monkeypatch.setattr(staging.os, 'makedirs', taken)
    with pytest.raises(staging.StageError) as err:
        _pinned_stage(stage_src, tmp_path / 'stage')
    assert err.value.errno == errno.EEXIST


# T-2301 #9: a cache hit is a copy, and a RuntimeError from a reader is not a skipped session

def _cached_session(tmp_path, monkeypatch):
    path = tmp_path / 's.jsonl'
    path.write_bytes(b'')
    st = os.stat(path)
    key = (st.st_mtime_ns, st.st_size, sessions._STATS_SCHEMA)
    cached = dict(sessions._EMPTY_STATS, count=1, title='t', usage_by_model={}, models=[])
    monkeypatch.setattr(stats, '_disk_cache', {str(path): {'key': list(key), 'stats': cached}})
    monkeypatch.setattr(sessions, '_info_cache', {})
    return str(path), cached


def test_cache_hit_returns_a_copy_not_the_stored_entry(tmp_path, monkeypatch):
    path, _ = _cached_session(tmp_path, monkeypatch)
    got = sessions._parse_session(path)
    got['count'] = 999
    assert stats._load_disk_cache()[path]['stats']['count'] == 1


def test_a_runtime_error_in_today_tokens_is_not_a_skipped_record(monkeypatch):
    now = time.time()
    rec = {'stats': {'last_ts': now, 'usage_by_model': {'m': {'in': 1, 'out': 1}}}}
    monkeypatch.setattr(stats, '_load_disk_cache', lambda: {'/p/a.jsonl': rec})

    def changed_under_us(u):
        raise RuntimeError('dictionary changed size during iteration')

    monkeypatch.setattr(stats, '_sum_usage', changed_under_us)
    with pytest.raises(RuntimeError):
        stats.today_tokens()


# T-2298 F4: a git timeout must stop the metrics page from being written with zero commits

def test_git_timeout_leaves_the_metrics_page_alone(tmp_path, monkeypatch):
    gm = _gen_metrics()

    def timing_out(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 60)

    page = tmp_path / 'dashboard.md'
    page.write_text('committed figures', encoding='utf-8')
    monkeypatch.setattr(gm.subprocess, 'run', timing_out)
    monkeypatch.setattr(gm, 'remote_facts', lambda: {})
    monkeypatch.setattr(gm, 'OUT', str(page))
    monkeypatch.setenv('GEN_METRICS_TESTS', 'defs')
    with pytest.raises(subprocess.TimeoutExpired):
        gm.main([])
    assert page.read_text(encoding='utf-8') == 'committed figures'


# T-2302 F6 (Q-25, fyq517): a corrupt repo-state cache is moved aside and rebuilt; the
# corrupt bytes stay in the .corrupt-<ts> sidecar

def test_corrupt_repo_cache_is_quarantined_then_rebuilt_by_a_save(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    os.makedirs(cfg.config_dir, exist_ok=True)
    corrupt = '{"repos": {"a": '
    with open(repos._cache_file(), 'w', encoding='utf-8') as f:
        f.write(corrupt)
    assert repos._load_cache() == {}
    repos._save_cache({'repos': {'b': {'at': time.time(), 'dirty': 0}}})
    with open(repos._cache_file(), encoding='utf-8') as f:
        assert '"b"' in f.read()
    sidecars = [p for p in os.listdir(cfg.config_dir) if '.corrupt-' in p]
    assert len(sidecars) == 1
    with open(os.path.join(cfg.config_dir, sidecars[0]), encoding='utf-8') as f:
        assert f.read() == corrupt


# T-2302 F7: a stale request part is reaped, and a PreCompact write that fails leaves no tmp

def test_stale_request_part_is_reaped_on_reserve(tmp_path):
    box = str(tmp_path / 'req')
    os.makedirs(box)
    stale = os.path.join(box, '2.req.part')
    with open(stale, 'w', encoding='utf-8') as f:
        f.write('{')
    old = time.time() - 3600
    os.utime(stale, (old, old))
    hook._reserve(box, {'kind': 'x'})
    assert not os.path.exists(stale)


def test_failed_precompact_write_leaves_no_tmp(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    box = home / 'run' / 'exec' / EXEC_ID / hook.REQUEST_DIR
    environ = {'ARCHEUS_HOME': str(home), 'ARCHEUS_EXECUTION_ID': EXEC_ID,
               'ARCHEUS_HOOK_TOKEN': 't'}

    def refused(src, dst):
        raise OSError(errno.EACCES, 'Access is denied')

    monkeypatch.setattr(hook.os, 'replace', refused)
    assert hook.run({'hook_event_name': 'PreCompact', 'trigger': 'auto'}, environ) == \
        ('continue', '')
    assert [n for n in os.listdir(box) if n.endswith('.tmp')] == []
