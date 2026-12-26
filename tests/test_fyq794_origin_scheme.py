"""fyq794 T-2521 F2: _no_userinfo drops the user:secret only for the scp form. Any other
scheme (svn, git+https, uppercase HTTPS) must keep its URL head, and the secret must go."""
import pytest

from claude_sessions import claude_md


@pytest.mark.parametrize('url, want', [
    ('svn://host/repo/trunk@123:latest', 'svn://host/repo/trunk@123:latest'),
    ('git+https://user:tok@host:8080/x', 'git+https://host:8080/x'),
    ('HTTPS://user:tok@host:8080/x', 'https://host:8080/x'),
])
def test_a_scheme_url_keeps_its_head_and_loses_its_userinfo(url, want):
    out = claude_md._no_userinfo(url)
    assert out == want
    assert 'tok' not in out
