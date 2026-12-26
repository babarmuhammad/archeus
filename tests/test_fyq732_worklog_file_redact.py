import json

from claude_sessions import worklog


def test_stored_file_paths_are_redacted(tmp_path):
    secret = 'AKIAIOSFODNN7EXAMPLE'
    fp = str(tmp_path / f'{secret}.py')
    line = {'type': 'assistant', 'message': {'role': 'assistant', 'content': [
        {'type': 'tool_use', 'name': 'Edit', 'input': {'file_path': fp}}]}}
    path = tmp_path / 'transcript.jsonl'
    path.write_text(json.dumps(line) + '\n', encoding='utf-8')

    _summary, files, _marks = worklog.summarize_transcript(str(path), str(tmp_path))

    assert files and all(secret not in f for f in files), files
