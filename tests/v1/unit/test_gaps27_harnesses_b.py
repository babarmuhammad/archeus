"""Round-2 probes for the harness transcript and stream readers, the argv builders,
the Claude Code call adapter and the settings inventory: malformed JSONL (non-object
lines, BOM, CRLF, a truncated last line, invalid UTF-8, an over-long line), numbers
that are not counts, values of a type the branch does not expect, and argv or stored
text that carries what it should not. Fakes and tmp_path only: no process starts,
no network. Earlier probes (test_gaps27_harness_*, test_gaps_harnesses_*) are not
repeated here.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.redact import redact
from archeus.harnesses import base, sources
from archeus.harnesses import calls as calls_mod
from archeus.harnesses.claude_code import adapter as cc
from archeus.harnesses.sessions import ClaudeCodeSessions, FakeSessions, PiSessions, SessionSpec
from claude_sessions import config, launch as launch_mod, llmcall


def _write(path, data):
    path.write_bytes(data)
    return str(path)


def _spec(tmp_path, **kw):
    home = tmp_path / 'account-home'
    home.mkdir(exist_ok=True)
    kw.setdefault('account', base.AccountRef('claude_code:test', str(home)))
    kw.setdefault('task_contract', {'action_classes': [], 'estimate': 3})
    kw.setdefault('prompt', 'do the thing')
    return base.ExecutionSpec(execution_id=ids.new_id('execution'), workdir=str(tmp_path), **kw)


def _no_spawn(*_a, **_k):
    raise AssertionError('a process was started; this probe must never spawn')


def _call_spec(tmp_path):
    home = tmp_path / 'home'
    home.mkdir(exist_ok=True)
    return base.CallSpec(route_decision_id='rd_1', purpose='probe', prompt='say hi',
                         workdir=str(tmp_path), account=base.AccountRef('claude_code:t', str(home)))


def _patch_claude(monkeypatch, stdout):
    monkeypatch.setattr(calls_mod.config, 'get_claude_exe', lambda: 'claude-exe')
    monkeypatch.setattr(llmcall, 'run_headless', lambda *a, **k: SimpleNamespace(
        returncode=0, stdout=stdout, timed_out=False, reason=None, error=None))


def _result_event(usage_or_raw):
    evs = [e for e in cc.normalise({'type': 'result', 'result': 'ok', 'usage': usage_or_raw})
           if e['type'] == 'result']
    assert len(evs) == 1
    return evs[0]


# ── transcript readers: malformed JSONL ─────────────────────────────────────

def test_claude_turns_skip_non_object_lines_and_keep_the_turns_in_order(tmp_path):
    lines = [b'[1, 2]', b'"just a string"', b'42', b'null',
             json.dumps({'message': {'role': 'user', 'content': 'first'}}).encode(),
             json.dumps({'message': {'role': 'user',
                                     'content': [{'type': 'text', 'text': 'second'}]}}).encode()]
    data = b'\xef\xbb\xbf' + b'\r\n'.join(lines) + b'\r\n'
    data += b'\xff\xfe not utf-8\r\n'
    data += json.dumps({'message': {'role': 'assistant', 'content': 'third'}}).encode() + b'\r\n'
    data += b'{"message": {"role": "assist'
    path = _write(tmp_path / 't.jsonl', data)
    assert ClaudeCodeSessions().turns(path, 10) == [
        ('user', 'first'), ('user', 'second'), ('assistant', 'third')]


def test_pi_turns_read_past_a_bom_and_skip_non_object_and_truncated_lines(tmp_path):
    def msg(role, content):
        return {'type': 'message', 'message': {'role': role, 'content': content}}
    data = ('﻿' + json.dumps(msg('user', 'a')) + '\r\n' + '[]\r\n' + '"message"\r\n'
            + json.dumps(msg('assistant', [{'type': 'text', 'text': 'b'},
                                           {'type': 'tool_use'}])) + '\r\n'
            + json.dumps(msg('user', 5)) + '\r\n'
            + '{"type": "message", "message": {"role": "user", "con').encode('utf-8')
    path = _write(tmp_path / 'p.jsonl', data)
    assert PiSessions().turns(path, 10) == [('user', 'a'), ('assistant', 'b')]


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/sessions.py:126-128 FakeSessions.turns catches ValueError only; "
    "a line nested past the recursion limit raises RecursionError out of turns()"))
def test_fake_turns_skip_a_line_nested_past_the_recursion_limit(tmp_path):
    path = _write(tmp_path / 'deep.jsonl', ('[' * 100000 + ']' * 100000 + '\n'
                                           + json.dumps({'role': 'user', 'text': 'after'})
                                           + '\n').encode())
    assert FakeSessions().turns(path, 10) == [('user', 'after')]


def test_read_stream_reads_a_bom_crlf_bad_utf8_and_truncated_stream(tmp_path):
    good = {'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'ok'}]}}
    tail = b'{"type": "result", "tru'
    data = ('﻿'.encode() + json.dumps(good).encode() + b'\r\n'
            + b'\xff\xfe broken\r\n' + b'[1, 2]\r\n' + tail)
    events, offset = base.read_stream(_write(tmp_path / 'stream.jsonl', data))
    assert [e['type'] for e in events] == ['assistant', 'stderr', 'stderr']
    assert events[0]['message']['content'][0]['text'] == 'ok'
    assert events[2]['text'] == '[1, 2]'
    assert offset == len(data) - len(tail)


def test_read_stream_drops_an_over_long_line_to_its_end_and_reads_on(tmp_path, monkeypatch):
    monkeypatch.setattr(base, 'MAX_LINE', 128)
    long_line = b'{"type": "assistant", "text": "' + b'x' * 300 + b'"}\n'
    after = json.dumps({'type': 'assistant',
                        'message': {'content': [{'type': 'text', 'text': 'after'}]}}).encode()
    events, _ = base.read_stream(_write(tmp_path / 'long.jsonl', long_line + after + b'\n'))
    assert events[0]['type'] == 'stderr' and 'dropped' in events[0]['text']
    assert events[-1]['message']['content'][0]['text'] == 'after'


# ── stream normalisation: tool input, numbers ───────────────────────────────

def test_a_tool_call_whose_input_is_not_an_object_still_yields_its_event():
    raw = {'type': 'assistant', 'message': {'content': [
        {'type': 'tool_use', 'name': 'Bash', 'input': 'ls -la', 'id': 't1'},
        {'type': 'tool_use', 'name': 'Read', 'input': None, 'id': 't2'},
        {'type': 'tool_use', 'name': 'Glob', 'input': ['*.py'], 'id': 't3'},
        'not a block', None, 7]}}
    tools_seen = [e for e in cc.normalise(raw) if e['type'] == 'tool']
    assert [e['input'] for e in tools_seen] == ['ls -la', None, ['*.py']]
    assert cc.normalise({'type': 'assistant', 'message': {'content': 'plain text'}}) == []


def test_a_real_cost_is_kept_on_the_result_event():
    for cost in (0.0, 1.25):
        ev = [e for e in cc.normalise({'type': 'result', 'result': 'ok', 'total_cost_usd': cost})
              if e['type'] == 'result'][0]
        assert ev['usage']['total_cost_usd'] == cost


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:111-112 normalise copies a result's usage "
    "numbers unfiltered; calls.py:_usage keeps only finite non-negative int counts"))
@pytest.mark.parametrize('value', [float('nan'), float('inf'), -1, True, '12'],
                         ids=['nan', 'inf', 'negative', 'bool', 'str'])
def test_result_usage_keeps_only_token_counts(value):
    ev = _result_event({'input_tokens': value, 'output_tokens': 7})
    assert 'input_tokens' not in ev['usage']
    assert ev['usage']['output_tokens'] == 7


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:112-113 copies total_cost_usd unchecked; "
    "calls.py:132-134 keeps only a finite non-negative number"))
@pytest.mark.parametrize('cost', [float('nan'), float('inf'), -0.5, True, '1.25'],
                         ids=['nan', 'inf', 'negative', 'bool', 'str'])
def test_result_cost_is_a_finite_non_negative_number_or_absent(cost):
    raw = {'type': 'result', 'result': 'ok', 'total_cost_usd': cost}
    usage = [e for e in cc.normalise(raw) if e['type'] == 'result'][0]['usage']
    assert 'total_cost_usd' not in usage


# ── argv builders: values that start with '-', NUL, non-numbers ─────────────

@pytest.mark.parametrize('kw', [{'model': '-x'}, {'model': 'son\x00net'},
                                {'resume_ref': '--x'}, {'resume_ref': 'a\x00b'}],
                         ids=['model-dash', 'model-nul', 'resume-dash', 'resume-nul'])
def test_a_model_or_resume_ref_that_is_not_a_plain_value_is_refused(tmp_path, kw):
    spec = _spec(tmp_path, **kw)
    adapter = cc.ClaudeCodeAdapter(exe='claude')
    with pytest.raises(base.SpawnFailed):
        adapter.argv(spec, kw.get('resume_ref', 'sess'))


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:205-206 effort is appended unchecked; only "
    "model and session pass _plain_arg (line 199), so an option-shaped or NUL effort "
    "reaches argv as the value of --effort"))
@pytest.mark.parametrize('effort', ['-x', '--dangerously-skip-permissions', 'high\x00'],
                         ids=['short-dash', 'long-dash', 'nul'])
def test_an_effort_that_is_not_a_plain_value_is_refused(tmp_path, effort):
    adapter = cc.ClaudeCodeAdapter(exe='claude')
    with pytest.raises(base.SpawnFailed):
        adapter.argv(_spec(tmp_path, effort=effort), 'sess')


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:192 int(estimate) raises ValueError, TypeError "
    "or OverflowError for a non-numeric, null, NaN or infinite estimate; test_gaps14 pins the "
    "default bound of 60 for an unknown estimate"))
@pytest.mark.parametrize('estimate', ['abc', float('nan'), float('inf'), None],
                         ids=['word', 'nan', 'inf', 'none'])
def test_an_estimate_that_is_not_a_number_gets_the_default_turn_bound(tmp_path, estimate):
    spec = _spec(tmp_path, task_contract={'action_classes': [], 'estimate': estimate})
    a = cc.ClaudeCodeAdapter(exe='claude').argv(spec, 'sess')
    assert a[a.index('--max-turns') + 1] == '60'


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:173-176,181 writes the hook settings with "
    "write_json_atomic's False ignored (line 187); argv names a settings file that was never "
    "written, so the PreToolUse hook is absent, where flag_argv refuses the same failure"))
def test_a_settings_file_that_cannot_be_written_refuses_the_spawn(tmp_path, monkeypatch):
    monkeypatch.setattr(config, 'write_json_atomic', lambda *a, **k: False)
    spec = _spec(tmp_path, hook_settings=('python', 'hook.py'))
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter(exe='claude').argv(spec, 'sess')


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:243 (state or {}).get raises AttributeError for "
    "a resume state that is not a mapping, where resume promises SpawnFailed"))
def test_a_resume_state_that_is_not_a_mapping_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(base, 'spawn', _no_spawn)
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter(exe='claude').resume(_spec(tmp_path), ['ses_1'])


# ── session launch: the opening message ─────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/launch.py:222-223 appends the opening as '--' + prompt with no NUL check, "
    "where _value (launch.py:17-23) refuses NUL for every other value"))
def test_an_opening_message_with_a_nul_byte_never_reaches_argv(tmp_path, monkeypatch):
    monkeypatch.setattr(launch_mod, 'get_claude_exe', lambda: 'claude-exe')
    spec = SessionSpec('ses_1', str(tmp_path), home=str(tmp_path / 'cfg'), opening='hello\x00world')
    args = ClaudeCodeSessions().launch_argv(spec).argv
    assert not any('\x00' in a for a in args)


# ── settings inventory: hook shapes ─────────────────────────────────────────

@pytest.mark.parametrize('settings', [
    {'hooks': {'PreToolUse': 'abc'}},
    {'hooks': {'PreToolUse': ['x', 5, None]}},
    {'hooks': {'PreToolUse': [{'hooks': 'abc'}, 'x']}},
    {'hooks': ['not', 'an', 'object']},
], ids=['event-str', 'groups-of-scalars', 'hooks-str', 'hooks-list'])
def test_a_hooks_value_of_an_unexpected_shape_is_ignored_not_fatal(tmp_path, settings):
    home, work = tmp_path / 'home', tmp_path / 'work'
    home.mkdir()
    work.mkdir()
    (home / 'settings.json').write_text(json.dumps(settings), encoding='utf-8')
    inv = sources.take(str(home), str(work), (), managed=str(tmp_path / 'managed.json'))
    assert isinstance(inv['items'], list)
    assert not [i for i in inv['items'] if i['type'] == 'hook']


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/sources.py:173 iterates a group's hooks value without a type check, "
    "so a non-list hooks value raises TypeError out of take() and the whole inventory is lost"))
@pytest.mark.parametrize('hooks', [5, 1.5, True], ids=['int', 'float', 'bool'])
def test_a_hook_group_with_a_scalar_hooks_value_does_not_break_the_inventory(tmp_path, hooks):
    home, work = tmp_path / 'home', tmp_path / 'work'
    home.mkdir()
    work.mkdir()
    (home / 'settings.json').write_text(
        json.dumps({'hooks': {'PreToolUse': [{'hooks': hooks}]}}), encoding='utf-8')
    inv = sources.take(str(home), str(work), (), managed=str(tmp_path / 'managed.json'))
    assert isinstance(inv['items'], list)


# ── calls: what the adapter returns and what it lets through ────────────────

@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/calls.py:120 json.loads is guarded by ValueError only; an envelope "
    "nested past the recursion limit raises RecursionError out of call(), where the contract "
    "is a CallResult"))
def test_a_claude_envelope_nested_past_the_recursion_limit_is_a_result_not_a_crash(
        tmp_path, monkeypatch):
    _patch_claude(monkeypatch, '[' * 100000 + ']' * 100000)
    res = calls_mod.ClaudeCodeCaller().call(_call_spec(tmp_path))
    assert isinstance(res, base.CallResult)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/calls.py:126-127 returns an error envelope's text as CallResult.detail "
    "unredacted; Core stores that detail as the call's outcome reason (archeus/core/calls.py:146-148)"))
def test_an_error_envelope_detail_carries_no_unredacted_secret(tmp_path, monkeypatch):
    secret = 'sk-ant-api03-' + 'A' * 40
    assert redact(secret) != secret         # precondition: the house redactor knows this shape
    _patch_claude(monkeypatch, json.dumps({'is_error': True,
                                           'result': 'login failed with ' + secret}))
    res = calls_mod.ClaudeCodeCaller().call(_call_spec(tmp_path))
    assert res.error == 'failed'
    assert secret not in (res.detail or '')
