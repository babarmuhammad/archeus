"""T-1639: claude_sessions/gateway.py lines 308-404 (StreamTranslator, _sse).

Selected probes, not measured coverage. Closest existing tests in
tests/test_gateway.py: the event sequence for two text deltas (:164), tool
fragment concatenation with index 0 (:177), the empty upstream stream (:191)
and the PING frame (:206). Non-stream finish mapping is in
tests/test_gaps13_gateway_a.py (:40-46) and does not reach finish().
"""

import json

import pytest

from claude_sessions import gateway


def _events(frames):
    return [f.split(b'\n')[0].removeprefix(b'event: ').decode() for f in frames]


def _data(frame):
    return json.loads(frame.split(b'\n')[1].removeprefix(b'data: '))


def _message_delta(frames):
    for f in frames:
        if f.startswith(b'event: message_delta'):
            return _data(f)
    raise AssertionError('no message_delta frame')


@pytest.mark.xfail(strict=True, reason=(
    'PREMISE gateway.py:392: finish() sets stop_reason to tool_use after a named '
    'tool block, overriding max_tokens that feed() set at gateway.py:360 from '
    'finish_reason length; the non-stream path (gateway.py:269) keeps max_tokens '
    'for the same input'))
def test_length_with_tool_call_keeps_max_tokens():
    tr = gateway.StreamTranslator('m')
    tr.feed({'choices': [{'delta': {'tool_calls': [
        {'index': 0, 'id': 'c1', 'function': {'name': 'Read', 'arguments': '{"p"'}}]}}]})
    tr.feed({'choices': [{'delta': {}, 'finish_reason': 'length'}]})
    assert _message_delta(tr.finish())['delta']['stop_reason'] == 'max_tokens'


def test_tool_fragments_join_by_index_and_default_index_to_zero():
    tr = gateway.StreamTranslator('m')
    tr.feed({'choices': [{'delta': {'tool_calls': [
        {'index': 0, 'id': 'c1', 'function': {'name': 'Read', 'arguments': '{"p"'}}]}}]})
    tr.feed({'choices': [{'delta': {'tool_calls': [
        {'function': {'arguments': ':"a.py"'}}]}}]})
    tr.feed({'choices': [{'delta': {'tool_calls': [
        {'index': 0, 'function': {'arguments': '}'}}]}}]})
    frames = tr.finish()
    starts = [f for f in frames if f.startswith(b'event: content_block_start')]
    assert len(starts) == 1
    assert _data(starts[0])['content_block']['id'] == 'c1'
    deltas = [_data(f) for f in frames if f.startswith(b'event: content_block_delta')]
    assert deltas[0]['delta']['partial_json'] == '{"p":"a.py"}'


def test_finish_skips_unnamed_slot_and_numbers_blocks_after_text():
    tr = gateway.StreamTranslator('m')
    tr.feed({'choices': [{'delta': {'content': 'hi'}}]})
    tr.feed({'choices': [{'delta': {'tool_calls': [
        {'index': 1, 'function': {'arguments': '{"orphan":1}'}}]}}]})
    tr.feed({'choices': [{'delta': {'tool_calls': [
        {'index': 2, 'function': {'name': 'Bash'}}]}}]})
    frames = tr.finish()
    assert _events(frames) == [
        'content_block_stop', 'content_block_start', 'content_block_delta',
        'content_block_stop', 'message_delta', 'message_stop']
    assert _data(frames[0])['index'] == 0
    tool_start = _data(frames[1])
    assert tool_start['index'] == 1
    assert tool_start['content_block']['id'] == 'call_2'
    assert tool_start['content_block']['name'] == 'Bash'
    assert _data(frames[2])['delta']['partial_json'] == '{}'


def test_final_usage_chunk_with_empty_choices_updates_output_tokens():
    tr = gateway.StreamTranslator('m')
    tr.feed({'choices': [{'delta': {'content': 'a'}}]})
    tr.feed({'choices': [], 'usage': {'prompt_tokens': 11, 'completion_tokens': 7}})
    tr.feed({'choices': [{'delta': {'content': 'b'}}]})
    assert tr.usage == {'input_tokens': 11, 'output_tokens': 7}
    assert _message_delta(tr.finish())['usage'] == {'output_tokens': 7}


def test_sse_frame_is_compact_and_utf8_json():
    frame = gateway._sse('content_block_delta', {'type': 'x', 'text': 'café ✓'})
    assert frame.endswith(b'\n\n')
    first, data = frame.split(b'\n')[:2]
    assert first == b'event: content_block_delta'
    payload = data.removeprefix(b'data: ')
    assert b', ' not in payload and b': ' not in payload
    assert json.loads(payload.decode('utf-8'))['text'] == 'café ✓'
    assert gateway.PING == gateway._sse('ping', {'type': 'ping'})
