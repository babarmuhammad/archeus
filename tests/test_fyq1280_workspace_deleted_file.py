"""pv20-fyq1280 (T-2633 #3, triage R62-a): a file deleted from disk must not come back
from the prior manifest while git is down. In a folder that is not a git repo git_down
is always True, so the keep-prior branch of update_manifest resurrected an
IMPORTANT_FILES entry with exists True. The prior entry now survives only while the
file is still on disk (os.path.lexists).
"""
import copy
import types

import pytest

from claude_sessions import workspace as w

README_TEXT = '# the project readme\n'


@pytest.fixture
def home(tmp_path, monkeypatch):
    archeus = tmp_path / 'archeus-home'
    claude = tmp_path / 'claude-config'
    archeus.mkdir()
    claude.mkdir()
    monkeypatch.setenv('ARCHEUS_HOME', str(archeus))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(claude))
    monkeypatch.setattr(w._c, 'log', types.SimpleNamespace(exception=lambda *a, **k: None))
    return tmp_path


def _git_down_live(file_hashes):
    return {
        'repo': {'head_sha': '', 'head_short': '', 'branch': ''},
        'file_hashes': file_hashes,
        'claude_md_files': [],
        'sessions': {'analyzed_count': 0, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [],
        'mcp_ready': True,
        'repo_ready': False,
        'claim_conflicts': None,
    }


def test_deleted_file_in_a_non_repo_folder_is_not_resurrected(home):
    proj = home / 'plain-folder'
    proj.mkdir()
    readme = proj / 'README.md'
    readme.write_text(README_TEXT, encoding='utf-8')

    first = w.update_manifest(str(proj), None, 'scaffold')
    assert first is not None
    assert first['file_hashes']['README.md']['exists'] is True

    readme.unlink()
    second = w.update_manifest(str(proj), None, 'memory')
    assert second is not None
    assert second['file_hashes']['README.md']['exists'] is False
    assert second['file_hashes']['README.md']['sha256'] == ''


def test_git_down_with_the_file_present_keeps_the_prior_entry(home, monkeypatch):
    proj = home / 'project'
    proj.mkdir()
    (proj / 'README.md').write_text(README_TEXT, encoding='utf-8')
    prior = {'README.md': {'exists': True, 'sha256': 'a' * 64, 'size': 5, 'mtime': 1.0}}

    monkeypatch.setattr(w, '_gather_live', lambda p, f: _git_down_live(prior))
    w.update_manifest(str(proj), None, 'scaffold')

    unreadable = {'README.md': {'exists': True, 'sha256': '', 'size': 5, 'mtime': 2.0}}
    monkeypatch.setattr(w, '_gather_live', lambda p, f: copy.deepcopy(_git_down_live(unreadable)))
    got = w.update_manifest(str(proj), None, 'memory')
    assert got['file_hashes']['README.md']['exists'] is True
    assert got['file_hashes']['README.md']['sha256'] == 'a' * 64
