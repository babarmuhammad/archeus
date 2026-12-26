"""Export must redact after the invisible characters are stripped (T-2441 F3)."""

from claude_sessions import stats, transcript


def test_export_redacts_key_split_by_zero_width_space(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    project = tmp_path / 'project'
    project.mkdir()
    proj_folder = str(tmp_path / 'proj')
    msgs = [{'role': 'assistant', 'text': 'token sk-​ABCDEF1234567890 was echoed'}]
    monkeypatch.setattr(transcript, '_read_error', lambda path: None)
    monkeypatch.setattr(transcript, 'iter_transcript', lambda path: iter(msgs))
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda path: {})
    monkeypatch.setattr(transcript, 'load_name', lambda proj, sid: '')

    ok, _msg = transcript.export_transcript(proj_folder, 'sid-1', str(project))

    assert ok
    written = ''.join(p.read_text(encoding='utf-8') for p in project.glob('claude-session-*.md'))
    assert written, 'export wrote nothing'
    assert 'ABCDEF1234567890' not in written
