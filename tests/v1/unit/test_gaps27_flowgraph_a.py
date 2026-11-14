"""T-1821 — claude_sessions/flowgraph.py: branches no existing test pins.

Existing coverage (tests/test_flowgraph.py, test_gaps8_flowgraph_a/b.py, test_gaps21_flowgraph_a.py)
is left alone. These probes add the malformed-input, wrong-type, pairing-across-polls, bounded
large-graph, ordering and unicode/control-character branches.

Probes and the source they lean on (flowgraph.py line numbers at this worktree):
  1. 474-483 tail_events and 181/213-218: a follow poll that starts after a tool call must
     deliver the same result event a full read does. Strict xfail: the call's open_calls
     entry is never built, so the result loses ref and dur.
  2. 474-483 with 251-264: a poll cut inside one assistant object must not drop that object's
     remaining events. Strict xfail: the next offset is the object index, so the rest of it is
     skipped.
  3. 452-456 against 220-225: a pi user message with no text must add no blank prompt. Strict
     xfail: pi always yields a prompt for a user message.
  4. 242-244: a string token count must not abort the stream. Strict xfail: TypeError from the
     addition escapes build_events.
  5. 327-330: a token_count whose total is not a dict must not abort the stream. Strict xfail:
     AttributeError from .get on a list.
  6. 36-47/48-49 of transcripts.iter_json (read through 183): non-object JSON lines, a BOM and
     blank lines are skipped, and the good line after them still comes out.
  7. 127-132: non-dict message and content values fall back to empty, not an error.
  8. 242-253: usage that is null or not a dict counts as zero and keeps the text.
  9. 263-264 and 218: a call with no timestamp is never paired, so its result has no ref or dur.
 10. 221-222 and 263-264: a duplicate tool_use id pairs the result with a call and never gives a
     negative duration or a dangling ref.
 11. 441-442 and 368: a second result for one call has neither ref nor dur.
 12. 193-200: a sidechain cycle and a self-parented sidechain line terminate, and every lane
     number stays within 1..8.
 13. 462-471 and 474-483: a 2000-line transcript streams under a limit, keeps object order, and a
     poll resumes exactly after the object it stopped at.
 14. 462-471: two reads of one transcript are equal (ordering determinism).
 15. 98-102 and 114-124: unicode text is capped by code points, not bytes, and combining marks
     stay intact.
 16. 515-550 with 39-46 of connections._script_json: NUL, ESC, U+2028 and a closing script tag in a
     label survive escaped inside the page.
 17. 486-504: session_meta on no events is all zero, and models keep the first four in order.
 18. 474-483: a poll past the end of the file returns no events and keeps the offset.

Seams: tmp_path for every transcript, no monkeypatching of the parsers. No subprocess, no network,
no real home directory.
"""

import io
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

import pytest

from claude_sessions import flowgraph


def _ts(sec):
    return '2026-09-01T10:00:%02d.000Z' % (sec % 60)


def _write(path, objs):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for o in objs:
            f.write(json.dumps(o) + '\n')
    return str(path)


def _write_raw(path, lines):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for line in lines:
            f.write(line + '\n')
    return str(path)


def _call(uuid, tu_id, ts, name='Bash', inp=None):
    return {'type': 'assistant', 'uuid': uuid, 'timestamp': ts, 'message': {
        'role': 'assistant', 'usage': {'input_tokens': 1, 'output_tokens': 1},
        'content': [{'type': 'tool_use', 'id': tu_id, 'name': name,
                     'input': inp if inp is not None else {'command': 'ls'}}]}}


def _result(uuid, tu_id, ts, text='ok'):
    return {'type': 'user', 'uuid': uuid, 'timestamp': ts, 'message': {
        'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': tu_id, 'content': text}]}}


