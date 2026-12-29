"""fyq660 (QWEN-REVIEW-T-2441 F5): the export H1 title goes through render.clean.

The title was the only exported field not cleaned, so a newline in a session name
wrote a markdown heading into the exported file and a zero-width split defeated
redaction. Every sibling header field is cleaned, the title now is too.
"""
import json


def test_export_title_with_newline_stays_one_heading_line(tmp_path, monkeypatch):
    from claude_sessions import transcript
    jsonl = tmp_path / 'sess.jsonl'
    jsonl.write_text(json.dumps({'type': 'user'}) + '\n', encoding='utf-8')
    project = tmp_path / 'proj'
    project.mkdir()
    monkeypatch.setattr(transcript.store, 'transcript_path', lambda p, s: str(jsonl))
    from claude_sessions import stats
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(transcript, 'load_name', lambda p, s: 'bad name\n## injected heading')
    monkeypatch.setattr(transcript, 'iter_transcript', lambda p: iter([]))
    monkeypatch.setattr(transcript, 'open_in_editor', lambda p: None)

    ok, msg = transcript.export_transcript(str(tmp_path / 'home'), 'sid1', str(project))

    assert ok, msg
    out = project / msg.split('Exported ', 1)[1]
    lines = out.read_text(encoding='utf-8').split('\n')
    assert lines[0].startswith('# Claude session — ')
    assert '## injected heading' not in lines
