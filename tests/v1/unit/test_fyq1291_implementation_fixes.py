"""Red/green pins for the five Qwen implementation patches (card fyq1291, P24).

T-3304 health.settings_hygiene: oversized or symlinked settings files are not read.
T-3305 gateway.iter_sse: every upstream read is size-limited.
T-3306 memory.clear_scan_lock: a lock held by a live pid, or by this process
       without a local claim, is not removed.
T-3307 stats.save_disk_cache: an insert during the write keeps the dirty flag.
T-3308 worktrees.project_board: one repo whose poll raises does not fail the board.

All files are under tmp_path; git, threads and sockets are not used.
"""

import io
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))

from claude_sessions import gateway, health, memory, repos, stats, worktrees  # noqa: E402
from claude_sessions import connections  # noqa: E402

SECRET = 'SYNTHhunter2'


# ── T-3304 health ────────────────────────────────────────────

def _settings(text):
    return json.dumps({'permissions': {'allow': [text]}}, indent=2)


def test_t3304_oversized_settings_file_is_not_read(tmp_path, monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')
    monkeypatch.setattr(health, 'MAX_SETTINGS_BYTES', 4096, raising=False)
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    big = _settings('Bash(PGPASSWORD=%s psql)' % SECRET) + ' ' * 6000
    (proj / '.claude' / 'settings.json').write_text(big, encoding='utf-8')
    found = health.settings_hygiene(str(proj))
    assert found == [], found


def test_t3304_symlinked_settings_file_is_not_read(tmp_path, monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')
    outside = tmp_path / 'outside.json'
    outside.write_text(_settings('Bash(PGPASSWORD=%s psql)' % SECRET), encoding='utf-8')
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    try:
        os.symlink(str(outside), str(proj / '.claude' / 'settings.json'))
    except (OSError, NotImplementedError):
        pytest.skip('host does not allow symlinks')
    found = health.settings_hygiene(str(proj))
    assert found == [], found
    assert SECRET not in json.dumps(found)


def test_t3304_ordinary_settings_file_is_still_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda *a, **k: '')
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    (proj / '.claude' / 'settings.json').write_text(
        _settings('Bash(PGPASSWORD=%s psql)' % SECRET), encoding='utf-8')
    found = health.settings_hygiene(str(proj))
    rows = [f for f in found if f['line']]
    assert len(rows) == 1 and '[redacted]' in rows[0]['sample'], found
    assert SECRET not in json.dumps(found)


# ── T-3305 gateway ───────────────────────────────────────────

class _RecordingFP:
    """readline(n) records n; plain iteration bypasses the recorder (today's shape)."""

    def __init__(self, data):
        self._buf = io.BytesIO(data)
        self.sizes = []

    def readline(self, n=-1):
        self.sizes.append(n)
        return self._buf.readline(n)

    def __iter__(self):
        return iter(self._buf)


def test_t3305_iter_sse_reads_with_a_size_limit(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64, raising=False)
    fp = _RecordingFP(b'data: {"a": 1}\n' + b'data: ' + b'x' * 4000 + b'\n'
                      + b'data: {"b": 2}\n' + b'data: [DONE]\n')
    # fyq1376: the oversized data line is a lost frame, so [DONE] after it raises instead of closing the reply
    got = []
    with pytest.raises(ConnectionError, match='lost a frame'):
        got.extend(gateway.iter_sse(fp))
    assert got == [{'a': 1}, {'b': 2}]
    assert fp.sizes, 'iter_sse iterated the upstream with no size limit'
    assert all(n <= 65 for n in fp.sizes), fp.sizes


def test_t3305_stream_contract_still_holds():
    # fyq1543: an unparseable data frame is a lost frame now, so the contract is pinned
    # with comments only; the nonsense case is tests/test_gateway.py's raise test
    body = io.BytesIO(b'data: {"a":1}\n\n: comment\n\n'
                      b'data: {"a":2}\n\ndata: [DONE]\n\ndata: {"a":3}\n\n')
    assert list(gateway.iter_sse(body)) == [{'a': 1}, {'a': 2}]


# ── T-3306 memory ────────────────────────────────────────────

@pytest.fixture
def lock_state(monkeypatch):
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_owner', {})
    monkeypatch.setattr(memory, '_scan_lock_root', None)


def _lock_file(proj, pid):
    p = memory._scan_lock_path(str(proj))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump({'pid': pid, 'started': memory._iso(), 'updated': time.time(),
                   'progress': 'memory 1/2'}, f)
    return p


def test_t3306_live_foreign_pid_lock_is_kept(tmp_path, lock_state, monkeypatch):
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)
    p = _lock_file(tmp_path, 987654)
    memory.clear_scan_lock(str(tmp_path))
    assert os.path.isfile(p), "a live worker's claim was removed by a non-owner"


