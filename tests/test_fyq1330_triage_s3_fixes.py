"""fyq1330 (triage r64-1310 F5/F6/F2, r64-1311 F2/F3): S3 fixes on the repo walk cache,
the statusline account row and the connections graph. OWNER pins are strict xfails."""
import os

import pytest

from claude_sessions import agents
from claude_sessions import config as cfg
from claude_sessions import connections
from claude_sessions import memory
from claude_sessions import proc
from claude_sessions import repos
from claude_sessions import rotate
from claude_sessions import statusline


def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    os.makedirs(str(tmp_path / 'cfg'), exist_ok=True)


def _repo(path):
    os.makedirs(os.path.join(path, '.git'))
    with open(os.path.join(path, '.git', 'index'), 'wb') as f:
        f.write(b'x')
    return path


def test_state_is_not_fresh_when_the_cache_save_is_skipped(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    monkeypatch.setattr(repos, '_fields',
                        lambda repo: {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': 'abc'})
    repo = str(tmp_path / 'r')
    os.makedirs(repo)
    with proc.file_lock(repos._cache_file() + '.lock', wait=1.0):
        out = repos.state(repo)
    assert out['stale'] is True


def test_save_cache_reports_false_when_the_lock_is_busy(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    with proc.file_lock(repos._cache_file() + '.lock', wait=1.0):
        assert repos._save_cache({'repos': {}, 'roots': {}}) is False
    assert repos._save_cache({'repos': {}, 'roots': {}}) is True


def test_rotation_row_names_the_account_the_offer_moves_to(tmp_path, monkeypatch):
    monkeypatch.setattr(statusline, '_live_pct', lambda data: 99.0)
    monkeypatch.setattr(rotate, 'enabled', lambda: True)
    monkeypatch.setattr(rotate, 'threshold', lambda: 95)
    monkeypatch.setattr(rotate, 'next_account', lambda exclude=None: 'acct-c' if exclude else 'acct-b')
    monkeypatch.setattr(rotate, 'name_of', lambda acct: acct)
    monkeypatch.setattr(rotate, 'hands_off', lambda: True)
    monkeypatch.setattr(rotate, 'recently_offered', lambda sid: False)
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: (True, 'continued on acct-c'))
    transcript = str(tmp_path / 'cfg-a' / 'projects' / 'p' / 's.jsonl')
    row = statusline.plain(statusline._rotate_bit(
        {'session_id': 'S1', 'cwd': str(tmp_path), 'transcript_path': transcript}))
    assert 'moving to acct-c' in row
    assert 'acct-b' not in row


def test_entity_named_like_a_group_node_is_not_added(tmp_path, monkeypatch):
    ents = [{'id': 'lessons:', 'name': 'x', 'repo': 'r', 'module': 'm', 'type': 'concept'},
            {'id': 'agents:', 'name': 'y', 'repo': 'r', 'module': 'm', 'type': 'concept'},
            {'id': 'agent:proj:zz', 'name': 'z', 'repo': 'r', 'module': 'm', 'type': 'concept'}]
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: {'entities': ents, 'relations': []})
    monkeypatch.setattr(agents, 'project_agents_dir', lambda p: None)
    monkeypatch.setattr(agents, 'suggest_agents', lambda p, f=None: [])
    nodes = {n['id'] for n in connections.build_memory_hierarchy(str(tmp_path / 'proj'))['nodes']}
    assert not {'lessons:', 'agents:', 'agent:proj:zz'} & nodes


@pytest.mark.xfail(strict=True, reason=(
    'OWNER Q114 (a): a walk cut short caches nothing. Recommend: cache the partial '
    'list with a short lifetime and mark it partial, so the next render reuses it.'))
def test_a_cut_short_roots_walk_is_reused_on_the_next_render(tmp_path, monkeypatch):
    _isolate(monkeypatch, tmp_path)
    parent = tmp_path / 'parent'
    for i in range(400):
        os.makedirs(str(parent / ('d%03d' % i)))
    _repo(str(parent / 'zz' / 'deep' / 'inner' / 'repo'))
    calls = []
    real = repos.find_git_repos
    monkeypatch.setattr(repos, 'find_git_repos', lambda *a, **k: calls.append(1) or real(*a, **k))
    statusline._git_bits(str(parent))
    statusline._git_bits(str(parent))
    assert len(calls) == 1


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: find_subprojects takes no cut_short. Callers that show a silently partial list: '
    'worktrees.py:319, connections.py:152, archeus/core/world/inspection.py:158 and :295. '
    'Recommend: pass cut_short through and show "partial" in the existing note.'))
def test_find_subprojects_reports_a_cut_short_walk(tmp_path):
    for i in range(400):
        os.makedirs(str(tmp_path / ('d%03d' % i)))
    cut = []
    repos.find_subprojects(str(tmp_path), cut_short=cut)
    assert cut
