import json
from types import SimpleNamespace

from archeus.harnesses.claude_code import adapter as cc


def test_a_refused_start_is_not_read_as_exit_zero_from_an_older_result(tmp_path):
    exec_dir = tmp_path / 'exec'
    exec_dir.mkdir()
    (exec_dir / 'stream.jsonl').write_text(
        json.dumps({'type': 'result', 'is_error': False, 'summary': 'older run'}) + '\n')
    (exec_dir / 'ended').write_text(json.dumps({'exit_code': None, 'error': 'refused'}))
    handle = SimpleNamespace(exec_dir=str(exec_dir), pid=None, create_time=None,
                             execution_id='execution-1')
    assert cc.ClaudeCodeAdapter(exe='claude').status(handle).exit_code is None
