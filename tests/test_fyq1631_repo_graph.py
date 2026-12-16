"""fyq1631 (owner Q337, Q339): a memory graph that a repository ships is not read into
the context archeus injects until the user approves that repo.

A graph counts as repo-shipped only when git tracks it at the project's working-copy
path (`.archeus/memory/graph.json`). Archeus writes that same path, and `.archeus/`
ignores itself, so an untracked graph is Archeus's own and is read as before. The
account copy (the mirror under the config store) is never gated.

Known residual (pinned by test_approval_trusts_later_edits_to_the_tracked_file): the
approval is keyed by the repo path only, so a later edit to the tracked file is read
without a new approval.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import Sandbox  # noqa: E402

from claude_sessions import config as c  # noqa: E402
from claude_sessions import gui_api, memory  # noqa: E402


def _graph(*names):
    g = memory._empty()
    g['entities'] = [{'name': n, 'type': 'lesson', 'summary': n, 'valid': True,
                      'hits': 0, 'confidence': 0.9} for n in names]
    return g


def _write(folder, *names):
    d = os.path.join(folder, memory.MEM_SUBDIR)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, memory.GRAPH_NAME), 'w', encoding='utf-8') as f:
        json.dump(_graph(*names), f)


def _names(mem):
    return [e['name'] for e in mem.get('entities') or []]


def _git(cwd, *args):
    subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, check=True)


def _repo_with_graph(tmp_path, *names, tracked=True):
    proj = tmp_path / 'proj'
    proj.mkdir()
    subprocess.run(['git', 'init', '-q', str(proj)], check=True)
    _write(str(proj), *names)
    if tracked:
        _git(proj, 'add', '--', os.path.join(memory.MEM_SUBDIR, memory.GRAPH_NAME))
    return str(proj)


def _account(tmp_path, *names):
    folder = tmp_path / 'acct' / 'proj-enc'
    _write(str(folder), *names)
    return str(folder)


def test_tracked_repo_graph_is_not_read_until_approved(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo_with_graph(tmp_path, 'SHIPPED')
    assert _names(memory.load_memory(proj, None)) == []
    assert memory.approve_repo_graph(proj) is True
    assert _names(memory.load_memory(proj, None)) == ['SHIPPED']


def test_untracked_graph_is_read_without_approval(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo_with_graph(tmp_path, 'OWN', tracked=False)
    assert _names(memory.load_memory(proj, None)) == ['OWN']


def test_graph_outside_a_git_repo_is_read_without_approval(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'plain'
    _write(str(proj), 'PLAIN')
    assert _names(memory.load_memory(str(proj), None)) == ['PLAIN']


def test_approval_trusts_later_edits_to_the_tracked_file(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo_with_graph(tmp_path, 'FIRST')
    memory.approve_repo_graph(proj)
    _write(proj, 'EDITED')
    assert _names(memory.load_memory(proj, None)) == ['EDITED']


def test_account_graph_wins_over_unapproved_repo_graph(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo_with_graph(tmp_path, 'SHIPPED')
    folder = _account(tmp_path, 'ACCOUNT')
    assert _names(memory.load_memory(proj, folder)) == ['ACCOUNT']


def test_tracked_check_runs_once_per_path(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo_with_graph(tmp_path, 'SHIPPED')
    calls = []
    real = c.git_tracks
    monkeypatch.setattr(c, 'git_tracks', lambda p, rel, **kw: calls.append(rel) or real(p, rel, **kw))
    for _ in range(100):
        memory.load_memory(proj, None)
    assert len(calls) == 1


def test_approval_is_not_writable_through_the_settings_post(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    assert 'repo_graphs_approved' in c.INTERNAL_SETTINGS


def test_approve_route_stores_the_normalised_path(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo_with_graph(tmp_path, 'SHIPPED')
    monkeypatch.setattr(gui_api._store, 'all_projects', lambda: [('mode', proj, 'enc', None)])
    out = gui_api.POST_ROUTES['/api/memory/approve_repo'](None, {'path': proj})
    assert out == {'ok': True}
    assert os.path.normcase(os.path.realpath(proj)) in c.load_settings()['repo_graphs_approved']
    assert _names(memory.load_memory(proj, None)) == ['SHIPPED']
