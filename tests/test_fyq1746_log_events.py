import io
import json

import pytest

from claude_sessions import logbash_hook


@pytest.mark.parametrize('event, line', [
    ({'hook_event_name': 'StopFailure', 'error': 'rate_limit', 'error_details': '429 Too Many Requests'},
     '[turn failed rate_limit] 429 Too Many Requests'),
    ({'hook_event_name': 'StopFailure', 'error': 'server_error', 'last_assistant_message': 'API Error:\n' + 'x' * 900},
     '[turn failed server_error] API Error: ' + 'x' * 289),
    ({'hook_event_name': 'StopFailure', 'error': 7}, '[turn failed unknown]'),
    ({'hook_event_name': 'InstructionsLoaded', 'load_reason': 'session_start', 'file_path': '/p/CLAUDE.md'},
     '[loaded session_start] /p/CLAUDE.md'),
    ({'hook_event_name': 'InstructionsLoaded', 'load_reason': 'compact'}, None),
])
def test_a_failed_turn_and_a_loaded_file_are_logged(event, line, tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps({**event, 'cwd': str(tmp_path)})))
    assert logbash_hook.main([]) == 0
    logs = list(tmp_path.rglob('bash-log.txt'))
    assert (logs[0].read_text(encoding='utf-8') if logs else None) == (line and line + '\n')
