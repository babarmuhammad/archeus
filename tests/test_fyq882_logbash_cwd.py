import io
import json
import sys

from claude_sessions import automode, logbash_hook


def test_a_denial_from_a_missing_cwd_is_not_recorded(tmp_path, monkeypatch):
    gone = tmp_path / 'gone'
    event = {'cwd': str(gone), 'tool_name': 'Bash', 'tool_input': {'command': 'rm -rf x'},
             'permission_decision_reason': 'denied'}
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(json.dumps(event).encode('utf-8'))))
    recorded = []
    monkeypatch.setattr(automode, 'record', lambda *a: recorded.append(a))
    assert logbash_hook.main(['--denied']) == 0
    assert recorded == []
    assert not gone.exists()
