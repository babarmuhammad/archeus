"""fyq372 audit rows (dev tools): each test fails on the defect its row names. Tools are
loaded from their files. Nothing opens a GUI, a browser or a real config dir; the
process-tree test spawns only plain Python sleepers."""

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TOOLS))


def _load(name, path=None):
    spec = importlib.util.spec_from_file_location(name, path or TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mutate_p11 = _load('mutate_p11')
mutate_p18 = _load('mutate_p18')
mutcheck_stage = _load('mutcheck_stage')
mut_migration = _load('_mut_migration')
rename_brand = _load('_rename_brand')

from tools.pv20_mxc import controller, fixtures  # noqa: E402
from tools.pv20_mxc.native import common, n1_check, n4_check  # noqa: E402
from tools.pv20_mxc.protocol import STAGES  # noqa: E402

WINDOWS_ONLY = pytest.mark.skipif(os.name != 'nt', reason='n3_check loads ctypes.WinDLL at import')
if os.name == 'nt':
    from tools.pv20_mxc.native import n3_check  # noqa: E402


def _dead_pid():
    p = subprocess.Popen([sys.executable, '-c', 'pass'])
    p.wait()
    return p.pid


# tools/mutate_p11.py: a lock left by a SIGKILLed run no longer blocks every later run (9072-3)

def test_tree_lock_replaces_a_lock_whose_pid_is_dead(monkeypatch, tmp_path):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    lock = tmp_path / mutate_p11.LOCK
    lock.write_text(str(_dead_pid()), encoding='ascii')
    with mutate_p11.tree_lock():
        assert lock.read_text(encoding='ascii') == str(os.getpid())
    assert not lock.exists()


def test_tree_lock_still_refuses_a_live_run(monkeypatch, tmp_path):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    (tmp_path / mutate_p11.LOCK).write_text(str(os.getpid()), encoding='ascii')
    with pytest.raises(SystemExit, match='another mutation run'):
        with mutate_p11.tree_lock():
            pass


def test_pid_alive_tells_a_dead_pid_from_this_one():
    assert mutate_p11._pid_alive(os.getpid()) is True
    assert mutate_p11._pid_alive(_dead_pid()) is False


# tools/mutate_p11.py run_guard: a timeout kills the whole tree, not only the direct child (9072-4)

def test_run_guard_timeout_kills_the_grandchild(tmp_path):
    pidfile = tmp_path / 'child.pid'
    script = ('import subprocess, sys, time\n'
              'c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])\n'
              'open(sys.argv[1], "w").write(str(c.pid))\n'
              'time.sleep(120)\n')
    with pytest.raises(subprocess.TimeoutExpired):
        mutate_p11.run_guard([sys.executable, '-c', script, str(pidfile)], timeout=5)
    child = int(pidfile.read_text(encoding='ascii'))
    deadline = time.monotonic() + 10
    while mutate_p11._pid_alive(child) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not mutate_p11._pid_alive(child)


# tools/mutate_p18.py: pytest and the SPA build go through the tree-killing runner (9072-4, 9072-6)

def _text(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def _recorder(calls):
    def guard(cmd, timeout=None, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, '', '')
    return guard


def test_p18_pytest_run_goes_through_run_guard(monkeypatch):
    calls = []
    monkeypatch.setattr(mutate_p18.mutate_p11, 'run_guard', _recorder(calls))
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: pytest.fail('bare subprocess.run'))
    code, _out = mutate_p18._run(['tests/x.py::t'])
    assert code == 0
    assert calls and 'pytest' in calls[0]


def test_p18_build_goes_through_run_guard(monkeypatch):
    calls = []
    monkeypatch.setattr(mutate_p18.mutate_p11, 'run_guard', _recorder(calls))
    monkeypatch.setattr(mutate_p18.shutil, 'which', lambda name: 'npm-stub')
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: pytest.fail('bare subprocess.run'))
    mutate_p18._build()
    assert calls == [['npm-stub', 'run', 'build']]


# tools/mutcheck_stage.py and tools/_mut_migration.py: a rerun never adopts a mutant as the
# original, and a hung run is reported and restored (9073-2)

