"""T-1742: gap probes for claude_sessions/workspace.py, branches no existing test pins.

Source at worktree tip (line numbers are this worktree's):
1. workspace.py:222-228  save_manifest: a deleted project dir is recreated by makedirs
                          and the folder fallback never runs -> strict xfail
                          -> test_deleted_working_dir_falls_back_to_folder
2. workspace.py:462-470  update_manifest: a writable project takes the manifest; the
                          folder under proj_folder is never created
                          -> test_writable_project_keeps_manifest_out_of_folder
3. workspace.py:202      load_manifest: a UTF-8 BOM makes json invalid -> strict xfail
                          -> test_bom_manifest_loads_instead_of_corrupt
4. workspace.py:571 (via _last_gen) and 203-205: a non-dict operations value raises in
                          status instead of reporting safe_to_launch False
                          -> strict xfail -> test_wrong_typed_operations_do_not_crash_status
5. workspace.py:462-464  update_manifest on a newer schema returns None and leaves the
                          bytes alone -> test_newer_schema_is_not_rewritten_by_update
6. workspace.py:202-212, 466  update_manifest over a corrupt file replaces it and never
                          persists the _corrupt sentinel -> test_corrupt_file_replaced_without_sentinel
7. workspace.py:340-400  _gather_live: sessions deduped by id across folders, internal and
                          non-jsonl skipped, first/last/range_days from mtimes
                          -> test_sessions_counted_once_by_id_skipping_internal_and_non_jsonl
8. workspace.py:153-159, 196  a trailing-separator project path reads the same manifest
                          -> test_trailing_separator_reads_the_same_manifest
9. workspace.py:667      conflicts check: README must be strictly newer than CLAUDE.md
                          -> test_conflicts_needs_readme_strictly_newer

Seams: _gather_live is stubbed for the update and status tests. The real one runs only in
probe 7, with repos._git, claude_md.resolve_memory_files, mcp._mcp_ready and
sessions.project_session_folders / is_internal_session patched. Every path is under
tmp_path. No subprocess, no network, no real home directory.
"""

import json
import os

import pytest

from claude_sessions import claude_md, mcp, repos
from claude_sessions import sessions as _sessions
from claude_sessions import workspace

T0 = 1_700_000_000
DAY = 86400


def _manifest_path(root):
    return os.path.join(str(root), workspace.MANIFEST_DIR, workspace.MANIFEST_NAME)


