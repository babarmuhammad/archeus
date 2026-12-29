import io
import json
import sys

from claude_sessions import automode, logbash_hook


def test_denied_event_for_a_missing_cwd_records_and_creates_nothing(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(automode, 'record', lambda *a: seen.append(a))
    missing = tmp_path / 'not-there'
    payload = {'cwd': str(missing), 'tool_name': 'Bash', 'tool_input': {'command': 'curl x'}}
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    assert logbash_hook.main(['--denied']) == 0
    assert seen == []
    assert not missing.exists()
