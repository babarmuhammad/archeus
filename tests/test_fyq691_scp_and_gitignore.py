"""fyq691 (T-2509 F1/F6).

F1: an scp-style remote whose password contains `/` keeps the password.
F6: a dangling `.archeus/.gitignore` link is replaced by the marker, the link's
target is still never written.
"""
import os

import pytest

from claude_sessions import claude_md, config


def test_an_scp_remote_password_containing_a_slash_is_not_kept():
    out = claude_md._no_userinfo('a$b:pw/x@gitlab.example.invalid:grp/proj.git')
    assert 'pw' not in out and 'x@' not in out
    assert out == 'gitlab.example.invalid:grp/proj.git'


def test_a_scheme_url_with_an_at_in_its_path_keeps_its_host():
    out = claude_md._no_userinfo('https://example.invalid/a:b@c:d')
    assert out.startswith('https://example.invalid/')


def test_a_dangling_gitignore_link_is_replaced_by_the_marker(tmp_path):
    work = tmp_path / 'proj' / '.archeus'
    work.mkdir(parents=True)
    target = tmp_path / 'elsewhere' / 'gitconfig'
    try:
        os.symlink(target, work / '.gitignore')
    except OSError:
        pytest.skip('creating symlinks needs privilege on this host')
    assert config.write_atomic(str(work / 'note.md'), 'x')
    assert not target.exists()
    marker = work / '.gitignore'
    assert not marker.is_symlink()
    assert 'Never commit it.' in marker.read_text(encoding='utf-8')
