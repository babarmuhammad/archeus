"""fyq683: _no_userinfo keeps the secret of a scp-style remote whose user part
urlsplit reads as a scheme (`user:secret@host:path`). Plain `git@host:path`,
ssh:// and https:// forms keep their existing handling."""
from claude_sessions import claude_md


def test_scp_user_colon_secret_with_bare_repo_is_not_kept():
    out = claude_md._no_userinfo('user:Sekr3tPw@host:repo.git')
    assert 'Sekr3tPw' not in out
    assert out == 'host:repo.git'


def test_scp_user_colon_secret_with_nested_path_is_not_kept():
    out = claude_md._no_userinfo('user:Sekr3tPw@host:path/to/repo.git')
    assert 'Sekr3tPw' not in out
    assert out == 'host:path/to/repo.git'


def test_https_userinfo_is_still_stripped():
    assert claude_md._no_userinfo('https://user:Sekr3tPw@host/x.git') == 'https://host/x.git'


def test_plain_scp_git_user_stays_intact():
    assert claude_md._no_userinfo('git@host:repo.git') == 'git@host:repo.git'


def test_ssh_userinfo_is_stripped_like_https():
    assert claude_md._no_userinfo('ssh://git@host/x.git') == 'ssh://host/x.git'


def test_colon_in_path_without_at_stays_intact():
    assert claude_md._no_userinfo('host:path/with:colon.git') == 'host:path/with:colon.git'
