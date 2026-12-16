"""fyq1636 (owner Q357): a refresh never overwrites a git-tracked memory graph.

A tracked `.archeus/memory/graph.json` is the repository's shipped copy. save_memory
writes the untracked account copy instead, and load_memory reads that copy first, so a
refresh shows at once and the shipped file stays byte-identical. The fyq1631 approval
still decides whether the shipped copy is read when no account copy exists.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from harness import Sandbox  # noqa: E402

from claude_sessions import memory  # noqa: E402
from claude_sessions import diffview  # noqa: E402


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


def _repo(tmp_path, *names):
    proj = tmp_path / 'proj'
    proj.mkdir()
    subprocess.run(['git', 'init', '-q', str(proj)], check=True)
    _write(str(proj), *names)
    subprocess.run(['git', '-C', str(proj), 'add', '--',
                    os.path.join(memory.MEM_SUBDIR, memory.GRAPH_NAME)], check=True)
    return str(proj)


def _folder(tmp_path):
    f = tmp_path / 'acct' / 'proj-enc'
    f.mkdir(parents=True)
    return str(f)


def _shipped(proj):
    with open(os.path.join(proj, memory.MEM_SUBDIR, memory.GRAPH_NAME), 'rb') as f:
        return f.read()


def test_approved_shipped_graph_is_not_overwritten_by_a_refresh(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo(tmp_path, 'SHIPPED')
    folder = _folder(tmp_path)
    memory.approve_repo_graph(proj)
    before = _shipped(proj)
    assert memory.save_memory(proj, folder, _graph('REFRESHED')) is True
    assert _shipped(proj) == before
    assert _names(memory.load_memory(proj, folder)) == ['REFRESHED']


def test_unapproved_shipped_graph_is_never_written_and_seeds_no_account_copy(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo(tmp_path, 'SHIPPED')
    folder = _folder(tmp_path)
    before = _shipped(proj)
    assert memory.save_memory(proj, folder, _graph('REFRESHED')) is False
    assert _shipped(proj) == before
    assert not os.path.exists(os.path.join(folder, memory.MEM_SUBDIR, memory.GRAPH_NAME))


def test_unapproved_shipped_graph_without_account_copy_is_not_read_nor_snapshotted(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo(tmp_path, 'SHIPPED')
    folder = _folder(tmp_path)
    recorded = []
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: recorded.append(a))
    assert _names(memory.load_memory(proj, folder)) == []
    assert memory.save_memory(proj, folder, _graph()) is False
    assert recorded == []


def test_shipped_graph_with_no_account_folder_is_left_alone(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = _repo(tmp_path, 'SHIPPED')
    memory.approve_repo_graph(proj)
    before = _shipped(proj)
    assert memory.save_memory(proj, None, _graph('REFRESHED')) is False
    assert _shipped(proj) == before


def test_untracked_graph_is_still_written_to_both_copies(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'proj'
    proj.mkdir()
    folder = _folder(tmp_path)
    assert memory.save_memory(str(proj), folder, _graph('BOTH')) is True
    for d in (str(proj), folder):
        with open(os.path.join(d, memory.MEM_SUBDIR, memory.GRAPH_NAME), encoding='utf-8') as f:
            assert _names(json.load(f)) == ['BOTH']


def _fn_body(src, head):
    start = src.index(head)
    return src[start:src.index('\n}', start)]


def test_convapprove_redraws_the_global_md_page_not_only_the_card():
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'claude_sessions', 'web', 'app.js'), encoding='utf-8').read()
    body = _fn_body(src, 'async function convApprove(text)')
    assert "drawPage('globalmd')" in body
    assert 'drawConv()' not in body


def test_memory_page_has_an_approve_control_for_a_shipped_graph():
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'claude_sessions', 'web', 'app.js'), encoding='utf-8').read()
    assert '/api/memory/approve_repo' in src
    assert 'Read the memory graph this repository ships' in src


def test_conventions_never_promotes_an_unapproved_shipped_graph(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    from claude_sessions import config as c, conventions, gui
    proj = _repo(tmp_path, 'SHIPPED')
    monkeypatch.setattr(gui, 'list_projects', lambda: [{'encoded': 'proj-enc', 'path': proj}])
    monkeypatch.setattr(c, 'all_config_dirs', lambda: [])
    assert [g for _enc, g, _p, _f in conventions._iter_project_graphs()] == []


def test_unknown_git_answer_fails_closed_and_is_asked_again(monkeypatch, tmp_path):
    from claude_sessions import config as c, proc
    Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'plain'
    _write(str(proj), 'OWN')
    monkeypatch.setattr(proc, 'run', lambda *a, **k: None)     # git missing or timed out
    assert _names(memory.load_memory(str(proj), None)) == []
    assert str(proj) not in str(memory._repo_tracked)
    monkeypatch.undo()
    assert _names(memory.load_memory(str(proj), None)) == ['OWN']
    assert c.git_tracks(str(proj), 'x', unknown=None) is False


def test_save_scan_and_dismissal_never_overwrite_a_shipped_graph(monkeypatch, tmp_path):
    from claude_sessions import brief
    Sandbox(monkeypatch, tmp_path)
    proj = _repo(tmp_path, 'SHIPPED')
    folder = _folder(tmp_path)
    before = _shipped(proj)
    memory.approve_repo_graph(proj)
    brief.save_scan(proj, folder, [{'kind': 'idea', 'text': 'Scanned finding one'}])
    brief.dismiss_scan_item(proj, folder, 'Scanned finding one')
    assert _shipped(proj) == before
    rec = memory.load_memory(proj, folder)[brief.SCAN_KEY]
    assert 'Scanned finding one' in rec['dismissed']


def test_unapproved_shipped_graph_refuses_a_scan_save_instead_of_seeding(monkeypatch, tmp_path):
    from claude_sessions import brief
    Sandbox(monkeypatch, tmp_path)
    proj = _repo(tmp_path, 'SHIPPED')
    folder = _folder(tmp_path)
    before = _shipped(proj)
    try:
        brief.save_scan(proj, folder, [{'kind': 'idea', 'text': 'Scanned finding two'}])
        raise AssertionError('save_scan must refuse an unapproved shipped graph')
    except RuntimeError:
        pass
    assert _shipped(proj) == before
    assert not os.path.exists(os.path.join(folder, memory.MEM_SUBDIR, memory.GRAPH_NAME))


def _rc(code, stderr=''):
    return lambda *a, **k: subprocess.CompletedProcess(a[0], code, '', stderr)


def test_git_error_other_than_unmatched_is_unknown_not_untracked(monkeypatch, tmp_path):
    # fyq1644: exit 1 is "path not tracked"; any other failure (unreadable index, unsafe
    # repository) is unknown, so a tracked shipped graph is not read or overwritten
    Sandbox(monkeypatch, tmp_path)
    from claude_sessions import config as c, proc
    proj = _repo(tmp_path, 'SHIPPED')
    monkeypatch.setattr(proc, 'run', _rc(128, 'fatal: detected dubious ownership'))
    assert c.git_tracks(proj, 'x', unknown=None) is None
    assert memory._repo_graph_tracked(proj) is True
    assert memory._repo_key(proj) not in memory._repo_tracked
    monkeypatch.setattr(proc, 'run', _rc(1))
    assert c.git_tracks(proj, 'x', unknown=None) is False


def test_not_a_git_repo_is_untracked(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    from claude_sessions import config as c, proc
    monkeypatch.setattr(proc, 'run', _rc(128, 'fatal: not a git repository (or any of the parent directories): .git'))
    assert c.git_tracks(str(tmp_path), 'x', unknown=None) is False


def test_empty_account_graph_still_stops_the_approved_shipped_lessons(monkeypatch, tmp_path):
    # fyq1644: an account graph that parses but holds no entities is the live graph, so
    # lessons the owner emptied out of it must not come back from the shipped copy
    sb = Sandbox(monkeypatch, tmp_path)
    from claude_sessions import gui, conventions
    proj = _repo(tmp_path, 'SHIPPED')
    memory.approve_repo_graph(proj)
    _write(str(sb.projects / 'proj-enc'))
    monkeypatch.setattr(gui, 'list_projects', lambda: [{'encoded': 'proj-enc', 'path': proj}])
    names = [_names(g) for _e, g, _p, _f in conventions._iter_project_graphs()]
    assert ['SHIPPED'] not in names


def test_approved_shipped_only_lessons_pin_into_the_account_folder(monkeypatch, tmp_path):
    # fyq1644: with no account graph the pin target is the resolved account folder; the
    # shipped directory is never written (fyq1636)
    sb = Sandbox(monkeypatch, tmp_path)
    from claude_sessions import gui, conventions
    proj = _repo(tmp_path, 'SHIPPED')
    memory.approve_repo_graph(proj)
    monkeypatch.setattr(gui, 'list_projects', lambda: [{'encoded': 'proj-enc', 'path': proj}])
    targets = [(_names(g), f) for _e, g, _p, f in conventions._iter_project_graphs()]
    assert targets == [(['SHIPPED'], str(sb.projects / 'proj-enc'))]


def test_restore_compares_and_undoes_against_the_live_account_graph(monkeypatch, tmp_path):
    # fyq1644: a snapshot equal to the shipped graph is restored into the account copy
    # (not reported as "already at that version"), and the undo keeps the live account text
    Sandbox(monkeypatch, tmp_path)
    proj = _repo(tmp_path, 'SHIPPED')
    memory.approve_repo_graph(proj)
    folder = _folder(tmp_path)
    _write(folder, 'ACCOUNT')
    shipped = _shipped(proj).decode('utf-8')
    account = open(os.path.join(folder, memory.MEM_SUBDIR, memory.GRAPH_NAME), encoding='utf-8').read()
    diffview.record(proj, folder, 'memory_graph', shipped, account)
    ts = diffview.versions(proj, folder, 'memory_graph')[0]['ts']
    ok, msg = diffview.restore(proj, folder, 'memory_graph', ts)
    assert ok, msg
    assert _names(memory.load_memory(proj, folder)) == ['SHIPPED']
    assert _shipped(proj) == shipped.encode('utf-8')
    undo = diffview.versions(proj, folder, 'memory_graph')[0]['ts']
    assert _names(json.loads(diffview.read_version(proj, folder, 'memory_graph', undo))) == ['ACCOUNT']


def test_statusline_shows_and_caches_the_live_account_graph(monkeypatch, tmp_path):
    # fyq1644: after a refresh wrote the account copy of an approved shipped graph, the
    # statusline shows that copy, not the shipped one (its cache follows the selected file)
    sb = Sandbox(monkeypatch, tmp_path)
    from claude_sessions import statusline
    from claude_sessions.paths import encode_component
    proj = _repo(tmp_path, 'SHIPPED')
    memory.approve_repo_graph(proj)
    folder = os.path.join(str(sb.projects), encode_component(proj))
    _write(folder, 'ACCOUNT1')
    assert _names(statusline._load(proj)) == ['ACCOUNT1']
    memory.save_memory(proj, folder, _graph('ACCOUNT2'))
    assert _names(statusline._load(proj)) == ['ACCOUNT2']