def _put(root, data):
    p = _manifest_path(root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(data if isinstance(data, bytes) else json.dumps(data).encode('utf-8'))
    return p


def _live(**over):
    live = {
        'repo': {'head_sha': '', 'head_short': '', 'branch': ''},
        'file_hashes': {}, 'claude_md_files': [],
        'sessions': {'analyzed_count': 0, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [], 'mcp_ready': False, 'claim_conflicts': None,
    }
    live.update(over)
    return live


@pytest.fixture
def stub_live(monkeypatch):
    monkeypatch.setattr(workspace, '_gather_live', lambda project, folder: _live())


def test_deleted_working_dir_falls_back_to_folder(tmp_path, stub_live):
    gone = tmp_path / 'gone'
    folder = tmp_path / 'folder'
    m = workspace._empty_manifest()
    assert workspace.save_manifest(str(gone), m, str(folder)) is True
    assert not gone.exists()
    assert os.path.isfile(_manifest_path(folder))


def test_writable_project_keeps_manifest_out_of_folder(tmp_path, stub_live):
    project = tmp_path / 'project'
    folder = tmp_path / 'folder'
    project.mkdir()
    got = workspace.update_manifest(str(project), str(folder), 'scaffold')
    assert got is not None
    assert os.path.isfile(_manifest_path(project))
    assert not os.path.exists(os.path.join(str(folder), workspace.MANIFEST_DIR))


def test_bom_manifest_loads_instead_of_corrupt(tmp_path):
    body = json.dumps({'schema_version': workspace.SCHEMA_VERSION, 'freshness_score': 77})
    _put(tmp_path, b'\xef\xbb\xbf' + body.encode('utf-8'))
    got = workspace.load_manifest(str(tmp_path))
    assert not got.get('_corrupt')
    assert got['freshness_score'] == 77


def test_wrong_typed_operations_do_not_crash_status(tmp_path, stub_live):
    _put(tmp_path, {'schema_version': workspace.SCHEMA_VERSION, 'operations': []})
    _m, _live_facts, _checks, _score, safe = workspace.compute_status(str(tmp_path), None)
    assert safe is False


def test_newer_schema_is_not_rewritten_by_update(tmp_path):
    p = _put(tmp_path, {'schema_version': workspace.SCHEMA_VERSION + 98, 'keep': 'me'})
    before = open(p, 'rb').read()
    assert workspace.update_manifest(str(tmp_path), None, 'scaffold') is None
    assert open(p, 'rb').read() == before


def test_corrupt_file_replaced_without_sentinel(tmp_path, stub_live):
    p = _put(tmp_path, b'{not json')
    got = workspace.update_manifest(str(tmp_path), None, 'scaffold')
    assert got is not None and not got.get('_corrupt')
    saved = json.load(open(p, encoding='utf-8'))
    assert '_corrupt' not in saved
    assert saved['schema_version'] == workspace.SCHEMA_VERSION


def test_sessions_counted_once_by_id_skipping_internal_and_non_jsonl(tmp_path, monkeypatch):
    f1, f2 = tmp_path / 'one', tmp_path / 'two'
    f1.mkdir()
    f2.mkdir()
    files = {
        f1: {'a.jsonl': T0, 'b.jsonl': T0 + DAY, 'notes.txt': T0 + 5 * DAY},
        f2: {'a.jsonl': T0 + 10 * DAY, 'c.jsonl': T0 + 2 * DAY},
    }
    for folder, entries in files.items():
        for name, mt in entries.items():
            p = folder / name
            p.write_text('{}', encoding='utf-8')
            os.utime(p, (mt, mt))
    monkeypatch.setattr(_sessions, 'project_session_folders', lambda pf: [str(f1), str(f2)])
    monkeypatch.setattr(_sessions, 'is_internal_session',
                        lambda p: os.path.basename(p) == 'b.jsonl')
    monkeypatch.setattr(repos, '_git', lambda args, path: '')
    monkeypatch.setattr(claude_md, 'resolve_memory_files', lambda p: [])
    monkeypatch.setattr(mcp, '_mcp_ready', False)
    project = tmp_path / 'project'
    project.mkdir()
    sess = workspace._gather_live(str(project), str(tmp_path / 'proj'))['sessions']
    assert sess['analyzed_count'] == 2
    assert sess['first_ts'] == T0
    assert sess['last_ts'] == T0 + 2 * DAY
    assert sess['range_days'] == 2.0


def test_trailing_separator_reads_the_same_manifest(tmp_path):
    _put(tmp_path, {'schema_version': workspace.SCHEMA_VERSION, 'freshness_score': 42})
    plain = workspace.load_manifest(str(tmp_path))
    trailing = workspace.load_manifest(os.path.join(str(tmp_path), ''))
    assert not plain.get('_corrupt') and not trailing.get('_corrupt')
    assert trailing['freshness_score'] == plain['freshness_score'] == 42


@pytest.mark.parametrize('readme_mtime, state', [
    (1000.0, 'fresh'),
    (999.0, 'fresh'),
    (1001.0, 'stale'),
])
def test_conflicts_needs_readme_strictly_newer(tmp_path, readme_mtime, state):
    md = tmp_path / 'CLAUDE.md'
    md.write_text('# notes\n', encoding='utf-8')
    os.utime(md, (1000, 1000))
    live = _live(
        file_hashes={'README.md': {'exists': True, 'sha256': '', 'size': 1,
                                   'mtime': readme_mtime}},
        claude_md_files=[{'label': 'project', 'path': str(md), 'exists': True,
                          'sha256': '', 'mtime': 1000.0}],
        mcp_ready=True)
    checks, _score, _safe = workspace._evaluate(workspace._empty_manifest(), live)
    got = next(c for c in checks if c['name'] == 'conflicts')
    assert got['state'] == state