def test_t3306_own_pid_lock_not_acquired_here_is_kept(tmp_path, lock_state):
    # a second thread (or a spawner) in this process must not delete a claim it never won
    p = _lock_file(tmp_path, os.getpid())
    memory.clear_scan_lock(str(tmp_path))
    assert os.path.isfile(p)


def test_t3306_dead_pid_lock_is_removed(tmp_path, lock_state, monkeypatch):
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: False)
    p = _lock_file(tmp_path, 987654)
    memory.clear_scan_lock(str(tmp_path))
    assert not os.path.isfile(p)


def test_t3306_own_acquired_lock_is_removed(tmp_path, lock_state):
    assert memory.acquire_scan_lock(str(tmp_path)) is True
    p = memory._scan_lock_path(str(tmp_path))
    memory.clear_scan_lock(str(tmp_path))
    assert not os.path.isfile(p)


# ── T-3307 stats ─────────────────────────────────────────────

def test_t3307_insert_during_write_keeps_dirty_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(stats, 'cache_file', str(tmp_path / 'cache.json'))
    old = tmp_path / 'old.jsonl'
    new = tmp_path / 'new.jsonl'
    old.write_text('{}\n', encoding='utf-8')
    new.write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(stats, '_disk_cache', {str(old): {'key': [0, 0], 'stats': {}}})
    monkeypatch.setattr(stats, '_cache_dirty', True)

    def write_json_atomic(path, obj, *a, **k):
        # what sessions._disk_cache_store does on another thread during the write
        stats._disk_cache[str(new)] = {'key': [0, 0], 'stats': {}}
        stats._cache_dirty = True
        return True

    monkeypatch.setattr(stats._c, 'write_json_atomic', write_json_atomic)
    stats.save_disk_cache()
    assert stats._cache_dirty is True, 'an insert made during the write was cleared'


def test_t3307_failed_write_stays_dirty(tmp_path, monkeypatch):
    monkeypatch.setattr(stats, 'cache_file', str(tmp_path / 'cache.json'))
    monkeypatch.setattr(stats, '_disk_cache', {'/nonexistent/a.jsonl': {'key': [0, 0], 'stats': {}}})
    monkeypatch.setattr(stats, '_cache_dirty', True)
    monkeypatch.setattr(stats._c, 'write_json_atomic', lambda *a, **k: False)
    stats.save_disk_cache()
    assert stats._cache_dirty is True


# ── T-3308 worktrees ─────────────────────────────────────────

def test_t3308_one_raising_repo_does_not_fail_the_board(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    monkeypatch.setattr(connections, '_discover_repos', lambda root, proj_folder=None: [a, b])
    monkeypatch.setattr(repos, 'classify', lambda path: 'repo')
    monkeypatch.setattr(repos, 'remember', lambda entries: None)
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', lambda *a, **k: {})

    def board(path, proj_folder=None, by_cwd=None):
        if path == a:
            raise RuntimeError('git died')
        return {'worktrees': [{'path': b, 'name': 'b', 'branch': 'main', 'head': 'abc',
                               'main': True, 'dirty': 0, 'ahead': 0, 'behind': 0,
                               'session': None}], 'repo': True}

    monkeypatch.setattr(worktrees, 'board', board)
    out = worktrees.project_board(str(tmp_path))
    assert [e['path'] for e in out['repos']] == [b]
    assert out['partial'] is True
