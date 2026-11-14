"""T-1672 — claude_sessions/flowgraph.py: parser branches no test pins yet.

Probes, highest risk first:
  1. flowgraph.py:216-219 a failed tool_result becomes an `error` event that points back at its call.
  2. flowgraph.py:218 a result stamped before its call must not get a negative duration.
     Strict xfail: the gap is subtracted as-is, so a backwards clock reports dur < 0.
  3. flowgraph.py:213-219 a tool_result with no open call carries neither ref nor dur.
  4. flowgraph.py:188-190 `summary` and `isCompactSummary` lines become `compact` events.
  5. flowgraph.py:209-225 a user line whose content is a plain string becomes a prompt.
  6. flowgraph.py:249 an assistant line that is only a tool_use, with no usage, adds no node.
  7. flowgraph.py:373-375 a Codex function_call_output whose output is a dict pairs with its call
     and takes the text from its `content` key.
  8. flowgraph.py:437-443 a pi toolResult pairs with its toolCall by id, ref and dur included.
  9. flowgraph.py:445-454 a pi assistant message that is only a toolCall must not draw a blank
     assistant node. Strict xfail: the pi branch yields a row for every message, unlike the Claude
     parser's rule at :245-249 that drops tool-only containers.
  10. flowgraph.py:484-502 session_meta: `capped` flips at MAX_EVENTS, and zero timestamps are
      ignored when picking first and last.

Seams: tmp_path for every transcript; flowgraph.MAX_EVENTS is monkeypatched for probe 10 so no
20k-event file is built. No subprocess, no network, no real home directory.
"""

import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import flowgraph


def _ts(sec):
    return '2026-09-01T10:00:%02d.000Z' % sec


def _write(path, objs):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for o in objs:
            f.write(json.dumps(o) + '\n')
    return str(path)


def _types(evs):
    return [e['type'] for e in evs]


def _call_at(evs, ev):
    at = next(i for i, e in enumerate(evs) if e is ev)
    return evs[at - ev['ref']]


def test_a_failed_tool_result_is_an_error_event_pointing_back_at_its_call(tmp_path):
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'assistant', 'uuid': 'a1', 'timestamp': _ts(1), 'message': {
            'role': 'assistant', 'usage': {'input_tokens': 3, 'output_tokens': 1},
            'content': [{'type': 'tool_use', 'id': 'tu9', 'name': 'Bash',
                         'input': {'command': 'make'}}]}},
        {'type': 'user', 'uuid': 'u1', 'timestamp': _ts(4), 'toolUseResult': 'exit 2',
         'message': {'role': 'user', 'content': [
             {'type': 'tool_result', 'tool_use_id': 'tu9', 'is_error': True,
              'content': 'build failed'}]}},
    ])
    evs = list(flowgraph.build_events(p))
    err = evs[-1]
    assert err['type'] == 'error'
    assert err['dur'] == 3.0
    assert _call_at(evs, err)['type'] == 'tool'
    assert err['text'] == 'exit 2'


@pytest.mark.xfail(strict=True, reason=(
    "flowgraph.py:218 subtracts the call time from the result time with no floor: a result "
    "stamped before its call (clock step, reordered lines) reports dur=-3.0"))
def test_a_result_stamped_before_its_call_never_reports_a_negative_duration(tmp_path):
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'assistant', 'uuid': 'a1', 'timestamp': _ts(5), 'message': {
            'role': 'assistant', 'usage': {'input_tokens': 1, 'output_tokens': 1},
            'content': [{'type': 'tool_use', 'id': 'tu1', 'name': 'Read',
                         'input': {'file_path': 'a.py'}}]}},
        {'type': 'user', 'uuid': 'u1', 'timestamp': _ts(2), 'message': {
            'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': 'tu1', 'content': 'ok'}]}},
    ])
    result = list(flowgraph.build_events(p))[-1]
    assert result.get('dur', 0) >= 0


def test_a_tool_result_with_no_open_call_carries_neither_ref_nor_duration(tmp_path):
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'user', 'uuid': 'u1', 'timestamp': _ts(2), 'message': {
            'role': 'user', 'content': [
                {'type': 'tool_result', 'tool_use_id': 'ghost', 'content': 'stray'}]}},
    ])
    evs = list(flowgraph.build_events(p))
    assert _types(evs) == ['result']
    assert 'ref' not in evs[0] and 'dur' not in evs[0]
    assert evs[0]['text'] == 'stray'


def test_summary_and_compact_summary_lines_become_compact_events(tmp_path):
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'summary', 'timestamp': _ts(1), 'summary': 'Earlier: fixed the loader'},
        {'type': 'user', 'timestamp': _ts(2), 'isCompactSummary': True,
         'summary': 'the rest of the earlier work',
         'message': {'role': 'user', 'content': 'the rest of the earlier work'}},
    ])
    evs = list(flowgraph.build_events(p))
    assert _types(evs) == ['compact', 'compact']
    assert evs[0]['text'] == 'Earlier: fixed the loader'
    assert evs[1]['text'] == 'the rest of the earlier work'


