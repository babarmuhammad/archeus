"""archeus/harnesses/claude_code/adapter.py: the stream-json lines a Claude Code child writes
(normalise), and the fold of a stream file into a status and a result (_scan through
status and collect_result). Files are written under tmp_path; no process is started and
the handle's pid is one that cannot be alive, so only the stream decides the outcome."""

import json

import pytest

from archeus.harnesses import base
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter, normalise

DEAD_PID = 2 ** 22 - 1


def _line(obj):
    return (json.dumps(obj) + '\n').encode('utf-8')


def _result(**over):
    ev = {'type': 'result', 'subtype': 'success', 'is_error': False, 'result': 'done',
          'session_id': 's1'}
    ev.update(over)
    return ev


def _stream(tmp_path, data):
    (tmp_path / 'stream.jsonl').write_bytes(data)
    return base.ProcessHandle('exe_1', DEAD_PID, None, str(tmp_path))


# ── normalise: a line's own fields ──────────────────────────────────────────

def test_a_usage_count_that_is_a_bool_negative_or_fractional_is_not_counted():
    raw = _result(usage={'input_tokens': True, 'output_tokens': -5, 'cache_read_input_tokens': 1.5,
                         'cache_creation_input_tokens': 7})
    usage = [e for e in normalise(raw) if e['type'] == 'result'][0]['usage']
    assert usage == {'cache_creation_input_tokens': 7}


def test_a_cost_written_as_json_nan_is_no_cost():
    raw = json.loads('{"type": "result", "subtype": "success", "is_error": false, '
                     '"result": "ok", "total_cost_usd": NaN}')
    usage = [e for e in normalise(raw) if e['type'] == 'result'][0]['usage']
    assert 'total_cost_usd' not in usage


def test_a_service_tier_that_is_long_or_not_text_is_not_kept():
    long_tier = 'x' * 33
    raw = _result(usage={'service_tier': long_tier, 'input_tokens': 3})
    usage = [e for e in normalise(raw) if e['type'] == 'result'][0]['usage']
    assert usage == {'input_tokens': 3}
    raw = _result(usage={'service_tier': ['standard']})
    assert [e for e in normalise(raw) if e['type'] == 'result'][0]['usage'] == {}


def test_a_text_block_with_no_text_is_an_empty_assistant_line_not_a_crash():
    raw = {'type': 'assistant', 'message': {'content': [{'type': 'text'}]}}
    assert normalise(raw) == [{'type': 'assistant', 'text': '', 'lane': None}]


def test_every_event_of_a_subagent_turn_carries_the_lane_that_spawned_it():
    raw = {'type': 'assistant', 'parent_tool_use_id': 'tu_9', 'message': {'content': [
        {'type': 'text', 'text': 'hi'},
        {'type': 'tool_use', 'id': 'tu_10', 'name': 'Read', 'input': {}}]}}
    assert [e['lane'] for e in normalise(raw)] == ['tu_9', 'tu_9']


def test_a_windows_path_in_a_tool_input_reaches_the_event_unchanged():
    path = 'C:\\Users\\dev\\repo\\src\\app.py'
    raw = {'type': 'assistant', 'message': {'content': [
        {'type': 'tool_use', 'id': 'tu_1', 'name': 'Read', 'input': {'file_path': path}}]}}
    (tool,) = normalise(raw)
    assert tool['input'] == {'file_path': path}


def test_a_result_with_no_result_text_has_an_empty_summary():
    (ev,) = [e for e in normalise(_result(result=None)) if e['type'] == 'result']
    assert ev['summary'] == ''


def test_a_summary_with_an_escaped_nul_keeps_the_nul_and_the_result():
    (ev,) = [e for e in normalise(_result(result='a\u0000b')) if e['type'] == 'result']
    assert ev['summary'] == 'a\x00b'


# ── the stream file: what a run's end reads from it ─────────────────────────

def test_a_later_result_is_the_one_the_run_reports_even_after_an_earlier_error(tmp_path):
    h = _stream(tmp_path, _line(_result(is_error=True, subtype='error_max_turns', session_id='a'))
                + _line(_result(result='fixed', session_id='b')))
    got = ClaudeCodeAdapter().collect_result(h)
    assert (got.exit_reason, got.reported_summary, got.session_ref, got.failure) == (
        'ok', 'fixed', 'b', None)


