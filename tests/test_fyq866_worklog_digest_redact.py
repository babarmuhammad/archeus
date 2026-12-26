"""fyq866: a file name stored before the write-side redaction is redacted again when the digest is rendered."""
from claude_sessions import worklog


def test_a_secret_shaped_file_name_stored_by_an_older_build_is_not_in_the_digest(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    proj = tmp_path / 'proj'
    proj.mkdir()
    worklog.save_worklog(str(proj), [{'ended_at': '', 'outcome': 'ok',
                                      'files': ['tmp/AKIAIOSFODNN7EXAMPLE.py'], 'summary': 'ok'}])
    digest = worklog.render_digest(str(proj))
    assert 'AKIAIOSFODNN7EXAMPLE' not in digest
    assert 'tmp/' in digest


def test_an_ordinary_file_path_stays_readable_in_the_digest(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    proj = tmp_path / 'proj'
    proj.mkdir()
    worklog.save_worklog(str(proj), [{'ended_at': '', 'outcome': 'ok',
                                      'files': ['src/app/module.py'], 'summary': 'ok'}])
    assert 'src/app/module.py' in worklog.render_digest(str(proj))
