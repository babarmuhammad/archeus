import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox
from claude_sessions import agents, automode as a, brief, proc, store


# ── T-9052 #5: automode denial log rotation ──

def _big_log(path, lines=30):
    path.write_text(''.join(json.dumps({'n': i, 'pad': 'x' * 60}) + '\n'
                            for i in range(lines)), encoding='utf-8')


def test_rotate_leaves_a_foreign_tmp_file_alone(monkeypatch, tmp_path):
    monkeypatch.setattr(a, '_MAX_BYTES', 1024)
    monkeypatch.setattr(a, '_KEEP_BYTES', 512)
    log = tmp_path / 'denied.jsonl'
    _big_log(log)
    (tmp_path / 'denied.jsonl.tmp').write_text('SENTINEL', encoding='utf-8')
    a._rotate(str(log))
    assert (tmp_path / 'denied.jsonl.tmp').read_text(encoding='utf-8') == 'SENTINEL'
    assert log.stat().st_size <= 512 + 80


def test_rotate_removes_its_own_temp_when_replace_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(a, '_MAX_BYTES', 1024)
    monkeypatch.setattr(a, '_KEEP_BYTES', 512)
    log = tmp_path / 'denied.jsonl'
    _big_log(log)
    before = log.read_bytes()

    def refuse(src, dst):
        raise OSError('replace refused')
    monkeypatch.setattr(os, 'replace', refuse)
    a._rotate(str(log))
    assert sorted(os.listdir(tmp_path)) == ['denied.jsonl']
    assert log.read_bytes() == before


def test_append_during_rotation_is_not_lost(monkeypatch, tmp_path):
    monkeypatch.setattr(a, '_MAX_BYTES', 1024)
    monkeypatch.setattr(a, '_KEEP_BYTES', 512)
    monkeypatch.setattr(store, 'workdir', lambda _p: str(tmp_path))
    log = tmp_path / 'denied.jsonl'
    _big_log(log)

    late = threading.Thread(target=a.record,
                            args=(str(tmp_path), 'Bash', 'MARKER-LATE', 'r'))
    real_replace = os.replace
    armed = [True]

    def replace_with_a_concurrent_append(src, dst):
        if armed[0]:
            armed[0] = False
            late.start()
            late.join(0.3)
        return real_replace(src, dst)
    monkeypatch.setattr(os, 'replace', replace_with_a_concurrent_append)

    assert a.record(str(tmp_path), 'Bash', 'MARKER-FIRST', 'r') is True
    late.join(5)
    assert not late.is_alive()
    assert 'MARKER-LATE' in log.read_text(encoding='utf-8')


# ── T-9052 #10: automode timeout and proc.run timeout branch ──

class _Pipe:
    closed = False

    def close(self):
        self.closed = True


class _Child:
    def __init__(self, *_a, **_kw):
        self.pid = 4242
        self.returncode = None
        self.stdin = None
        self.stdout = _Pipe()
        self.stderr = _Pipe()
        self.gate = threading.Event()
        self.polls = 0
        self.waits = []

    def communicate(self, stdin=None):
        self.gate.wait(30)
        return '', ''

    def poll(self):
        self.polls += 1
        return None

    def wait(self, timeout=None):
        self.waits.append(timeout)
        return 0


def test_proc_run_timeout_waits_briefly_instead_of_polling(monkeypatch):
    children = []

    def make(*args, **kw):
        c = _Child()
        children.append(c)
        return c
    monkeypatch.setattr(proc.subprocess, 'Popen', make)
    monkeypatch.setattr(proc, 'kill_group', lambda p, sig=15: None)
    started = time.monotonic()
    try:
        assert proc.run([sys.executable, '-c', 'pass'], timeout=0.2) is None
    finally:
        children[0].gate.set()
    assert time.monotonic() - started < 10
    c = children[0]
    assert c.polls == 0
    assert c.waits and c.waits[0] is not None
    deadline = time.monotonic() + 2
    while not c.stdout.closed and time.monotonic() < deadline:
        time.sleep(0.01)
    assert c.stdout.closed and c.stderr.closed


def test_auto_mode_timeout_is_five_seconds_and_reads_as_not_answering(monkeypatch):
    assert a._TIMEOUT == 5
    monkeypatch.setattr(a, '_claude', lambda: 'claude.exe')
    monkeypatch.setattr(proc, 'run', lambda *args, **kw: None)
    assert a._run('config') == (False, 'auto-mode config is not answering')


# ── T-9052 #6: sync_project_agents lock ──

def _seed(sb, name):
    d = sb.agents_lib / '01-core'
    d.mkdir(parents=True, exist_ok=True)
    agents.write_agent(str(d / f'{name}.md'),
                       {'name': name, 'description': 'Use when x.'},
                       'Body %s.' % name)


def _proj(root):
    p = root / 'proj'
    p.mkdir(parents=True, exist_ok=True)
    return p


def test_sync_yields_to_a_live_lock_and_writes_nothing(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    proj = _proj(tmp_path)
    monkeypatch.setattr(agents, '_SYNC_LOCK_WAIT_S', 0.2)
    lock = agents._sync_lock_path(str(proj))
    with open(lock, 'w') as f:
        f.write('1 0')
    try:
        assert agents.sync_project_agents(str(proj), ['01-core/a'], routed=False) == 0
    finally:
        os.remove(lock)
    assert not (proj / '.claude' / 'agents' / 'a.md').exists()


def test_sync_reclaims_a_stale_lock(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    proj = _proj(tmp_path)
    lock = agents._sync_lock_path(str(proj))
    with open(lock, 'w') as f:
        f.write('999999 0')
    old = time.time() - 3600
    os.utime(lock, (old, old))
    try:
        assert agents.sync_project_agents(str(proj), ['01-core/a'], routed=False) == 1
    finally:
        if os.path.exists(lock):
            os.remove(lock)
    assert not os.path.exists(lock)


def test_a_sync_started_mid_sync_leaves_manifest_matching_the_files(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    _seed(sb, 'a')
    _seed(sb, 'b')
    proj = _proj(tmp_path)
    real_write = agents._c.write_json_atomic
    armed = [True]
    late = threading.Thread(target=agents.sync_project_agents,
                            args=(str(proj), ['01-core/b']), kwargs={'routed': False})

    def write_with_a_second_sync(path, obj, **kw):
        if armed[0] and str(path).endswith(agents._MANIFEST):
            armed[0] = False
            late.start()
            late.join(0.3)
        return real_write(path, obj, **kw)
    monkeypatch.setattr(agents._c, 'write_json_atomic', write_with_a_second_sync)

    assert agents.sync_project_agents(str(proj), ['01-core/a'], routed=False) == 1
    late.join(30)
    assert not late.is_alive()
    dest = proj / '.claude' / 'agents'
    on_disk = {fn for fn in os.listdir(dest) if fn.endswith('.md')}
    manifest = json.loads((dest / agents._MANIFEST).read_text(encoding='utf-8'))
    assert set(manifest) == on_disk


# ── T-9052 #7: work_suggestions cache ──

def test_work_suggestions_is_cached_until_refresh(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')
    from claude_sessions import repos
    calls = []
    monkeypatch.setattr(repos, '_git', lambda args, cwd, *r, **k: calls.append(args) or '')
    brief.work_suggestions(actual, folder)
    first = len(calls)
    assert first > 0
    brief.work_suggestions(actual, folder)
    assert len(calls) == first
    brief.work_suggestions(actual, folder, refresh=True)
    assert len(calls) > first
