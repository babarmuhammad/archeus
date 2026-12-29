# Triage r56 T-2324-2345 OPEN-FREE rows built in fyq434: one red test per row.
import importlib.util
import io
import os
import subprocess
import threading
import webbrowser
from pathlib import Path

import pytest

from archeus.core import memory_export as M
from claude_sessions import connections, gui_api, proc, quota, ui

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / 'tools' / 'claude_tool_drift.py'


@pytest.fixture(scope='module')
def drift():
    spec = importlib.util.spec_from_file_location('drift_fyq434', TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Leader:
    pid = 4242
    returncode = 0
    stdout = stderr = stdin = None

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


# 2327-11: a write that fails with a non-OSError must not leave its tmp file

def test_memory_export_write_removes_tmp_on_a_non_oserror(tmp_path, monkeypatch):
    def boom(src, dst):
        raise ValueError('not an OSError')
    monkeypatch.setattr(os, 'replace', boom)
    with pytest.raises(ValueError):
        M._write(str(tmp_path / 'memory.md'), 'text')
    assert list(tmp_path.glob('memory.md.*.tmp')) == []


# 2327-12b: a grandchild holding stderr after the CLI exited is a run with no result

class _Gate:
    def __init__(self):
        self.event = threading.Event()

    def read(self, *_a):
        self.event.wait(10)
        return ''


class _Done:
    def read(self, *_a):
        return ''


class _Holder(_Leader):
    def __init__(self, gate):
        self.stdout = _Done()
        self.stderr = gate
        self.stdin = io.BytesIO()


def test_progress_run_refuses_a_result_while_stderr_is_still_held(monkeypatch):
    gate = _Gate()
    killed = []

    def terminate_tree(p, group=None):
        killed.append(group)
        gate.event.set()
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: _Holder(gate))
    monkeypatch.setattr(proc, 'terminate_tree', terminate_tree)
    monkeypatch.setattr(quota, 'preflight', lambda args, env=None: (env, None))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'poll_event', lambda: None)
    monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
    monkeypatch.setattr(ui, '_note_failure', lambda *a, **k: None)
    assert ui.run_with_progress(['x'], [], 'label', timeout=30) == (None, False)
    assert killed == [4242]


# 2337-4: a group probe that fails with PermissionError must not escape terminate_tree

def test_terminate_tree_survives_a_permission_error_on_the_group_probe(monkeypatch):
    killed = []

    def killpg(pgid, sig):
        if sig == 0:
            raise PermissionError(1, 'denied')
        killed.append((pgid, sig))
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(os, 'killpg', killpg, raising=False)
    proc.terminate_tree(_Leader(), 4242)
    assert killed == [(4242, 15), (4242, 9)]


# 2339-4: a successful drift init closes both pipes

def test_drift_init_closes_both_pipes_on_success(drift, monkeypatch, tmp_path):
    out = io.BytesIO(b'{"type":"system","subtype":"init","tools":[]}\n')
    err = io.BytesIO()
    leader = _Leader()
    leader.stdin, leader.stdout, leader.stderr = io.BytesIO(), out, err
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: leader)
    init = drift._init('claude', str(tmp_path), [], 1)
    assert init and init['subtype'] == 'init'
    assert out.closed and err.closed


# 2339-11: DEL, C1 and U+2028 are rejected like other control characters in the account label

@pytest.mark.parametrize('label', ['a\x7fb', 'a b', 'a\x85b'])
def test_inject_launch_rejects_del_and_line_separators_in_the_account_label(label):
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_inject_launch(None, {'account': label})


# 2337-9: open_graph reports failure when no browser took the file

def test_open_graph_reports_failure_when_no_browser_opens(tmp_path, monkeypatch):
    path = tmp_path / 'graph.html'
    path.write_text('x', encoding='utf-8')
    monkeypatch.delattr(os, 'startfile', raising=False)
    monkeypatch.setattr(webbrowser, 'open', lambda url: False)
    ok, err = connections.open_graph(str(path))
    assert ok is False and err


# 2345-12: a repo at the drive root or filesystem root owns its files

def test_cluster_of_names_a_repo_at_the_filesystem_root(tmp_path):
    top = os.path.abspath(os.sep)
    path = os.path.join(top, 'x', 'y')
    assert connections._cluster_of(path, str(tmp_path), [top]) == top


# 2345-9: a repo path that differs only in case still marks its directory as a repo

@pytest.mark.skipif(os.name != 'nt', reason='Windows names differ only in case')
def test_build_hierarchy_marks_a_repo_whose_path_differs_only_in_case(tmp_path, monkeypatch):
    (tmp_path / 'outer' / 'inner').mkdir(parents=True)
    (tmp_path / 'outer' / 'inner' / 'a.py').write_text('x = 1\n', encoding='utf-8')
    upper = os.path.join(os.path.abspath(tmp_path), 'OUTER', 'INNER')
    monkeypatch.setattr(connections, '_discover_repos', lambda root, pf: [upper])
    g = connections.build_hierarchy(str(tmp_path), force=True)
    node = next(n for n in g['nodes'] if n['id'] == 'dir:outer/inner')
    assert node['type'] == 'repo'
