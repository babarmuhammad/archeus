"""Unit tests for the host-side checks of the native harnesses (n1 negative rows, the
absolute System32 host tools, the refused launcher kill, the git lookup of n4).

Nothing here starts a process: subprocess.run, the container runner and the Windows
seams are fakes, so the tests run on Linux and on Windows.
"""

import importlib.util
import os
import sys
from types import SimpleNamespace

import pytest

from tools.pv20_mxc.native import common, n1_check as n1, n4_check as n4

NATIVE = os.path.dirname(os.path.abspath(n1.__file__))


class Rec:
    def __init__(self):
        self.rows = []

    def record(self, case, status, detail=''):
        self.rows.append((case, status, detail))


@pytest.fixture
def system_dir(monkeypatch, tmp_path):
    folder = str(tmp_path / 'Windows' / 'System32')
    monkeypatch.setattr(common, '_system_dir', lambda: folder)
    return folder


def test_system32_tool_is_an_absolute_path_inside_the_system_folder(system_dir):
    assert common.system32_tool('cmd.exe') == os.path.join(system_dir, 'cmd.exe')


def test_cmdsnapshot_runs_the_absolute_powershell_not_a_bare_name(monkeypatch, system_dir):
    seen = []
    monkeypatch.setattr(n1.subprocess, 'run',
                        lambda argv, **kw: seen.append(argv) or SimpleNamespace(returncode=0, stdout='0'))
    assert n1._cmd_snapshot('tok') == 0
    assert seen[0][0] == os.path.join(system_dir, 'WindowsPowerShell', 'v1.0', 'powershell.exe')


def test_negative_listing_that_exits_zero_without_a_denial_fails(monkeypatch):
    replies = {'pos-x': (0, 'known.txt'), 'den-x': (0, '')}
    monkeypatch.setattr(n1, '_run_container', lambda tag, argv, work, *a, **k: replies[tag])
    rec = Rec()
    assert n1._list_pair(rec, 'case', 'x', 'work', 'granted', 'known.txt', 'denied', 'secret.txt') is False
    assert rec.rows[-1][1] == 'FAIL'


def test_negative_listing_refused_by_the_container_passes(monkeypatch):
    replies = {'pos-x': (0, 'known.txt'), 'den-x': (1, 'Access is denied.')}
    monkeypatch.setattr(n1, '_run_container', lambda tag, argv, work, *a, **k: replies[tag])
    rec = Rec()
    assert n1._list_pair(rec, 'case', 'x', 'work', 'granted', 'known.txt', 'denied', 'secret.txt') is True
    assert rec.rows[-1][1] == 'PASS'


def test_launcher_death_fails_when_the_kill_is_refused(monkeypatch):
    class Kids:
        refused = 1

        def start(self, *args, **kwargs):
            return 4321

        def kill_own(self):
            return 0

    monkeypatch.setattr(n1, 'EXE', 'wxc-exec.exe')
    monkeypatch.setattr(n1, 'F', 'fixture')
    monkeypatch.setattr(n1, '_policy', lambda *a, **k: 'policy.json')
    monkeypatch.setattr(n1, '_count_pos', lambda *a: True)
    monkeypatch.setattr(n1, '_alive', lambda pid: True)
    rec = Rec()
    assert n1._step_launcher(rec, Kids()) is False
    assert rec.rows[-1][1] == 'FAIL' and 'refused' in rec.rows[-1][2]


def test_host_git_is_found_on_path_and_never_in_the_working_directory(monkeypatch, tmp_path):
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    (bin_dir / 'git.exe').write_text('x', encoding='utf-8')
    work = tmp_path / 'work'
    work.mkdir()
    (work / 'git.exe').write_text('planted', encoding='utf-8')
    monkeypatch.setenv('PATH', os.pathsep.join(['relative', str(bin_dir)]))
    monkeypatch.chdir(work)
    assert n4.host_git() == os.path.join(str(bin_dir), 'git.exe')


def test_setup_tool_runs_the_system32_cmd_by_absolute_path(monkeypatch, system_dir):
    seen = []
    src = os.path.join(NATIVE, 'n3_check.py')
    spec = importlib.util.spec_from_file_location('n3_under_test', src)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setattr(sys.modules.get('ctypes'), 'WinDLL', _AnyDll, raising=False)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.subprocess, 'run',
                        lambda argv, **kw: seen.append(argv) or SimpleNamespace(returncode=0))
    harness = object.__new__(module.N3Check)
    harness.setup_tool(['cmd.exe', '/c', 'mklink', '/J', 'a', 'b'])
    assert seen[0][0] == os.path.join(system_dir, 'cmd.exe')


class _AnyDll:
    """Stands in for ctypes.WinDLL so n3_check imports on Linux; never called for real."""

    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        return _AnyDll()

    def __call__(self, *args, **kwargs):
        return _AnyDll()


def test_copytree_of_the_cli_copies_links_as_files_never_as_links():
    import ast
    src = os.path.join(NATIVE, 'n4_check.py')
    with open(src, encoding='utf-8') as fh:
        tree = ast.parse(fh.read())
    calls = [node for node in ast.walk(tree)
             if isinstance(node, ast.Call) and getattr(node.func, 'attr', '') == 'copytree']
    assert calls
    for call in calls:
        flags = {kw.arg: kw.value for kw in call.keywords}
        assert isinstance(flags.get('symlinks'), ast.Constant) and flags['symlinks'].value is False
