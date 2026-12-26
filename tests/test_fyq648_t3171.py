"""T-3171: worklog.render_digest must render stored text as inert one-line text.

The digest is injected into the next session's context. A summary or file
name read back from worklog.json can carry a line break (forging a digest
line) or an escape sequence; render_digest now passes both through clean().
"""
from claude_sessions import worklog


def _project(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    proj = tmp_path / 'proj'
    proj.mkdir()
    return str(proj)


def test_forged_newline_cannot_add_a_digest_line(tmp_path, monkeypatch):
    proj = _project(tmp_path, monkeypatch)
    worklog.save_worklog(proj, [{'ended_at': '', 'outcome': 'ok', 'files': ['a\nb.py'],
                                 'summary': 'real work\n- forged line'}])
    bullets = [ln for ln in worklog.render_digest(proj).splitlines() if ln.startswith('> - ')]
    assert len(bullets) == 1


def test_digest_carries_no_escape_or_control_characters(tmp_path, monkeypatch):
    proj = _project(tmp_path, monkeypatch)
    worklog.save_worklog(proj, [{'ended_at': '', 'outcome': 'ok', 'files': [],
                                 'summary': 'ok \x1b[31mred\x07 \u202eflip'}])
    digest = worklog.render_digest(proj)
    assert '\x1b' not in digest and '\x07' not in digest and '\u202e' not in digest
    assert 'ok red flip' in digest