def test_mutcheck_stage_refuses_when_a_backup_is_left_behind(monkeypatch, tmp_path):
    src, bak = tmp_path / 'stage.js', tmp_path / 'stage.js.mutbak'
    src.write_text('MUTANT', encoding='utf-8')
    bak.write_text('ORIGINAL', encoding='utf-8')
    monkeypatch.setattr(mutcheck_stage, 'SRC', str(src))
    monkeypatch.setattr(mutcheck_stage, 'BAK', str(bak))
    monkeypatch.setattr(mutcheck_stage, '_dirty', lambda path: '')
    assert mutcheck_stage.main() == 1
    assert src.read_text(encoding='utf-8') == 'MUTANT'
    assert bak.read_text(encoding='utf-8') == 'ORIGINAL'


def test_mutcheck_stage_restores_source_on_timeout(monkeypatch, tmp_path):
    src, bak = tmp_path / 'stage.js', tmp_path / 'stage.js.mutbak'
    src.write_text('const seen = new Set(), V = [];', encoding='utf-8')
    monkeypatch.setattr(mutcheck_stage, 'SRC', str(src))
    monkeypatch.setattr(mutcheck_stage, 'BAK', str(bak))
    monkeypatch.setattr(mutcheck_stage, '_dirty', lambda path: '')
    monkeypatch.setattr(mutcheck_stage, 'MUTS', [
        ('const seen = new Set(), V = [];', 'const seen = new Map(), V = [];', 't')])

    def hang(*a, **k):
        if 'new Map' not in src.read_text(encoding='utf-8'):
            return subprocess.CompletedProcess(a[0], 0, 'ok', '')
        raise subprocess.TimeoutExpired(a[0], 1)
    monkeypatch.setattr(mutcheck_stage.subprocess, 'run', hang)
    assert mutcheck_stage.main() == 1
    assert src.read_text(encoding='utf-8') == 'const seen = new Set(), V = [];'
    assert not bak.exists()


def test_mutcheck_stage_refuses_a_red_baseline_before_mutating(monkeypatch, tmp_path):
    src, bak = tmp_path / 'stage.js', tmp_path / 'stage.js.mutbak'
    src.write_text('const seen = new Set(), V = [];', encoding='utf-8')
    monkeypatch.setattr(mutcheck_stage, 'SRC', str(src))
    monkeypatch.setattr(mutcheck_stage, 'BAK', str(bak))
    monkeypatch.setattr(mutcheck_stage, '_dirty', lambda path: '')
    monkeypatch.setattr(mutcheck_stage, 'MUTS', [
        ('const seen = new Set(), V = [];', 'const seen = new Map(), V = [];', 't')])
    tests = tmp_path / 'test_stage.py'
    tests.write_text('def t():\n    pass\n', encoding='utf-8')
    monkeypatch.setattr(mutcheck_stage, 'TESTS', str(tests))
    calls = []

    def red(test):
        calls.append(test)
        return 1
    monkeypatch.setattr(mutcheck_stage, 'run', red)
    assert mutcheck_stage.main() == 1
    assert calls == ['t']
    assert src.read_text(encoding='utf-8') == 'const seen = new Set(), V = [];'
    assert not bak.exists()


def test_mutcheck_stage_run_is_not_run_without_a_failed_summary(monkeypatch):
    def no_pytest(a, **k):
        return subprocess.CompletedProcess(a, 1, 'No module named pytest', '')
    monkeypatch.setattr(mutcheck_stage.subprocess, 'run', no_pytest)
    assert mutcheck_stage.run('t') == mutcheck_stage.NOT_RUN

    def one_red(a, **k):
        return subprocess.CompletedProcess(a, 1, '1 failed in 0.10s', '')
    monkeypatch.setattr(mutcheck_stage.subprocess, 'run', one_red)
    assert mutcheck_stage.run('t') == 1


def test_mut_migration_reports_a_hung_mutant_and_restores_the_target(monkeypatch, tmp_path):
    target = tmp_path / 'migrate.py'
    original = "x = 1\n    keep\n"
    target.write_text(original, encoding='utf-8', newline='')
    monkeypatch.setattr(mut_migration, 'TARGET', str(target))
    monkeypatch.setattr(mut_migration, 'ROOT', str(tmp_path))
    monkeypatch.setattr(mut_migration, '_dirty', lambda: '')
    monkeypatch.setattr(mut_migration, 'MUTANTS', [('hangs', 'keep', 'pass')])

    def hang(*a, **k):
        raise subprocess.TimeoutExpired(a[0], 1)
    monkeypatch.setattr(mut_migration.subprocess, 'run', hang)
    assert mut_migration.main() == 1
    assert _text(target) == original


