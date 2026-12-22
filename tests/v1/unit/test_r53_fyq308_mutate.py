"""Guards for the mutation runners (tools/mutate_p8, p9, p10, p11, p16, p17, p18).

An unknown mutant id stops the run before anything starts, a second run on the same tree
is refused, a hung guard is a TIMEOUT verdict that fails the run and its process tree is
killed, and npm is resolved by path with no shell.
"""

import os
import shutil
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), 'tools'))
import mutate_p8  # noqa: E402
import mutate_p9  # noqa: E402
import mutate_p10  # noqa: E402
import mutate_p11  # noqa: E402
import mutate_p16  # noqa: E402
import mutate_p17  # noqa: E402
import mutate_p18  # noqa: E402

SUITES = [mutate_p8, mutate_p9, mutate_p10, mutate_p11, mutate_p16, mutate_p17, mutate_p18]


@pytest.fixture
def no_process(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError('a runner started a process before it refused')
    monkeypatch.setattr(subprocess, 'run', refuse)
    monkeypatch.setattr(subprocess, 'Popen', refuse)


@pytest.fixture
def tree(tmp_path, monkeypatch):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    return tmp_path


@pytest.mark.parametrize('mod', SUITES, ids=lambda m: m.__name__)
def test_an_unknown_mutant_id_stops_before_any_run(mod, tree, no_process):
    with pytest.raises(SystemExit, match='no such mutant'):
        mod.run(['R999'])
    assert not (tree / mutate_p11.LOCK).exists()


@pytest.mark.parametrize('mod', SUITES, ids=lambda m: m.__name__)
def test_a_second_run_on_the_same_tree_is_refused(mod, tree, no_process):
    (tree / mutate_p11.LOCK).write_text('held', encoding='utf-8')
    with pytest.raises(SystemExit, match='another mutation run'):
        mod.run(['R999'])
    assert (tree / mutate_p11.LOCK).read_text(encoding='utf-8') == 'held'


def test_a_hung_mutant_is_a_timeout_that_fails_the_run(tree, capsys):
    (tree / 'mod.py').write_text('a = 1\n', encoding='utf-8')
    chosen = [('M1', 'a becomes 2', [('mod.py', 'a = 1', 'a = 2')], ['t'])]
    code = mutate_p11.run_mutants(chosen, lambda tests: (None, mutate_p11.TIMED_OUT))
    assert code == 1
    assert 'TIMEOUT' in capsys.readouterr().out
    assert (tree / 'mod.py').read_text(encoding='utf-8') == 'a = 1\n'


def test_a_guard_past_the_timeout_is_reported_as_a_timeout(monkeypatch):
    def hang(*_a, **_k):
        raise subprocess.TimeoutExpired('pytest', 1)
    monkeypatch.setattr(mutate_p11, 'run_guard', hang)
    assert mutate_p11.pytest_guard(['tests/x.py::t']) == (None, mutate_p11.TIMED_OUT)


def _alive(pid):
    psutil = pytest.importorskip('psutil')
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def test_a_timed_out_process_tree_is_killed_including_its_grandchildren(tmp_path):
    pid_file = tmp_path / 'grandchild.pid'
    child = ('import subprocess, sys, time\n'
             'g = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])\n'
             'open(sys.argv[1], "w").write(str(g.pid))\n'
             'time.sleep(60)\n')
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        mutate_p11.run_guard([sys.executable, '-c', child, str(pid_file)], timeout=3)
    assert time.monotonic() - start < 30
    grandchild = int(pid_file.read_text(encoding='utf-8'))
    assert not _alive(grandchild)


def test_the_build_resolves_npm_by_path_and_runs_no_shell(monkeypatch):
    seen = {}
    monkeypatch.setattr(shutil, 'which', lambda name: '/fake/bin/npm')

    def fake_guard(cmd, **kw):
        seen.update(cmd=cmd, kw=kw)
        return subprocess.CompletedProcess(cmd, 0, '', '')
    monkeypatch.setattr(mutate_p11, 'run_guard', fake_guard)
    mutate_p18._build()
    assert seen['cmd'][0] == '/fake/bin/npm'
    assert not seen['kw'].get('shell')


def test_the_node_guard_runs_without_a_shell_and_decodes_utf8(monkeypatch):
    seen = {}

    def fake_guard(cmd, **kw):
        seen.update(cmd=cmd, kw=kw)
        return subprocess.CompletedProcess(cmd, 0, 'ok', '')
    monkeypatch.setattr(mutate_p11, 'run_guard', fake_guard)
    assert mutate_p16._run(['node:a.test.mjs'])[0] == 0
    assert seen['cmd'][0] == 'node'
    assert not seen['kw'].get('shell')
    assert seen['kw'].get('encoding') == 'utf-8'
