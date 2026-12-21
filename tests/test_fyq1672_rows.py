"""T-9790 #1, Q396 (T-9785 F1/F2), Q415 (T-2820 F2/F8), T-2818 F10.

Each test names the row it pins. Red on b69ed054f, green after the fix.
"""
import importlib.util
import json
import logging
import os
import subprocess
import types

import pytest

from archeus.core import runtime
from archeus.core.application import errors
from archeus.infra.db import Database
from claude_sessions import worktrees as w

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ── T-9790 #1: the e2e migration check must not say OK when nothing moved ──

def _e2e(monkeypatch, tmp_path):
    real = tmp_path / 'real' / '.claude'
    real.mkdir(parents=True)
    (real / 'claudectl.json').write_text('{}', encoding='utf-8')
    (real / 'projects').mkdir()
    mod = _load('e2e_fyq1672', ('tools', '_e2e_migration.py'))
    monkeypatch.setattr(mod, 'REAL', str(real))
    return mod


def _verdict(monkeypatch, mod, **over):
    verdict = dict(pending=True, moved=3, failed=[], leftovers=[], pending_after=False)
    verdict.update(over)
    result = types.SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(verdict) + '\n')
    monkeypatch.setattr(mod.subprocess, 'run', lambda *a, **k: result)



def test_e2e_check_that_moved_nothing_fails_and_says_so(tmp_path, monkeypatch, capsys):
    mod = _e2e(monkeypatch, tmp_path)
    _verdict(monkeypatch, mod, pending=False, moved=0)
    assert mod.main() == 1
    out = capsys.readouterr().out
    assert 'nothing was moved' in out and 'OK' not in out


def test_e2e_check_that_moved_something_and_left_nothing_passes(tmp_path, monkeypatch, capsys):
    mod = _e2e(monkeypatch, tmp_path)
    _verdict(monkeypatch, mod, pending=True, moved=2, pending_after=False)
    assert mod.main() == 0
    assert 'OK' in capsys.readouterr().out


# ── Q396: unknown git state is None and shown as '?', never 0 ──

@pytest.mark.parametrize('out', [None, '', 'bad 2', '1'])
def test_ahead_behind_unknown_is_none_not_zero(monkeypatch, out):
    monkeypatch.setattr(w, '_git', lambda args, cwd: out)
    assert w.ahead_behind('tree', base='base') == (None, None)


def test_board_marks_an_unreadable_tree_unknown_and_still_sorts(monkeypatch):
    trees = [
        {'path': 'unreadable', 'branch': 'a', 'head': 'h1', 'main': False, 'bare': False},
        {'path': 'clean', 'branch': 'b', 'head': 'h2', 'main': True, 'bare': False},
    ]
    monkeypatch.setattr(w, 'list_worktrees', lambda project: trees)
    monkeypatch.setattr(w, '_dirty_files', lambda p: None if p == 'unreadable' else [])
    monkeypatch.setattr(w, '_git', lambda args, cwd: None)
    rows = {r['path']: r for r in w.board('project', by_cwd={})['worktrees']}
    assert rows['unreadable']['dirty'] is None
    assert rows['unreadable']['ahead'] is None and rows['unreadable']['behind'] is None
    assert rows['clean']['dirty'] == 0


# ── Q415: a collection that times out raises; rc 5 ('no tests collected') is a count of 0 ──

@pytest.fixture
def gm():
    return _load('gen_metrics_fyq1672', ('tools', 'gen_metrics.py'))


def test_collected_tests_rc5_no_tests_is_zero(gm, monkeypatch):
    monkeypatch.setattr(gm.subprocess, 'run', lambda *a, **k: types.SimpleNamespace(
        stdout='no tests collected', stderr='', returncode=5))
    assert gm._collected_tests() == 0


def test_collected_tests_timeout_raises_like_a_failed_collection(gm, monkeypatch):
    def stalled(argv, **kw):
        raise subprocess.TimeoutExpired(cmd=argv, timeout=600)
    monkeypatch.setattr(gm.subprocess, 'run', stalled)
    with pytest.raises(RuntimeError, match='timed out'):
        gm._collected_tests()


# ── T-2818 F10: ExecLoop's WriterClosed arm logs a warning like the sibling loops ──

@pytest.fixture
def archeus_home(tmp_path, monkeypatch):
    home = tmp_path / 'archeus-home'
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    return home


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


class _ClosedManager:
    booted = True
    _procs = {}

    def tick(self):
        raise errors.WriterClosed('closed')


def test_exec_writer_closed_logs_a_warning_before_failing_core(db, caplog):
    fails = []
    loop = runtime.ExecLoop(_ClosedManager(), db, on_fail=lambda: fails.append(1))
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        loop._run()
    assert loop.state == 'stopped' and fails == [1]
    assert any(r.levelno == logging.WARNING and 'writer closed' in r.getMessage()
               for r in caplog.records)