def test_a_user_line_with_plain_string_content_is_a_prompt(tmp_path):
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'user', 'uuid': 'u1', 'timestamp': _ts(1),
         'message': {'role': 'user', 'content': 'fix the loader'}},
    ])
    evs = list(flowgraph.build_events(p))
    assert _types(evs) == ['prompt']
    assert evs[0]['text'].strip() == 'fix the loader'


def test_a_tool_only_assistant_line_without_usage_adds_no_node(tmp_path):
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'assistant', 'uuid': 'a1', 'timestamp': _ts(1), 'message': {
            'role': 'assistant',
            'content': [{'type': 'tool_use', 'id': 'tu1', 'name': 'Glob',
                         'input': {'pattern': '**/*.py'}}]}},
    ])
    evs = list(flowgraph.build_events(p))
    assert _types(evs) == ['tool']
    assert evs[0]['target'] == '**/*.py'


def test_a_codex_output_dict_pairs_with_its_call_and_reads_its_content(tmp_path):
    p = _write(tmp_path / 'rollout.jsonl', [
        {'timestamp': _ts(1), 'type': 'response_item', 'payload': {
            'type': 'function_call', 'call_id': 'c1', 'name': 'shell',
            'arguments': '{"cmd": ["ls"]}'}},
        {'timestamp': _ts(3), 'type': 'response_item', 'payload': {
            'type': 'function_call_output', 'call_id': 'c1',
            'output': {'content': 'a.py\nb.py', 'success': True}}},
    ])
    evs = list(flowgraph.build_events(p, harness='codex'))
    assert _types(evs) == ['tool', 'result']
    res = evs[1]
    assert res['text'] == 'a.py\nb.py'
    assert res['dur'] == 2.0
    assert _call_at(evs, res)['name'] == 'shell'


def test_a_pi_tool_result_pairs_with_its_call_by_id(tmp_path):
    p = _write(tmp_path / 'pi.jsonl', [
        {'type': 'message', 'id': 'm1', 'timestamp': _ts(1), 'message': {
            'role': 'assistant', 'usage': {'input': 2, 'output': 1},
            'content': [{'type': 'text', 'text': 'reading'},
                        {'type': 'toolCall', 'id': 't1', 'name': 'read',
                         'input': {'path': 'a.py'}}]}},
        {'type': 'message', 'id': 'm2', 'timestamp': _ts(4), 'message': {
            'role': 'toolResult', 'content': [
                {'type': 'toolResult', 'toolUseId': 't1', 'text': 'print(1)'}]}},
    ])
    evs = list(flowgraph.build_events(p, harness='pi'))
    res = next(e for e in evs if e['type'] == 'result')
    assert res['dur'] == 3.0
    assert res['text'] == 'print(1)'
    assert _call_at(evs, res)['type'] == 'tool'
    assert _call_at(evs, res)['target'] == 'a.py'


@pytest.mark.xfail(strict=True, reason=(
    "flowgraph.py:416-454 _pi yields an assistant row for every message, including one whose "
    "only content is a toolCall, so a blank node sits in front of each pi tool call; the Claude "
    "parser drops that container at :245-249 for the same reason"))
def test_a_pi_tool_only_message_draws_no_blank_assistant_node(tmp_path):
    p = _write(tmp_path / 'pi.jsonl', [
        {'type': 'message', 'id': 'm1', 'timestamp': _ts(1), 'message': {
            'role': 'assistant', 'usage': {'input': 2, 'output': 1},
            'content': [{'type': 'toolCall', 'id': 't1', 'name': 'bash',
                         'input': {'command': 'ls'}}]}},
    ])
    evs = list(flowgraph.build_events(p, harness='pi'))
    assert not any(e['type'] == 'assistant' and not e.get('text') for e in evs)


def test_session_meta_flags_capped_exactly_at_the_ceiling_and_ignores_zero_times(
        tmp_path, monkeypatch):
    monkeypatch.setattr(flowgraph, 'MAX_EVENTS', 3)
    path = str(tmp_path / 'abc.jsonl')
    evs = [{'o': 1, 't': 0, 'type': 'prompt'},
           {'o': 2, 't': 9.0, 'type': 'tool', 'name': 'Read'},
           {'o': 3, 't': 5.0, 'type': 'result'}]
    meta = flowgraph.session_meta(path, evs)
    assert meta['capped'] is True
    assert meta['first'] == 5.0 and meta['last'] == 9.0
    assert meta['n'] == 3 and meta['offset'] == 3
    assert flowgraph.session_meta(path, evs[:2])['capped'] is False
    timeless = flowgraph.session_meta(path, [{'o': 1, 't': 0, 'type': 'prompt'}])
    assert timeless['first'] == 0 and timeless['last'] == 0