def _multi_call_object(uuid, ts):
    return {'type': 'assistant', 'uuid': uuid, 'timestamp': ts, 'message': {
        'role': 'assistant', 'usage': {'input_tokens': 1, 'output_tokens': 1},
        'content': [{'type': 'tool_use', 'id': 't%d' % k, 'name': 'Read',
                     'input': {'file_path': 'f%d' % k}} for k in range(3)]}}


def _shape(evs):
    return [(e['o'], e['type'], e.get('target')) for e in evs]


def test_two_reads_of_one_transcript_are_equal(tmp_path):
    # flowgraph.py:462-471 - the generator has no state beyond what it reads.
    p = _write(tmp_path / 's.jsonl', [
        _call('a1', 'tu1', _ts(1)),
        _result('u1', 'tu1', _ts(3)),
        {'type': 'assistant', 'uuid': 'a2', 'parentUuid': 'u1', 'isSidechain': True,
         'timestamp': _ts(4), 'message': {'role': 'assistant', 'usage': {'input_tokens': 2},
                                          'content': [{'type': 'text', 'text': 'side'}]}},
    ])
    assert list(flowgraph.build_events(p)) == list(flowgraph.build_events(p))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: flowgraph.py:474-483 tail_events resumes at an object offset, '
                          'so the open_calls map that flowgraph.py:181 and 213-218 needs is never '
                          'built and a result read by a follow poll loses its ref and dur')
def test_a_result_read_by_a_follow_poll_matches_the_full_read(tmp_path):
    # flowgraph.py:474-483 and 213-218 - the poll must emit what a full read emits.
    p = _write(tmp_path / 's.jsonl', [_call('a1', 'tu1', _ts(1)), _result('u1', 'tu1', _ts(4))])
    full = list(flowgraph.build_events(p))
    polled, _ = flowgraph.tail_events(p, 1)
    assert polled == full[-1:]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: flowgraph.py:474-483 returns the last event o as the next offset, '
                          'but flowgraph.py:251-264 yields several events per object, so a limit '
                          'that stops mid-object drops that object remaining events')
def test_a_poll_cut_inside_one_object_does_not_lose_its_other_events(tmp_path):
    # flowgraph.py:474-483 with 251-264 - three tool calls share one object.
    p = _write(tmp_path / 's.jsonl', [
        _multi_call_object('a1', _ts(1)),
        {'type': 'user', 'uuid': 'u1', 'timestamp': _ts(2),
         'message': {'role': 'user', 'content': 'next'}},
    ])
    full = _shape(flowgraph.build_events(p))
    first, nxt = flowgraph.tail_events(p, 0, limit=2)
    rest, _ = flowgraph.tail_events(p, nxt)
    assert _shape(first + rest) == full


def test_a_poll_with_no_limit_matches_the_full_read(tmp_path):
    # flowgraph.py:474-483 - the control: without a cut, the poll is the full read.
    p = _write(tmp_path / 's.jsonl', [_call('a1', 'tu1', _ts(1)), _result('u1', 'tu1', _ts(4))])
    polled, nxt = flowgraph.tail_events(p, 0)
    assert polled == list(flowgraph.build_events(p))
    assert nxt == 2


def test_a_poll_past_the_end_returns_nothing_and_keeps_the_offset(tmp_path):
    # flowgraph.py:480-483 - an empty batch hands the caller's offset back.
    p = _write(tmp_path / 's.jsonl', [_call('a1', 'tu1', _ts(1))])
    assert flowgraph.tail_events(p, 999) == ([], 999)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: flowgraph.py:452-456 yields a prompt for every pi user message, '
                          'even one with no text, where the Claude path at flowgraph.py:220-225 '
                          'draws nothing for a turn with no text')
def test_a_pi_user_message_with_no_text_adds_no_blank_prompt(tmp_path):
    # flowgraph.py:452-456 against 220-225 - a blank turn is not a node.
    p = _write(tmp_path / 'pi.jsonl', [
        {'type': 'message', 'id': 'm1', 'timestamp': _ts(1),
         'message': {'role': 'user', 'content': []}},
    ])
    assert list(flowgraph.build_events(p, harness='pi')) == []


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: flowgraph.py:242-244 adds usage counts without a type check, so '
                          'one string count raises TypeError out of build_events and the whole '
                          'session page with it')
