"""Workspace manifest pins from the fyq1236 review (T-2579 F6, F7, F8, F2 residual).

* a git init with no commit is a repository whose HEAD is empty, not one git could not ask
* while git is down the repo row says so instead of "not a git repo"
* file hashes need no git and keep updating while git is down
* a first baseline taken while git is down records no HEAD (OWNER, strict xfail)
"""

import copy
import hashlib
import os
import shutil
import subprocess
import types

import pytest

from claude_sessions import workspace as w

SHA_A = 'a' * 40
README_TEXT = '# the project readme\n'
HASH_A = hashlib.sha256(README_TEXT.encode('utf-8')).hexdigest()
HASH_B = hashlib.sha256(b'the readme, edited').hexdigest()


def _live(**over):
    live = {
        'repo': {'head_sha': SHA_A, 'head_short': SHA_A[:7], 'branch': 'main'},
        'file_hashes': {'README.md': {'exists': True, 'sha256': HASH_A}},
        'claude_md_files': [],
        'sessions': {'analyzed_count': 3, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [],
        'mcp_ready': True,
        'repo_ready': True,
        'claim_conflicts': None,
    }
    live.update(over)
    return live


def _git_down(**over):
    return _live(repo={'head_sha': '', 'head_short': '', 'branch': ''}, repo_ready=False, **over)


@pytest.fixture
def project(tmp_path, monkeypatch):
    proj = tmp_path / 'project'
    proj.mkdir()
    (proj / 'README.md').write_text(README_TEXT, encoding='utf-8')
    (proj / 'CLAUDE.md').write_text('# claude\n', encoding='utf-8')
    monkeypatch.setattr(w._c, 'log', types.SimpleNamespace(exception=lambda *a, **k: None))

    def refresh(live, op):
        monkeypatch.setattr(w, '_gather_live', lambda p, f: copy.deepcopy(live))
        got = w.update_manifest(str(proj), None, op)
        assert got is not None, 'update_manifest failed under the fakes'
        return got

    return proj, refresh


@pytest.mark.skipif(shutil.which('git') is None, reason='git not on PATH')
def test_git_head_of_a_repo_with_no_commit_is_the_empty_answer(tmp_path):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    assert w._git_head(str(tmp_path)) == ('', '', '')


def test_repo_row_says_git_not_read_when_git_was_not_asked(project):
    _proj, refresh = project
    got = refresh(_git_down(), 'memory')
    repo = [c for c in got['validation']['checks'] if c['name'] == 'repo'][0]
    assert repo['applicable'] is False
    assert repo['detail'] != 'not a git repo'


def test_file_hashes_follow_the_disk_while_git_is_down(project):
    _proj, refresh = project
    refresh(_live(), 'scaffold')
    got = refresh(_git_down(file_hashes={'README.md': {'exists': True, 'sha256': HASH_B}}), 'memory')
    assert got['file_hashes']['README.md']['sha256'] == HASH_B
    assert got['repo']['head_sha'] == SHA_A


@pytest.mark.xfail(strict=True, reason='OWNER: a first baseline taken while git is down stores '
                   'head_at_gen "", which reads as "matches repo" (T-2579 F2 residual). Omitting '
                   'the key alone would make every non-repo project stale, because proc.git gives '
                   'None for both "not a repo" and "git down". Recommend proc.git tell those apart '
                   'first, then drop the key while git is down')
def test_first_baseline_with_git_down_records_no_head(project):
    _proj, refresh = project
    got = refresh(_git_down(), 'scaffold')
    assert 'head_at_gen' not in got['baseline']
