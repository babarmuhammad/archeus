"""fyq1179: start-up puts back an orphaned console script, not only at an update.

A worker killed between moving archeus.exe aside and restoring it leaves the
script only as `archeus.exe.old-<ts>`. _restore_orphans used to run only inside
the update worker, so a user with a missing script had to update to get it back.
"""

import ast
import os
import shutil
import sys
import time
import types
from pathlib import Path

import pytest

from claude_sessions import proc, versions

MAIN = Path(__file__).resolve().parents[1] / 'claude_sessions' / 'main.py'
SCRIPTS = 'Scripts' if os.name == 'nt' else 'bin'


@pytest.fixture
def scripts(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    folder = tmp_path / SCRIPTS
    folder.mkdir()
    monkeypatch.setattr(sys, 'executable', str(folder / 'python.exe'))
    monkeypatch.setattr(sys, 'argv', ['archeus-test'])
    monkeypatch.setattr(shutil, 'which', lambda *a, **k: None)
    return folder


def test_start_restores_a_missing_script_from_its_orphaned_aside(scripts):
    (scripts / 'archeus.exe.old-20260101-000000').write_bytes(b'old')
    versions.restore_orphans()
    assert (scripts / 'archeus.exe').read_bytes() == b'old'


def test_start_changes_nothing_when_the_script_is_in_place(scripts):
    (scripts / 'archeus.exe').write_bytes(b'new')
    aside = scripts / 'archeus.exe.old-20260101-000000'
    aside.write_bytes(b'old')
    versions.restore_orphans()
    assert (scripts / 'archeus.exe').read_bytes() == b'new'
    assert aside.read_bytes() == b'old'


def test_start_never_raises_when_the_restore_fails(scripts, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError('disk gone')
    monkeypatch.setattr(proc, '_restore_orphans', boom)
    versions.restore_orphans()


def test_main_run_calls_the_restore_outside_the_version_check_guard():
    tree = ast.parse(MAIN.read_text(encoding='utf-8'))
    run = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'run')
    calls = [n for n in ast.walk(run) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == 'restore_orphans']
    assert len(calls) == 1
    guarded = [n for n in ast.walk(run) if isinstance(n, ast.Try)
               and any(isinstance(c, ast.Call) and getattr(c.func, 'attr', '') == 'start_background_check'
                       for s in n.body for c in ast.walk(s))]
    assert not any(c in list(ast.walk(g)) for g in guarded for c in calls)


@pytest.fixture
def own_script(monkeypatch, tmp_path):
    folder = tmp_path / SCRIPTS
    folder.mkdir()
    exe = folder / 'archeus.exe'
    monkeypatch.setattr(versions, '_own_script_paths', lambda: [str(exe)])
    return exe


def test_start_does_not_restore_an_aside_stamped_now(own_script):
    aside = Path('%s.old-%d' % (own_script, int(time.time())))
    aside.write_bytes(b'live')
    versions.restore_orphans()
    assert not own_script.exists()
    assert aside.read_bytes() == b'live'


def test_start_restores_an_aside_older_than_the_worker_limit(own_script):
    stamp = int(time.time()) - proc.RUN_LIMIT - 60
    Path('%s.old-%d' % (own_script, stamp)).write_bytes(b'orphan')
    versions.restore_orphans()
    assert own_script.read_bytes() == b'orphan'


def test_worker_restores_a_young_aside(own_script, monkeypatch):
    Path('%s.old-%d' % (own_script, int(time.time()))).write_bytes(b'live')
    monkeypatch.setattr(proc, 'run', lambda *a, **k: types.SimpleNamespace(
        stdout='', stderr='', returncode=0))
    assert proc.wait_and_run(0, ['pip', 'install'], free=[str(own_script)]) == 0
    assert own_script.read_bytes() == b'live'
