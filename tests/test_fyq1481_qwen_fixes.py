"""fyq1481 (triage-fyq1481): Qwen review defects T-2726 F1 and F9, T-2730 F-1, T-2728 J8."""
import codecs
import io
import json

import pytest

from archeus.core.application import executions as X
from claude_sessions import events, gateway, jsonstore, memory, quota, ui


# ── T-2726 F1 (superseded by owner Q320, 2026-12-12): a dropped data frame after the finish
# chunk does not fail a [DONE] reply already served in full; the reply ends normally ──

def test_a_lost_frame_after_the_finish_chunk_ends_normally_at_done(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    body = (b'data: {"choices": [{"delta": {}, "finish_reason": "stop"}]}\n'
            b'data: ' + b'x' * 200 + b'\n'
            b'data: [DONE]\n')
    assert len(list(gateway.iter_sse(io.BytesIO(body)))) == 1


# ── T-2726 F9: the open-pipe note is not stderr, so a stdout refusal still reaches the latch ──

def test_a_stdout_refusal_survives_the_open_pipe_note(monkeypatch):
    refusal = json.dumps({
        'is_error': True,
        'result': "You've hit your session limit · resets 2:30am (Europe/Rome)",
    })
    note = 'output still open after the kill: a descendant holds the pipe'
    monkeypatch.setattr(memory, 'last_call_error', None)
    monkeypatch.setattr(quota, 'note_failure', lambda *a: None)
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)
    ui._note_failure(['claude', '-p'], {}, 1, [note], [refusal])
    assert 'session limit' in memory.last_call_error
    assert 'output still open' not in memory.last_call_error


# ── T-2730 F-1: find.cmd split from -delete across fields is a recursive delete ──

@pytest.mark.parametrize('tool_input', [
    {'command': 'find.cmd .', 'script': '-delete'},
    {'command': 'find.cmd', 'script': '. -delete'},
])
def test_a_find_cmd_deleter_split_across_fields_is_destructive(tool_input):
    assert X._recursive_delete('Bash', tool_input) is not None


# ── T-2728 J8: a UTF-16 state file loads instead of being moved aside as corrupt ──

@pytest.mark.parametrize('prefix', [codecs.BOM_UTF16_LE, b''], ids=['bom', 'bomless'])
def test_a_utf16_state_file_loads(tmp_path, prefix):
    path = tmp_path / 'state.json'
    path.write_bytes(prefix + json.dumps({'a': 1}).encode('utf-16-le'))
    assert jsonstore.load(str(path), default={}) == {'a': 1}
    assert path.exists()


def test_an_undecodable_state_file_is_still_quarantined(tmp_path):
    path = tmp_path / 'state.json'
    path.write_bytes(b'\x80\x81\x82\x83')
    assert jsonstore.load(str(path), default={}) == {}
    assert not path.exists()
    assert jsonstore.last_corruption
