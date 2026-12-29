"""A status write that fails leaves no temp file in the status directory."""

import os

from claude_sessions import status_hook


def test_a_failed_status_write_removes_its_temp_file(tmp_path, monkeypatch):
    def broken_dump(obj, f, **kwargs):
        raise OSError('disk full')

    monkeypatch.setattr(status_hook.json, 'dump', broken_dump)
    data = {'session_id': 'sess-1', 'hook_event_name': 'UserPromptSubmit',
            'transcript_path': os.path.join(str(tmp_path), 'projects', 'p', 's.jsonl')}
    try:
        status_hook.handle(data)
    except OSError:
        pass
    d = tmp_path / status_hook.DIRNAME
    leftovers = [n for n in os.listdir(d) if n.endswith('.tmp')] if d.exists() else []
    assert leftovers == []