def test_an_assistant_line_after_the_result_does_not_replace_the_result(tmp_path):
    h = _stream(tmp_path, _line(_result(result='final', session_id='s1'))
                + _line({'type': 'assistant', 'message': {'content': [
                    {'type': 'text', 'text': 'late'}]}}))
    got = ClaudeCodeAdapter().collect_result(h)
    assert got.reported_summary == 'final' and got.session_ref == 's1'


def test_a_result_with_no_session_takes_the_session_the_system_line_named(tmp_path):
    h = _stream(tmp_path, _line({'type': 'system', 'subtype': 'init', 'session_id': 'sys-1'})
                + _line(_result(session_id=None)))
    assert ClaudeCodeAdapter().collect_result(h).session_ref == 'sys-1'


def test_a_truncated_last_line_is_not_read_and_the_complete_result_before_it_is(tmp_path):
    full = _line(_result(result='complete', session_id='s1',
                         usage={'input_tokens': 4}, total_cost_usd=0.5))
    h = _stream(tmp_path, full + b'{"type": "result", "subtype": "succ')
    got = ClaudeCodeAdapter().collect_result(h)
    assert got.reported_summary == 'complete'
    assert got.usage == {'input_tokens': 4, 'total_cost_usd': 0.5}


def test_the_rest_of_a_cut_line_is_read_once_it_is_written(tmp_path):
    first = _line(_result(result='first', session_id='s1'))
    second = _line(_result(result='second', session_id='s2'))
    h = _stream(tmp_path, first + second[:20])
    assert ClaudeCodeAdapter().collect_result(h).reported_summary == 'first'
    (tmp_path / 'stream.jsonl').write_bytes(first + second)
    assert ClaudeCodeAdapter().collect_result(h).reported_summary == 'second'


def test_a_run_whose_last_result_is_an_error_exits_1_whatever_the_child_code(tmp_path):
    h = _stream(tmp_path, _line(_result(is_error=True, subtype='error_during_execution')))
    assert ClaudeCodeAdapter().status(h).exit_code == 1


def test_a_result_line_that_is_not_json_is_no_result_and_the_run_reports_none(tmp_path):
    h = _stream(tmp_path, b'\xff\xfe not a result\n')
    got = ClaudeCodeAdapter().collect_result(h)
    assert got.usage_total is False and got.session_ref is None


def test_a_result_line_with_an_invalid_utf8_byte_still_reports_its_run(tmp_path):
    line = b'{"type": "result", "subtype": "success", "is_error": false, "result": "caf\xff", ' \
           b'"session_id": "s1"}\n'
    got = ClaudeCodeAdapter().collect_result(_stream(tmp_path, line))
    assert got.session_ref == 's1' and got.reported_summary.startswith('caf')


# ── policy-shaped: the owner decides these ──────────────────────────────────

@pytest.mark.xfail(strict=True, reason='adapter.py:308-311 (collect_result): a child that exits 0 '
                                       'with no result event at all is reported as exit_reason ok; '
                                       'whether a run that never reported its end is ok is the '
                                       'owner\'s call')
def test_a_zero_exit_with_no_result_event_is_not_reported_ok(tmp_path):
    h = _stream(tmp_path, _line({'type': 'system', 'subtype': 'init', 'session_id': 's1'}))
    (tmp_path / 'ended').write_text('{"exit_code": 0}', encoding='utf-8')
    assert ClaudeCodeAdapter().collect_result(h).exit_reason != 'ok'


@pytest.mark.xfail(strict=True, reason='base.py:649 MAX_LINE 8 MiB and base._step: a final result '
                                       'line over MAX_LINE is dropped to a stderr note, so its '
                                       'usage and cost are never counted; the cap versus a '
                                       'long result is the owner\'s call')
def test_a_final_result_line_over_the_line_cap_still_counts_its_cost(tmp_path):
    big = _result(result='x' * (base.MAX_LINE + 1024), total_cost_usd=0.25,
                  usage={'input_tokens': 9})
    got = ClaudeCodeAdapter().collect_result(_stream(tmp_path, _line(big)))
    assert got.usage.get('total_cost_usd') == 0.25