def test_a_string_token_count_does_not_abort_the_stream(tmp_path):
    # flowgraph.py:242-244 - a corrupt count is a wrong type, not a reason to lose the session.
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'assistant', 'uuid': 'a1', 'timestamp': _ts(1), 'message': {
            'role': 'assistant', 'usage': {'input_tokens': '5'},
            'content': [{'type': 'text', 'text': 'hi'}]}},
    ])
    evs = list(flowgraph.build_events(p))
    assert [e['text'] for e in evs if e['type'] == 'assistant'] == ['hi']


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: flowgraph.py:327-330 calls .get on total_token_usage without a '
                          'dict check, so a list there raises AttributeError out of build_events')
def test_a_codex_token_total_that_is_not_a_dict_adds_no_event_and_no_error(tmp_path):
    # flowgraph.py:327-330 - an unusable total is no usage, not a crash.
    p = _write(tmp_path / 'rollout.jsonl', [
        {'timestamp': _ts(1), 'type': 'event_msg', 'payload': {
            'type': 'token_count', 'info': {'total_token_usage': [1, 2]}}},
    ])
    assert list(flowgraph.build_events(p, harness='codex')) == []


def test_non_object_json_lines_and_a_bom_are_skipped_and_the_good_line_survives(tmp_path):
    # transcripts.iter_json (read through flowgraph.py:183) drops non-dict JSON and blank lines.
    p = _write_raw(tmp_path / 's.jsonl', [
        '﻿[1, 2]',
        '"just a string"',
        '42',
        'null',
        '',
        '{not json',
        json.dumps({'type': 'user', 'timestamp': _ts(1),
                    'message': {'role': 'user', 'content': 'still here'}}),
    ])
    evs = list(flowgraph.build_events(p))
    assert _shape(evs) == [(1, 'prompt', None)]
    assert evs[0]['text'] == 'still here'


def test_non_dict_message_and_content_fall_back_to_empty(tmp_path):
    # flowgraph.py:127-132 and 186 - a message that is not a dict is treated as absent.
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'assistant', 'timestamp': _ts(1), 'message': [1, 2]},
        {'type': 'user', 'timestamp': _ts(2), 'message': 'oops'},
        {'type': 'user', 'timestamp': _ts(3),
         'message': {'role': 'user', 'content': [None, 'loose', 7, {'type': 'text', 'text': 'kept'}]}},
    ])
    evs = list(flowgraph.build_events(p))
    assert [(e['type'], e['text']) for e in evs] == [('prompt', 'kept')]


def test_null_or_non_dict_usage_counts_as_zero_and_keeps_the_text(tmp_path):
    # flowgraph.py:231 and 242-253 - usage that is not a dict is an empty dict.
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'assistant', 'uuid': 'a1', 'timestamp': _ts(1), 'message': {
            'role': 'assistant', 'usage': None, 'content': [{'type': 'text', 'text': 'hi'}]}},
        {'type': 'assistant', 'uuid': 'a2', 'timestamp': _ts(2), 'message': {
            'role': 'assistant', 'usage': 'many', 'content': 'plain'}},
    ])
    evs = list(flowgraph.build_events(p))
    assert [(e['type'], e['text']) for e in evs] == [('assistant', 'hi'), ('assistant', 'plain')]
    assert all('tok_in' not in e and 'tok_out' not in e for e in evs)


def test_a_call_with_no_timestamp_is_never_paired_with_its_result(tmp_path):
    # flowgraph.py:263-264 and 218 - without a time there is no duration and no pairing.
    untimed = _call('a1', 'tu1', None)
    p = _write(tmp_path / 's.jsonl', [untimed, _result('u1', 'tu1', _ts(4))])
    result = list(flowgraph.build_events(p))[-1]
    assert result['type'] == 'result'
    assert 'ref' not in result and 'dur' not in result


