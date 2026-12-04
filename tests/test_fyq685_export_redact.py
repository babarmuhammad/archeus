"""Export redacts the text as it is written, both before and after the control-character strip."""

from claude_sessions import stats, transcript

SECRET = 'a0' + 'B' * 40
PASSWORD = 'S3cr3tValue'


def _export_text(monkeypatch, tmp_path, text):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    project = tmp_path / 'project'
    project.mkdir()
    msgs = [{'role': 'assistant', 'text': text}]
    monkeypatch.setattr(transcript, '_read_error', lambda path: None)
    monkeypatch.setattr(transcript, 'iter_transcript', lambda path: iter(msgs))
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda path: {})
    monkeypatch.setattr(transcript, 'load_name', lambda proj, sid: '')
    monkeypatch.setattr(transcript, 'open_in_editor', lambda path: None)
    ok, _msg = transcript.export_transcript(str(tmp_path / 'proj'), 'sid-1', str(project))
    assert ok
    return ''.join(p.read_text(encoding='utf-8') for p in project.glob('claude-session-*.md'))


def test_invisible_char_between_word_and_token_is_still_redacted(monkeypatch, tmp_path):
    written = _export_text(monkeypatch, tmp_path, 'logged in as cli\u200Eya29.' + SECRET)
    assert SECRET not in written


def test_carriage_return_before_a_scoped_password_flag_is_still_redacted(monkeypatch, tmp_path):
    written = _export_text(monkeypatch, tmp_path, 'mysql -h db\r -p' + PASSWORD)
    assert PASSWORD not in written
