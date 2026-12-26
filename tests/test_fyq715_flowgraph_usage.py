import io
import json

from claude_sessions import flowgraph


def _ts(sec):
    return '2026-09-01T10:00:%02d.000Z' % sec


def test_codex_token_counter_is_not_listed_as_a_model(tmp_path):
    p = tmp_path / 'rollout.jsonl'
    rows = [
        {'timestamp': _ts(0), 'type': 'session_meta', 'payload': {'cwd': 'D:/x', 'session_id': 'abc'}},
        {'timestamp': _ts(1), 'type': 'turn_context', 'payload': {'model': 'gpt-5.5'}},
        {'timestamp': _ts(2), 'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 'hi'}},
        {'timestamp': _ts(3), 'type': 'event_msg', 'payload': {
            'type': 'token_count',
            'info': {'total_token_usage': {'input_tokens': 10, 'output_tokens': 5}}}},
    ]
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        for r in rows:
            f.write(json.dumps(r) + '\n')
    evs = list(flowgraph.build_events(str(p), harness='codex'))
    assert any(e['type'] == 'assistant' for e in evs)
    meta = flowgraph.session_meta(str(p), evs, harness='codex', sid='abc', project='x')
    assert meta['models'] == ['gpt-5.5']