def test_a_duplicate_tool_use_id_never_gives_a_negative_duration_or_a_dangling_ref(tmp_path):
    # flowgraph.py:263-264 and 213-218 - whichever call the id resolves to, the result must point at
    # a tool event with a non-negative duration.
    p = _write(tmp_path / 's.jsonl', [
        _call('a1', 'tu1', _ts(1)),
        _call('a2', 'tu1', _ts(5)),
        _result('u1', 'tu1', _ts(9)),
    ])
    evs = list(flowgraph.build_events(p))
    result = evs[-1]
    assert result['dur'] >= 0
    assert evs[len(evs) - 1 - result['ref']]['type'] == 'tool'


def test_a_second_result_for_one_call_has_neither_ref_nor_duration(tmp_path):
    # flowgraph.py:213 and 368 - the pop removes the call, so a repeat result is unpaired.
    p = _write(tmp_path / 's.jsonl', [
        _call('a1', 'tu1', _ts(1)),
        _result('u1', 'tu1', _ts(3)),
        _result('u2', 'tu1', _ts(7)),
    ])
    first, second = list(flowgraph.build_events(p))[-2:]
    assert first['dur'] == 2.0
    assert 'ref' not in second and 'dur' not in second


def test_a_sidechain_cycle_and_a_self_parented_line_terminate_with_lanes_in_range(tmp_path):
    # flowgraph.py:193-200 - the parent lookup is one step, so a cycle cannot loop.
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'user', 'uuid': 'x', 'parentUuid': 'y', 'isSidechain': True, 'timestamp': _ts(1),
         'message': {'role': 'user', 'content': 'p'}},
        {'type': 'user', 'uuid': 'y', 'parentUuid': 'x', 'isSidechain': True, 'timestamp': _ts(2),
         'message': {'role': 'user', 'content': 'q'}},
        {'type': 'user', 'uuid': 'z', 'parentUuid': 'z', 'isSidechain': True, 'timestamp': _ts(3),
         'message': {'role': 'user', 'content': 'r'}},
    ])
    evs = list(flowgraph.build_events(p))
    assert [e['text'] for e in evs] == ['p', 'q', 'r']
    assert all(1 <= e['lane'] <= 8 for e in evs)


def test_a_large_transcript_streams_under_a_limit_and_keeps_object_order(tmp_path):
    # flowgraph.py:462-483 - 2000 objects, read in full and in bounded pages.
    p = _write(tmp_path / 'big.jsonl', [
        {'type': 'user', 'uuid': 'u%d' % k, 'timestamp': _ts(k),
         'message': {'role': 'user', 'content': 'turn %d' % k}}
        for k in range(2000)])
    evs = list(flowgraph.build_events(p))
    assert [e['o'] for e in evs] == list(range(1, 2001))
    assert len(list(flowgraph.build_events(p, limit=500))) == 500
    page, nxt = flowgraph.tail_events(p, 500, limit=100)
    assert [e['o'] for e in page] == list(range(501, 601))
    assert nxt == 600


def test_unicode_text_is_capped_by_characters_and_combining_marks_stay_whole(tmp_path):
    # flowgraph.py:105-124 - _clip counts code points; a combining mark is not split off.
    emoji = '\U0001F600' * 500
    combined = 'é' + 'x' * 10
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'user', 'timestamp': _ts(1), 'message': {'role': 'user', 'content': emoji}},
        {'type': 'user', 'timestamp': _ts(2), 'message': {'role': 'user', 'content': combined}},
    ])
    evs = list(flowgraph.build_events(p))
    assert len(evs[0]['text']) == flowgraph.TEXT_CAP == 400
    assert evs[1]['text'] == combined


