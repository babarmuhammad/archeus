import json

from claude_sessions import worklog


def test_redact_sees_at_most_4000_chars_of_a_huge_error(monkeypatch, tmp_path):
    seen = []

    def spy_redact(text):
        seen.append(len(text))
        return text

    huge = 'E' * (5 * 1024 * 1024)
    lines = [
        {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
            {'type': 'tool_result', 'is_error': True, 'content': huge}]}},
        {'type': 'ai-title', 'title': 'T' * (5 * 1024 * 1024)},
    ]
    path = tmp_path / 'transcript.jsonl'
    path.write_text('\n'.join(json.dumps(x) for x in lines), encoding='utf-8')

    monkeypatch.setattr(worklog, 'redact', spy_redact)
    summary, _files, marks = worklog.summarize_transcript(str(path), str(tmp_path))

    assert seen and max(seen) <= 4000
    assert len(summary) <= 120
    assert len(marks['last_error']) <= 120
