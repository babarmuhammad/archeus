"""PROPOSED-207-5: _no_userinfo strips only the netloc credential. A token in
the query string (or a path token) still reaches the CLAUDE.md text."""
import subprocess

import pytest

from claude_sessions import claude_md


@pytest.fixture(autouse=True)
def homes(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-home'))


def _repo(path, origin):
    path.mkdir(parents=True)
    subprocess.run(['git', 'init', '-q'], cwd=str(path), check=True)
    subprocess.run(['git', 'remote', 'add', 'origin', origin], cwd=str(path), check=True)
    return str(path)


def test_query_token_is_not_kept_in_origin():
    secret = 'qsecret' + '90317'
    url = 'https://example.invalid/owner/repo.git?access_token=' + secret
    assert secret not in claude_md._no_userinfo(url)


def test_path_token_is_not_kept_in_origin():
    secret = 'ghp_' + 'a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8'
    url = 'https://example.invalid/' + secret + '/repo.git'
    assert secret not in claude_md._no_userinfo(url)


def test_query_token_stays_out_of_the_written_context(tmp_path):
    secret = 'qsecret' + '90318'
    origin = 'https://example.invalid/owner/repo.git?token=' + secret
    project = _repo(tmp_path / 'proj', origin)
    assert secret not in claude_md._build_ai_context(project, None)


def test_plain_origin_is_unchanged():
    url = 'https://example.invalid/owner/repo.git'
    assert claude_md._no_userinfo(url) == url
    assert claude_md._no_userinfo('git@example.invalid:owner/repo.git') == 'git@example.invalid:owner/repo.git'
