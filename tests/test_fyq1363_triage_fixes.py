"""pv20-fyq1363 (P24 fix, r65 F3/F4/F7/F9/F10/F11 in mcp, r65 F2-F4 and r66 F5 in flowgraph).

mask_detail: a BOM or Unicode space in front of a label, a non-key before the separator,
several KEY=VALUE pairs on one inline line, and the flowgraph pairing cap and negative
offset."""

import json

import pytest

from claude_sessions import flowgraph, mcp


def _claude_line(n, block):
    return json.dumps({'type': 'assistant' if block['type'] == 'tool_use' else 'user',
                       'timestamp': f'2026-01-01T00:00:{n:02d}Z',
                       'message': {'role': 'assistant' if block['type'] == 'tool_use' else 'user',
                                   'content': [block]}}) + '\n'


def _pairs_transcript(path):
    # c1..c4 are calls; the result for c3 arrives after c4 is opened
    lines = [_claude_line(i, {'type': 'tool_use', 'id': f'c{i}', 'name': 'Bash',
                              'input': {'command': 'x'}}) for i in (1, 2, 3, 4)]
    lines.append(_claude_line(5, {'type': 'tool_result', 'tool_use_id': 'c3', 'content': 'ok'}))
    path.write_text(''.join(lines), encoding='utf-8')
    return path


def test_pending_call_survives_the_cap_when_a_newer_call_is_opened(tmp_path, monkeypatch):
    monkeypatch.setattr(flowgraph, '_MAP_CAP', 2)
    path = _pairs_transcript(tmp_path / 't.jsonl')
    results = [e for e in flowgraph.build_events(path) if e['type'] == 'result']
    assert results and results[0].get('dur') is not None


def test_offset_events_carry_no_pairing_across_the_offset(tmp_path):
    # characterisation of the documented offset contract: a result whose call is before
    # the offset gets no dur or ref; the same file parsed from 0 pairs it
    path = tmp_path / 't.jsonl'
    path.write_text(_claude_line(1, {'type': 'tool_use', 'id': 'c1', 'name': 'Bash',
                                     'input': {'command': 'x'}})
                    + _claude_line(2, {'type': 'tool_result', 'tool_use_id': 'c1', 'content': 'ok'}),
                    encoding='utf-8')
    from_zero = [e for e in flowgraph.build_events(path) if e['type'] == 'result']
    after_call = [e for e in flowgraph.build_events(path, offset=1) if e['type'] == 'result']
    assert from_zero[0].get('dur') is not None
    assert after_call[0].get('dur') is None and after_call[0].get('ref') is None


@pytest.mark.xfail(strict=True, reason='OWNER: a negative offset should mean from the start; '
                   'tests/test_fyq1328_gateway_omniroute_flow_hook.py:92 and :99 pin the clamp to 0. '
                   'Recommend: owner decides; if from-the-start, drop the clamp and change those two pins')
def test_negative_offset_returns_every_event(tmp_path, monkeypatch):
    path = tmp_path / 't.jsonl'
    path.write_text('{}\n', encoding='utf-8')
    events = [{'o': 0, 'kind': 'prompt'}, {'o': 1, 'kind': 'tool'}, {'o': 2, 'kind': 'result'}]
    monkeypatch.setitem(flowgraph._PARSERS, 'fake', lambda p, offset: iter(events))
    out, cursor = flowgraph.tail_events(path, -1, harness='fake')
    assert [e['o'] for e in out] == [0, 1, 2]
    assert cursor == 2


def test_bom_before_the_label_still_arms_and_masks():
    out = mcp.mask_detail('﻿Environment: TOKEN=zzbom1\nStatus: ok\n')
    assert 'zzbom1' not in out
    assert 'Environment: TOKEN=[redacted]' in out.splitlines()


def test_bom_before_an_indented_label_arms_its_block():
    out = mcp.mask_detail('﻿  Environment:\n    TOKEN_B=zzbom2\n  Status: ok\n')
    assert 'zzbom2' not in out
    assert '  Status: ok' in out.splitlines()


def test_em_space_before_the_label_arms_its_block():
    out = mcp.mask_detail(' Environment:\n    TOKEN_E=zzem1\n Status: ok\n')
    assert 'zzem1' not in out
    assert 'TOKEN_E=[redacted]' in out


def test_non_key_text_before_the_separator_is_masked_whole():
    out = mcp.mask_detail('Environment: tok/en=zzpw1\nStatus: ok\n')
    assert 'zzpw1' not in out
    assert 'tok/en' not in out
    assert 'Environment: [redacted]' in out.splitlines()


def test_only_the_first_inline_pair_keeps_its_key():
    # fyq1376 (T-2705 F3): later pairs on the line echo no identifier, so only the first key stays
    out = mcp.mask_detail('Environment: API_BASE=1 TOKEN=zzmulti\nStatus: ok\n')
    assert 'zzmulti' not in out
    assert 'TOKEN' not in out
    assert 'Environment: API_BASE=[redacted]' in out.splitlines()