def test_control_characters_and_line_separators_reach_the_page_escaped(tmp_path):
    # flowgraph.py:515-550 with connections._script_json - a label cannot break the inline script.
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'user', 'timestamp': _ts(1), 'message': {
            'role': 'user', 'content': 'a\x00b\x1bc d e</script>'}},
    ])
    evs = list(flowgraph.build_events(p))
    html = flowgraph.render_flow_html(evs, flowgraph.session_meta(p, evs))
    assert ' ' not in html
    assert 'e</script>' not in html
    assert '\\u0000' in html and '\\u001b' in html and '\\u2028' in html


def test_session_meta_of_no_events_is_all_zero(tmp_path):
    # flowgraph.py:486-504 - nothing read gives a zeroed page header, not an error.
    p = str(tmp_path / 's.jsonl')
    meta = flowgraph.session_meta(p, [])
    assert (meta['first'], meta['last'], meta['n'], meta['offset'], meta['models']) == (0, 0, 0, 0, [])
    assert meta['capped'] is False


def test_session_meta_keeps_the_first_four_models_in_the_order_seen(tmp_path):
    # flowgraph.py:489-499 - the models list is capped at four and keeps first-seen order.
    p = _write(tmp_path / 'h.jsonl', [
        {'type': 'model_change', 'timestamp': _ts(k), 'modelId': 'm%d' % k} for k in range(6)])
    evs = list(flowgraph.build_events(p, harness='pi'))
    meta = flowgraph.session_meta(p, evs, harness='pi')
    assert meta['models'] == ['m0', 'm1', 'm2', 'm3']


def test_a_tool_result_whose_content_is_blocks_is_read_as_text(tmp_path):
    # flowgraph.py:275-287 - block-list content joins its text blocks.
    p = _write(tmp_path / 's.jsonl', [
        _call('a1', 'tu1', _ts(1)),
        {'type': 'user', 'uuid': 'u1', 'timestamp': _ts(2), 'message': {'role': 'user', 'content': [
            {'type': 'tool_result', 'tool_use_id': 'tu1', 'content': [
                {'type': 'text', 'text': 'line one'}, {'type': 'image'}, {'type': 'text', 'text': 'two'}]}]}},
    ])
    result = list(flowgraph.build_events(p))[-1]
    assert result['text'] == 'line one two'


def test_codex_arguments_that_are_neither_text_nor_object_give_no_target(tmp_path):
    # flowgraph.py:388-394 - a list of arguments is not a target, and it is not an error.
    p = _write(tmp_path / 'rollout.jsonl', [
        {'timestamp': _ts(1), 'type': 'response_item', 'payload': {
            'type': 'function_call', 'call_id': 'c1', 'name': 'shell', 'arguments': ['ls']}},
    ])
    evs = list(flowgraph.build_events(p, harness='codex'))
    assert evs[0]['type'] == 'tool' and 'target' not in evs[0]


def test_pi_tool_input_that_is_a_bare_string_gives_no_target(tmp_path):
    # flowgraph.py:430-431 - _target takes a dict; a bare string input is no target.
    p = _write(tmp_path / 'pi.jsonl', [
        {'type': 'message', 'id': 'm1', 'timestamp': _ts(1), 'message': {
            'role': 'assistant', 'usage': {'input': 1, 'output': 1},
            'content': [{'type': 'toolCall', 'id': 't1', 'name': 'bash', 'input': 'ls -la'}]}},
    ])
    evs = list(flowgraph.build_events(p, harness='pi'))
    tool = next(e for e in evs if e['type'] == 'tool')
    assert 'target' not in tool


def test_an_api_error_with_no_content_is_an_error_event_with_no_text(tmp_path):
    # flowgraph.py:202-206 - an error line with null content is still an error node.
    p = _write(tmp_path / 's.jsonl', [
        {'type': 'assistant', 'isApiErrorMessage': True, 'timestamp': _ts(1),
         'message': {'role': 'assistant', 'content': None}},
    ])
    evs = list(flowgraph.build_events(p))
    assert _shape(evs) == [(1, 'error', None)]
    assert 'text' not in evs[0]
