"""fyq680: _no_userinfo drops the user:secret of a schemeless scp-style remote
(Qwen T-2492 F1); the plain `git@host:path` form stays as it is (pinned)."""
from claude_sessions import claude_md


def test_a_scp_style_remote_password_is_not_kept():
    secret = 'RaNd0mToKeN' + '4242'
    out = claude_md._no_userinfo('deploy_bot:' + secret + '@gitlab.example.invalid:grp/proj.git')
    assert secret not in out
    assert out == 'gitlab.example.invalid:grp/proj.git'


def test_a_scp_style_remote_without_a_password_is_unchanged():
    url = 'git@example.invalid:owner/repo.git'
    assert claude_md._no_userinfo(url) == url
