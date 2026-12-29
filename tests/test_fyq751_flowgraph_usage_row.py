"""fyq751: claude_sessions/flowgraph.py _codex. The token_count usage row is an
'assistant' event, and `name` on an assistant row is the model name. The row must
not carry a literal label in that slot (it was '<token usage>'); the delta fields
tok_in/tok_out identify it.
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import flowgraph


def _write(path, objs):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for o in objs:
            f.write(json.dumps(o) + '\n')
    return str(path)


def _ts(sec):
    return '2026-09-01T10:00:%02d.000Z' % sec


def _count(i, o):
    return {'timestamp': _ts(i), 'type': 'event_msg', 'payload': {
        'type': 'token_count',
        'info': {'total_token_usage': {'input_tokens': i, 'output_tokens': o}}}}


def test_a_codex_usage_row_does_not_wear_a_model_name(tmp_path):
    """flowgraph.py _codex token_count branch yields name='<token usage>'."""
    evs = list(flowgraph.build_events(
        _write(tmp_path / 'r.jsonl', [_count(10, 5), _count(30, 9)]), harness='codex'))
    assert len(evs) == 2
    assert all('name' not in e for e in evs), [e.get('name') for e in evs]


def test_the_delta_reconstruction_still_holds(tmp_path):
    evs = list(flowgraph.build_events(
        _write(tmp_path / 'r.jsonl', [_count(10, 5), _count(30, 9)]), harness='codex'))
    assert [e['tok_in'] for e in evs] == [10, 20]
    assert [e['tok_out'] for e in evs] == [5, 4]
    assert all(e['type'] == 'assistant' for e in evs)


def test_a_codex_assistant_text_row_never_had_a_name(tmp_path):
    evs = list(flowgraph.build_events(_write(tmp_path / 'r.jsonl', [
        {'timestamp': _ts(0), 'type': 'session_meta',
         'payload': {'cwd': 'D:/x', 'session_id': 'abc'}},
        {'timestamp': _ts(1), 'type': 'event_msg',
         'payload': {'type': 'agent_message', 'message': 'hello'}},
    ]), harness='codex'))
    rows = [e for e in evs if e['type'] == 'assistant']
    assert rows and all('name' not in e for e in rows)