# tools/pv20_mxc/controller.py: bounded JSON read, evidence finish always runs (9073-3, 9073-5)

def test_read_json_refuses_more_than_the_limit_even_if_stat_says_small(tmp_path, monkeypatch):
    big = tmp_path / 'token.json'
    big.write_bytes(b'{"pad": "' + b'a' * 262200 + b'"}')
    monkeypatch.setattr(controller.Path, 'stat',
                        lambda self, **k: SimpleNamespace(st_size=10, st_mode=0o100644,
                                                          st_nlink=1, st_file_attributes=0))
    with pytest.raises(fixtures.Refused, match='input limit'):
        controller.read_json(str(big))


def test_read_json_loads_a_small_file(tmp_path):
    p = tmp_path / 'ok.json'
    p.write_text('{"a": 1}', encoding='utf-8')
    assert controller.read_json(str(p)) == {'a': 1}


class _Backend:
    def arm_watchdog(self, root, limits):
        return False

    def cancel_owned(self):
        pass

    def begin_cleanup(self):
        pass

    def poll_cleanup(self):
        return None


def test_run_stage_writes_summary_when_the_cleanup_journal_fails(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    (root / 'evidence').mkdir(parents=True)
    (root / 'spawn-config').mkdir()
    monkeypatch.setattr(controller, 'authorize', lambda *a, **k: {'authorization_id': 'a'})
    monkeypatch.setattr(controller, 'verify_manifest', lambda m: None)
    monkeypatch.setattr(controller, 'create_root', lambda parent, uuid_: root)
    monkeypatch.setattr(controller, 'policy', lambda root, **kw: {'ui': False})
    real_journal = controller.Evidence.journal

    def journal(self, event, case):
        if event == 'cleanup-completion':
            raise OSError('journal disk full')
        return real_journal(self, event, case)
    monkeypatch.setattr(controller.Evidence, 'journal', journal)
    manifest = {'stage': 'N1', 'cases': list(STAGES['N1'].cases), 'sdk_version': '1.0.1',
                'schema_version_mxc': '1.0.0', 'fixture_uuid': 'x', 'fixture_parent': 'p',
                'policy': {}}
    ticks = [0.0]

    def clock():
        ticks[0] += 1.0  # each read moves time on, so the cleanup deadline is reached in ~300 calls
        return ticks[0]
    summary = controller.run_stage(manifest, token_file='unused', native=True,
                                   backend=_Backend(), clock=clock, pause=lambda s: None)
    assert summary['status'] == 'INCONCLUSIVE'
    assert (root / 'evidence' / 'summary.json').exists()


# tools/pv20_mxc/fixtures.py: writes are atomic, and a root cut short mid-write can be retried (9073-6)

def test_write_json_never_leaves_a_partial_file_and_refuses_overwrite(tmp_path, monkeypatch):
    target = tmp_path / 'data.json'

    def boom(fd):
        raise OSError('crash during fsync')
    monkeypatch.setattr(fixtures.os, 'fsync', boom)
    with pytest.raises(OSError):
        fixtures.write_json(target, {'a': 1})
    assert not target.exists()
    monkeypatch.undo()
    fixtures.write_json(target, {'a': 1})
    with pytest.raises(FileExistsError):
        fixtures.write_json(target, {'a': 2})


def test_create_root_retry_after_a_cut_short_write_succeeds(tmp_path, monkeypatch):
    fixture_uuid = '0b1f1f0e-2c3d-4e5f-8a9b-0c1d2e3f4a5b'

    def boom(fd):
        raise OSError('crash during fsync')
    monkeypatch.setattr(fixtures.os, 'fsync', boom)
    with pytest.raises(OSError):
        fixtures.create_root(str(tmp_path), fixture_uuid)
    assert not (tmp_path / fixture_uuid).exists()
    monkeypatch.undo()
    root = fixtures.create_root(str(tmp_path), fixture_uuid)
    assert fixtures.create_root(str(tmp_path), fixture_uuid) == root
    assert (root / 'evidence').is_dir()


# tools/optimize_images.py: a failed write never truncates the published PNG (9073-10)

def test_put_keeps_the_old_bytes_when_the_write_is_interrupted(tmp_path, monkeypatch):
    pytest.importorskip('PIL.Image', reason='optimize_images needs Pillow')
    optimize_images = _load('optimize_images')
    target = tmp_path / 'shot.png'
    target.write_bytes(b'OLD-MASTER')

    def boom(fd):
        raise OSError('interrupted')
    monkeypatch.setattr(optimize_images.os, 'fsync', boom)
    with pytest.raises(OSError):
        optimize_images._put(str(target), b'NEW')
    assert target.read_bytes() == b'OLD-MASTER'
    assert not (tmp_path / 'shot.png.tmp').exists()


# tools/_rename_brand.py: git ls-files is bounded, and a rewrite is atomic (9074-10)

def test_tracked_text_files_refuses_when_git_hangs(monkeypatch):
    def hang(*a, **k):
        assert k.get('timeout'), 'git ls-files must carry a timeout'
        raise subprocess.TimeoutExpired(a[0], 1)
    monkeypatch.setattr(rename_brand.subprocess, 'run', hang)
    with pytest.raises(SystemExit, match='timed out'):
        list(rename_brand.tracked_text_files())


def test_rename_brand_put_keeps_the_file_when_the_write_is_interrupted(tmp_path, monkeypatch):
    target = tmp_path / 'README.md'
    target.write_text('original intact', encoding='utf-8', newline='')

    def boom(fd):
        raise OSError('interrupted')
    monkeypatch.setattr(rename_brand.os, 'fsync', boom)
    with pytest.raises(OSError):
        rename_brand._put(str(target), 'archeus')
    assert _text(target) == 'original intact'
    assert not (tmp_path / 'README.md.tmp').exists()


# tools/pv20_mxc/native: cleanup and handle hygiene, with fakes (9074-1, -4, -6, -8, -9, -3)

class _Scan:
    def __init__(self, real, log):
        self._real, self._log = real, log

    def __enter__(self):
        return self._real.__enter__()

    def __exit__(self, *exc):
        self._log.append(True)
        return self._real.__exit__(*exc)

    def __iter__(self):
        return iter(self._real)


def test_delete_no_follow_closes_every_scandir_handle(tmp_path, monkeypatch):
    (tmp_path / 'a' / 'b').mkdir(parents=True)
    (tmp_path / 'a' / 'b' / 'f.txt').write_text('x')
    (tmp_path / 'g.txt').write_text('y')
    closed, real_scandir = [], os.scandir
    monkeypatch.setattr(os, 'scandir', lambda p: _Scan(real_scandir(p), closed))
    common._delete_no_follow(str(tmp_path))
    assert not tmp_path.exists()
    assert closed


def test_children_kill_own_retries_a_kill_that_failed(monkeypatch):
    kids = common.Children()
    kids._own = [(111, 1)]
    attempts = iter([False, True])
    monkeypatch.setattr(common, '_process_creation_time', lambda pid: 1)
    monkeypatch.setattr(common, '_terminate_process', lambda pid: next(attempts))
    assert kids.kill_own() == 0
    assert kids.kill_own() == 1
    assert kids._own == []


def test_safe_root_leaves_no_unmarked_directory_when_the_marker_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(common, '_validate_parent', lambda parent: str(tmp_path))

    def boom(fd, data):
        raise OSError('no space')
    monkeypatch.setattr(common.os, 'write', boom)
    with pytest.raises(OSError):
        common.safe_root(str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_n1_main_kills_owned_children_on_keyboard_interrupt(tmp_path, monkeypatch):
    exe_dir = tmp_path
    monkeypatch.setattr(n1_check, 'SAFE_PARENT', re.compile(r'.*'))
    monkeypatch.setattr(n1_check.os.path, 'isfile', lambda p: True)
    monkeypatch.setattr(n1_check.os.path, 'isdir', lambda p: True)
    monkeypatch.setattr(n1_check, 'safe_root', lambda parent: str(exe_dir))
    kills = []

    class FakeKids:
        def kill_own(self):
            kills.append(1)
            return 0
    monkeypatch.setattr(n1_check, 'Children', FakeKids)

    def interrupted(rec, kids):
        raise KeyboardInterrupt
    monkeypatch.setattr(n1_check, 'run', interrupted)
    with pytest.raises(KeyboardInterrupt):
        n1_check.main([str(exe_dir)])
    assert kills == [1]


@WINDOWS_ONLY
def test_n3_proc_snapshot_refuses_an_invalid_snapshot_handle(monkeypatch):
    closed = []

    class FakeK32:
        def CreateToolhelp32Snapshot(self, flags, pid):
            return -1

        def CloseHandle(self, h):
            closed.append(h)
    monkeypatch.setattr(n3_check, 'k32', FakeK32())
    with pytest.raises(RuntimeError, match='CreateToolhelp32Snapshot'):
        n3_check.proc_snapshot()
    assert closed == []


@WINDOWS_ONLY
def test_n3_proc_snapshot_closes_the_handle_when_the_walk_raises(monkeypatch):
    closed = []

    class FakeK32:
        def CreateToolhelp32Snapshot(self, flags, pid):
            return 5

        def Process32First(self, snap, pe):
            raise ValueError('walk broke')

        def CloseHandle(self, h):
            closed.append(h)
    monkeypatch.setattr(n3_check, 'k32', FakeK32())
    with pytest.raises(ValueError):
        n3_check.proc_snapshot()
    assert closed == [5]


def test_n4_wind_down_closes_the_rest_when_one_job_close_raises():
    class Bad:
        def close(self):
            raise RuntimeError('close failed')

    class Good:
        closed = False

        def close(self):
            self.closed = True
    good = Good()
    h = n4_check.Harness.__new__(n4_check.Harness)
    h.jobs, h.up, h.fb, h.m = [Bad(), good], None, None, None
    assert h.wind_down() == 1
    assert good.closed


# tools/shot_gui.py and tools/shot_tui.py: stale-server refusal and sandbox cleanup (9075-2, -7)

def _load_shot_gui(monkeypatch):
    monkeypatch.setattr(sys, 'argv', [sys.argv[0]])
    return _load('shot_gui')


def test_shot_gui_refuses_when_another_process_holds_the_port(monkeypatch):
    import socket
    shot_gui = _load_shot_gui(monkeypatch)
    holder = socket.socket()
    holder.bind(('127.0.0.1', 0))
    holder.listen(8)
    port = holder.getsockname()[1]
    try:
        assert shot_gui.port_served(port) is True
        monkeypatch.setattr(shot_gui, 'PORT', port)
        assert shot_gui.main() == 1
    finally:
        holder.close()
    assert shot_gui.port_served(port) is False


def test_shot_tui_removes_every_sandbox_it_makes(monkeypatch, tmp_path):
    Image = pytest.importorskip('PIL.Image')
    shot_tui = _load('shot_tui')
    from claude_sessions import tour as tour_mod

    made = []
    real_mkdtemp = tempfile.mkdtemp

    def recording_mkdtemp(*a, **k):
        path = real_mkdtemp(*a, **k)
        made.append(path)
        return path
    monkeypatch.setattr(tempfile, 'mkdtemp', recording_mkdtemp)
    fake_h = SimpleNamespace(
        ESC=[], Sandbox=lambda mp, tmp: None,
        run_flow=lambda mp, keys, drive: (None, SimpleNamespace(text='frame')))
    monkeypatch.setitem(sys.modules, 'harness', fake_h)
    monkeypatch.setattr(tour_mod, 'steps', lambda which: [1, 2])
    monkeypatch.setattr(shot_tui, 'demoise', lambda text, tmp: text)
    monkeypatch.setattr(shot_tui, 'parse', lambda text, width=100: [])
    monkeypatch.setattr(shot_tui, 'last_frame', lambda text: text)
    monkeypatch.setattr(shot_tui, 'render_image', lambda rows, cols=100: Image.new('RGB', (4, 4)))
    assert shot_tui.record_tour(out=str(tmp_path / 'x.webp')) == 1
    assert len(made) == 2
    assert not any(os.path.exists(p) for p in made)


# tools/smoke_gui.py: page errors are capped (9075-10)

def test_smoke_gui_keeps_only_the_first_page_errors():
    smoke_gui = _load('smoke_gui')
    errs = []
    for i in range(smoke_gui.ERR_CAP + 50):
        smoke_gui.keep_err(errs, ('pageerror', str(i)))
    assert len(errs) == smoke_gui.ERR_CAP
    assert errs[0] == ('pageerror', '0')
