"""T-2099 · follow-ups to T-2092 for the codex and pi call pairing in flowgraph.py and the memhub hub line.

A tool call id that is not a string (a list or a dict in a hostile transcript) is unhashable and
used to end the whole stream with TypeError. The module_edges count in the hub line crashed on a
null or non-list value. These are the same guards T-2092 put on the claude side, applied to codex,
pi and module_edges.
"""

import json

import pytest

from claude_sessions import flowgraph, memhub, render, ui


def _ts(sec):
    return '2026-11-15T10:00:%02d.000Z' % sec


def _write(path, objs):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for o in objs:
            f.write(json.dumps(o) + '\n')
    return str(path)


def _codex_call(sec, call_id):
    return {'timestamp': _ts(sec), 'type': 'response_item',
            'payload': {'type': 'function_call', 'call_id': call_id, 'name': 'shell', 'arguments': '{}'}}


def _codex_output(sec, call_id, out):
    return {'timestamp': _ts(sec), 'type': 'response_item',
            'payload': {'type': 'function_call_output', 'call_id': call_id, 'output': out}}


def _pi_message(sec, role, content):
    return {'type': 'message', 'timestamp': _ts(sec), 'message': {'role': role, 'content': content}}


def test_an_unhashable_codex_call_id_does_not_end_the_stream(tmp_path):
    p = _write(tmp_path / 'r.jsonl', [_codex_call(1, ['z']), _codex_call(2, 'c2'), _codex_output(3, 'c2', 'ok')])
    evs = list(flowgraph.build_events(p, harness='codex'))
    assert [e['type'] for e in evs if e['type'] in ('tool', 'result')] == ['tool', 'tool', 'result']
    assert [e['text'] for e in evs if e['type'] == 'result'] == ['ok']


def test_an_unhashable_codex_output_call_id_does_not_end_the_stream(tmp_path):
    p = _write(tmp_path / 'r.jsonl', [_codex_call(1, 'c1'), _codex_output(2, {'k': 1}, 'x'), _codex_output(3, 'c1', 'ok')])
    evs = list(flowgraph.build_events(p, harness='codex'))
    assert [e['text'] for e in evs if e['type'] == 'result'] == ['x', 'ok']


def test_an_unhashable_pi_tool_call_id_does_not_end_the_stream(tmp_path):
    call = {'type': 'toolCall', 'id': ['z'], 'name': 'bash', 'input': {}}
    p = _write(tmp_path / 's.jsonl', [
        _pi_message(1, 'assistant', [call]),
        _pi_message(2, 'user', [{'type': 'text', 'text': 'after'}]),
    ])
    evs = list(flowgraph.build_events(p, harness='pi'))
    assert [e['name'] for e in evs if e['type'] == 'tool'] == ['bash']
    assert [e['text'] for e in evs if e['type'] == 'prompt'] == ['after']


def test_an_unhashable_pi_tool_result_id_does_not_end_the_stream(tmp_path):
    call = {'type': 'toolCall', 'id': 'p1', 'name': 'bash', 'input': {}}
    result = {'type': 'toolResult', 'toolUseId': {'k': 1}, 'text': 'x'}
    p = _write(tmp_path / 's.jsonl', [
        _pi_message(1, 'assistant', [call]),
        _pi_message(2, 'user', [result]),
        _pi_message(3, 'user', [{'type': 'text', 'text': 'after'}]),
    ])
    evs = list(flowgraph.build_events(p, harness='pi'))
    assert [e['text'] for e in evs if e['type'] == 'result'] == ['x']
    assert [e['text'] for e in evs if e['type'] == 'prompt'] == ['after']


@pytest.mark.parametrize('edges', [None, {'a': 1}, 5], ids=['null', 'dict', 'int'])
def test_a_non_list_module_edges_counts_as_zero_module_links(monkeypatch, edges):
    frames = []
    est = {'digest_tokens': 10, 'rules': []}
    mem = {'entities': [{'name': 'a'}], 'relations': [], 'module_edges': edges}
    monkeypatch.setattr(memhub, '_state', lambda pp, pf: {
        'mem': mem, 'entities': [{'name': 'a'}], 'lessons': [], 'pending': [],
        'hook_on': False, 'rules_on': True, 'auto_on': False, 'est': est,
        'settings': {}, 'enc': 'x'})
    monkeypatch.setattr(render, 'render_frame', lambda f: frames.append(list(f)))
    monkeypatch.setattr(ui, 'wait_event', lambda: ('esc', None))
    memhub.hub_screen('/proj', None, 'proj')
    assert any('0 module links' in ln for ln in frames[0])
