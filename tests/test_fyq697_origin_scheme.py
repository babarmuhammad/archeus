"""fyq697: a credential in an origin must not reach CLAUDE.md, whatever the
prefix in front of `user:secret@` (Qwen T-2519 F2, F6)."""
import pytest

from claude_sessions import claude_md


@pytest.mark.parametrize('url, secret', [
    ('user://tok=en/x@host:path', 'tok=en/x'),
    ('user:p@ss@host:group/repo.git', 'p@ss'),
    ('_x://user:pw@host:p', 'pw'),
    ('user:tok/en@host:path', 'tok/en'),
])
def test_a_credential_behind_a_non_scheme_prefix_is_not_kept(url, secret):
    assert secret not in claude_md._no_userinfo(url)
