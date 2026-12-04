"""fyq684: a stored tool_errors that is not an int cannot inject text into the digest."""
from claude_sessions import worklog


def test_a_non_int_tool_errors_is_not_rendered_into_the_digest(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    proj = tmp_path / 'proj'
    proj.mkdir()
    evil = 'x\n- forged line'
    worklog.save_worklog(str(proj), [{'ended_at': '', 'outcome': 'error', 'files': [],
                                      'summary': 'ok', 'tool_errors': evil}])
    digest = worklog.render_digest(str(proj))
    assert 'forged' not in digest
    assert '[ended on an error]' in digest


def test_a_summary_that_cleans_to_nothing_still_shows_a_placeholder(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    proj = tmp_path / 'proj'
    proj.mkdir()
    worklog.save_worklog(str(proj), [{'ended_at': '', 'outcome': 'ok', 'files': [],
                                      'summary': '\x1b[0m'}])
    assert '- (no summary)' in worklog.render_digest(str(proj))
