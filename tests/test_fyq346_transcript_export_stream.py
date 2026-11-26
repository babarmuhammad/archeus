from claude_sessions import stats
from claude_sessions import transcript


def test_export_writes_each_message_as_it_is_read(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    proj.mkdir()
    seen = []

    def fake_iter(jsonl, **kw):
        for i in range(3):
            seen.append([p.name for p in proj.iterdir() if p.name.startswith('claude-session-')])
            yield {'role': 'user', 'text': f'message {i}', 'ts': ''}

    monkeypatch.setattr(transcript, 'iter_transcript', fake_iter)
    monkeypatch.setattr(transcript, '_read_error', lambda p: None)
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(transcript, 'open_in_editor', lambda p: False)

    ok, msg = transcript.export_transcript(str(proj), 'abcdef12-0000', None)

    assert ok is True
    assert seen[2], 'the export file must exist while messages are still being read'
    written = next(p for p in proj.iterdir() if p.name.startswith('claude-session-'))
    text = written.read_text(encoding='utf-8')
    assert 'message 0' in text and 'message 2' in text
