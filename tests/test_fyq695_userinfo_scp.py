"""fyq695 (T-2511 F1, F2): scp-form remotes lose their credential in every scrubber."""

from claude_sessions import claude_md, codex


def test_claude_md_drops_a_credential_whose_host_is_followed_by_a_slash():
    out = claude_md._no_userinfo('ci_token:S3cretTok@git.internal/repo.git')
    assert 'S3cretTok' not in out


def test_claude_md_drops_a_password_only_credential():
    out = claude_md._no_userinfo(':S3cretTok@git.internal:team/repo.git')
    assert 'S3cretTok' not in out


def test_codex_drops_a_scp_style_credential():
    out = codex._no_userinfo('gitlab_ci_token:S3cretTok@git.internal:team/repo.git')
    assert 'S3cretTok' not in out
