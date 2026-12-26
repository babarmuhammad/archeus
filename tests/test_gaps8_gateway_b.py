"""Anthropic to OpenAI request translation (T-1325).

Source slice: claude_sessions/gateway.py lines 139-215, to_openai_request.
Selected branches, denial and fail-closed first:

  161-162  thinking and redacted_thinking never reach any OpenAI message, tool-call turn included
  176-185  an image block is dropped under warn key 'blk:image' while the text still translates
  186-190  an assistant turn with no text gives content None and keeps tool_calls
  170-175, 194  tool_result becomes role tool messages ahead of the user text in the same turn
  163-169  tool_use arguments are JSON text; a missing input becomes '{}'
  153-155  string content passes through unchanged, even when empty
  199-205  nameless tools are dropped; a missing input_schema becomes {}
  145-148  an array system is flattened into one system message; an empty system adds none
  206-209  max_tokens is omitted when absent; temperature 0 is kept
  212-214  cache_control warns once under key 'cache' and is not forwarded

Seam: gateway._emit records warning lines and gateway._warned is a fresh set per
test, so the real once-per-key logic runs and is observed.

Round 11 of T-1325, same file. The line numbers above are the ones given for tip
6b1a30b8. In THIS working tree `to_openai_request` is claude_sessions/gateway.py
lines 167-243 — 77 lines, the same count, offset by 28 (the tip given above could
not be checked here: this container has no git). The ten tests appended below are
the branches inside that slice that neither tests/test_gateway.py nor the ten tests
above covers, and they use the named seam: gateway._warn_once replaced by a
recording list.

  174-176  a non-text entry in the system array is flattened OUT, and a system
           that flattens to nothing adds no system message at all
  189-190  a thinking / redacted_thinking block in a USER turn is dropped in
           silence — no _warn_once call — while the results and text translate
  198-203 + 214-218  a tool_result collected inside an ASSISTANT turn is dropped
           with that turn: no orphan role=tool message is ever emitted
  198-203 + 222-225  role=tool messages are emitted before the user text
           whatever the block order, array order kept, a missing tool_use_id
           becomes '' rather than dropping the result
  179      a message that omits its role is treated as user, so its results are
           not silently swallowed by the assistant branch
  180-185 + 214-225  an empty user turn emits NO message; an empty assistant
           turn keeps content None. A bare body emits {'model','messages'} only
  227-233  a tools array that keeps no named tool is still sent as []; the
           caller's body is not mutated
  234-237  a falsy-but-present max_tokens is omitted; an explicit null
           temperature is omitted while 0 is kept
  238-239  stream is emitted only when truthy, and always as the literal True
  204-213 + 240-242  the two drop warnings are the only side effect: no upstream
           call, no subprocess, nothing printed while translating
"""
import copy
import json
import subprocess
import urllib.request

import pytest

from claude_sessions import gateway


@pytest.fixture
def warned(monkeypatch):
    lines = []
    monkeypatch.setattr(gateway, '_warned', set())
    monkeypatch.setattr(gateway, '_emit', lines.append)
    return lines


def test_thinking_blocks_never_reach_a_tool_call_turn(warned):
    out = gateway.to_openai_request({'model': 'm', 'messages': [{'role': 'assistant', 'content': [
        {'type': 'thinking', 'thinking': 'secret-plan', 'signature': 'sig-x'},
        {'type': 'redacted_thinking', 'data': 'opaque-blob'},
        {'type': 'text', 'text': 'checking'},
        {'type': 'tool_use', 'id': 'tu_9', 'name': 'Bash', 'input': {'cmd': 'ls'}}]}]})
    assert len(out['messages']) == 1
    m = out['messages'][0]
    assert m['content'] == 'checking'
    assert m['tool_calls'][0]['id'] == 'tu_9'
    blob = json.dumps(out)
    for leaked in ('secret-plan', 'sig-x', 'opaque-blob'):
        assert leaked not in blob
    assert gateway._warned == set()
    assert warned == []


def test_an_image_is_reported_under_its_own_key_while_the_text_still_translates(warned):
    out = gateway.to_openai_request({'model': 'm', 'messages': [{'role': 'user', 'content': [
        {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': 'AAAA'}},
        {'type': 'text', 'text': 'describe it'}]}]})
    assert out['messages'] == [{'role': 'user', 'content': 'describe it'}]
    assert gateway._warned == {'blk:image'}
    assert len(warned) == 1 and 'image' in warned[0]
    assert 'AAAA' not in json.dumps(out)


def test_an_assistant_turn_with_only_a_tool_call_has_null_content(warned):
    out = gateway.to_openai_request({'model': 'm', 'messages': [{'role': 'assistant', 'content': [
        {'type': 'tool_use', 'id': 't1', 'name': 'Read', 'input': {}}]}]})
    assert out['messages'] == [{'role': 'assistant', 'content': None, 'tool_calls': [
        {'id': 't1', 'type': 'function', 'function': {'name': 'Read', 'arguments': '{}'}}]}]


def test_every_tool_result_precedes_the_user_text_and_keeps_its_call_id(warned):
    out = gateway.to_openai_request({'model': 'm', 'messages': [{'role': 'user', 'content': [
        {'type': 'tool_result', 'tool_use_id': 'tu_1', 'content': [
            {'type': 'text', 'text': 'a'}, {'type': 'text', 'text': 'b'}]},
        {'type': 'tool_result', 'tool_use_id': 'tu_2', 'content': 'plain'},
        {'type': 'text', 'text': 'next'}]}]})
    assert out['messages'] == [
        {'role': 'tool', 'tool_call_id': 'tu_1', 'content': 'a\nb'},
        {'role': 'tool', 'tool_call_id': 'tu_2', 'content': 'plain'},
        {'role': 'user', 'content': 'next'}]


def test_tool_use_input_is_json_text_and_a_missing_input_is_an_empty_object(warned):
    out = gateway.to_openai_request({'model': 'm', 'messages': [{'role': 'assistant', 'content': [
        {'type': 'tool_use', 'id': 'a', 'name': 'N', 'input': {'path': 'x', 'n': 1}},
        {'type': 'tool_use', 'id': 'b', 'name': 'M'}]}]})
    calls = out['messages'][0]['tool_calls']
    assert calls[0]['function']['arguments'] == '{"path": "x", "n": 1}'
    assert calls[1]['function']['arguments'] == '{}'


def test_string_content_passes_through_unchanged_even_when_empty(warned):
    out = gateway.to_openai_request({'model': 'm', 'messages': [
        {'role': 'user', 'content': 'hi'}, {'role': 'assistant', 'content': ''}]})
    assert out['messages'] == [{'role': 'user', 'content': 'hi'},
                               {'role': 'assistant', 'content': ''}]


def test_a_nameless_tool_is_dropped_and_a_missing_schema_becomes_an_empty_object(warned):
    out = gateway.to_openai_request({'model': 'm', 'messages': [], 'tools': [
        {'description': 'no name'}, {'name': 'Glob', 'description': 'find'}]})
    assert out['tools'] == [{'type': 'function', 'function': {
        'name': 'Glob', 'description': 'find', 'parameters': {}}}]


def test_an_empty_system_adds_no_system_message_and_an_array_joins_in_order(warned):
    for system in (None, '', [], [{'type': 'text', 'text': ''}]):
        out = gateway.to_openai_request({'model': 'm', 'system': system,
                                         'messages': [{'role': 'user', 'content': 'hi'}]})
        assert out['messages'] == [{'role': 'user', 'content': 'hi'}]
    out = gateway.to_openai_request({'model': 'm', 'system': ['a', {'type': 'text', 'text': 'b'}],
                                     'messages': []})
    assert out['messages'] == [{'role': 'system', 'content': 'a\nb'}]


def test_max_tokens_is_omitted_when_absent_and_a_zero_temperature_survives(warned):
    out = gateway.to_openai_request({'model': 'm', 'messages': [], 'temperature': 0})
    assert 'max_tokens' not in out
    assert out['temperature'] == 0
    bare = gateway.to_openai_request({'model': 'm', 'messages': []})
    assert 'temperature' not in bare
    full = gateway.to_openai_request({'model': 'm', 'messages': [],
                                      'max_tokens': 64, 'temperature': 0.7})
    assert full['max_tokens'] == 64 and full['temperature'] == 0.7


def test_a_cache_control_on_a_message_block_warns_once_and_is_not_forwarded(warned):
    body = {'model': 'm', 'messages': [{'role': 'user', 'content': [
        {'type': 'text', 'text': 'x', 'cache_control': {'type': 'ephemeral'}}]}]}
    out = gateway.to_openai_request(body)
    gateway.to_openai_request(body)
    assert gateway._warned == {'cache'}
    assert len(warned) == 1 and 'cache_control' in warned[0]
    assert 'cache_control' not in json.dumps(out)
    assert out['messages'] == [{'role': 'user', 'content': 'x'}]


# ── round 11: the branches inside 167-243 that nothing above asserts ──────


@pytest.fixture
def warns(monkeypatch):
    """The named seam: gateway._warn_once becomes a recording list, so
    the warning path is observed as data — no stdout, no stderr, no network, and
    the caller cannot accidentally pass through the real `print`."""
    calls = []

    def _record(key, line):
        calls.append((key, line))

    monkeypatch.setattr(gateway, '_warn_once', _record)
    return calls


def _blob(out):
    return json.dumps(out, sort_keys=True)


# ── denial and fail-closed first ───────────────────────────────────────────

def test_a_thinking_block_in_a_user_turn_is_dropped_in_silence_and_never_forwarded(warns):
    """gateway.py:189-190 — the drop is a bare `continue`, and it has to stay
    silent: a thinking block carries a signature only Anthropic can verify, so it
    must never be replayed to another upstream, and it is dropped by design
    rather than by oversight, which is why it is NOT reported the way an `image`
    block is. tests/test_gateway.py:63 and the assistant-turn test above both
    leave this branch reachable-but-unasserted from a user turn, and neither one
    proves the drop is silent."""
    out = gateway.to_openai_request({'model': 'm', 'messages': [{'role': 'user', 'content': [
        {'type': 'thinking', 'thinking': 'RED-reasoning', 'signature': 'RED-signature'},
        {'type': 'redacted_thinking', 'data': 'RED-opaque'},
        {'type': 'tool_result', 'tool_use_id': 'tu_1', 'content': 'the tool said'},
        {'type': 'text', 'text': 'and now?'}]}]})
    assert out['messages'] == [
        {'role': 'tool', 'tool_call_id': 'tu_1', 'content': 'the tool said'},
        {'role': 'user', 'content': 'and now?'}]
    for leaked in ('RED-reasoning', 'RED-signature', 'RED-opaque'):
        assert leaked not in _blob(out)
    assert warns == []                       # 204-213 is the only branch allowed to speak


def test_a_system_entry_that_is_not_a_text_block_never_reaches_the_system_message(warns):
    """gateway.py:174-176 — the system array is Claude Code's, so it carries its
    attribution block first and anything else second. Flattening must keep the
    text and throw away the rest by value, and a system that flattens to nothing
    must add no message (an empty system message upstream is a 400 on several
    servers). tests/test_gateway.py:22 uses a text-only array, so neither the
    non-text entry nor the empty-flatten branch is pinned by it."""
    out = gateway.to_openai_request({
        'model': 'm',
        'system': [{'type': 'thinking', 'thinking': 'RED-reasoning'},
                   {'type': 'image', 'source': {'type': 'base64', 'data': 'RED-pixels'}},
                   None, 42,
                   'You are archeus.',
                   {'type': 'text', 'text': 'be brief'}],
        'messages': []})
    assert out['messages'] == [{'role': 'system', 'content': 'You are archeus.\nbe brief'}]
    for leaked in ('RED-reasoning', 'RED-pixels'):
        assert leaked not in _blob(out)
    for junk in (None, '', [], [None], [{'type': 'image', 'source': {'data': 'RED-pixels'}}]):
        out = gateway.to_openai_request({'model': 'm', 'system': junk,
                                         'messages': [{'role': 'user', 'content': 'hi'}]})
        assert [m['role'] for m in out['messages']] == ['user']
    assert warns == []


def test_translating_a_body_reaches_no_upstream_and_prints_nothing(warns, monkeypatch, capsys):
    """Absence of privileged side effects, gateway.py:159-162 + 204-213 +
    240-242. Translating is pure dict work; the only thing a request translation
    may do beyond building a dict is record a drop warning. If a future edit
    reaches for the upstream opener, spawns something, or prints from inside the
    translator, this test is the one that says so — the tests above all let the
    real `_warn_once` print.
    """

    def _forbidden(*args, **kwargs):
        raise AssertionError('request translation must not touch the network or spawn anything')

    monkeypatch.setattr(gateway._OPENER, 'open', _forbidden)
    monkeypatch.setattr(urllib.request, 'urlopen', _forbidden)
    monkeypatch.setattr(subprocess, 'Popen', _forbidden)
    monkeypatch.setattr(gateway, '_emit', _forbidden)
    body = {'model': 'm',
            'system': [{'type': 'text', 'text': 'sys', 'cache_control': {'type': 'ephemeral'}}],
            'messages': [{'role': 'user', 'content': [
                {'type': 'image', 'source': {'type': 'base64', 'data': 'RED-pixels'}},
                {'type': 'text', 'text': 'look'}]}],
            'tools': [{'name': 'Read', 'input_schema': {'type': 'object'}}],
            'max_tokens': 32, 'stream': True}
    before = copy.deepcopy(body)
    out = gateway.to_openai_request(body)
    assert body == before                            # the caller's payload is not rewritten
    assert [key for key, _line in warns] == ['blk:image', 'cache']
    assert 'RED-pixels' not in _blob(out)
    assert 'cache_control' not in _blob(out)
    assert out['tools'][0]['function']['name'] == 'Read'
    assert out['stream'] is True and out['max_tokens'] == 32
    captured = capsys.readouterr()
    assert captured.out == '' and captured.err == ''


# ── state and order: the tool pairing that breaks a turn when it is wrong ──

def test_a_tool_result_inside_an_assistant_turn_is_dropped_with_the_turn_and_leaves_no_orphan(warns):
    """gateway.py:198-203 collects results, 214-218 is the assistant branch and
    it does not emit them. Upstream pairs a result to the call that precedes it,
    so a role=tool message emitted from inside an assistant turn is the orphan
    that makes the whole request a 400. The test above covers an assistant turn
    without results; tests/test_gateway.py:36 puts its results in the user turn.
    Also pins 191-197: a tool_use with no id and no name keeps '' placeholders
    rather than losing its place in the array."""
    body = {'model': 'm', 'messages': [{'role': 'assistant', 'content': [
        {'type': 'tool_result', 'tool_use_id': 'tu_1', 'content': 'RED-result-body'},
        {'type': 'text', 'text': 'let me run that'},
        {'type': 'tool_use', 'name': 'Bash'}]}]}
    before = copy.deepcopy(body)
    out = gateway.to_openai_request(body)
    assert body == before
    assert [m['role'] for m in out['messages']] == ['assistant']
    assert out['messages'] == [{'role': 'assistant', 'content': 'let me run that',
                                'tool_calls': [{'id': '', 'type': 'function',
                                                'function': {'name': 'Bash',
                                                             'arguments': '{}'}}]}]
    assert 'RED-result-body' not in _blob(out)
    assert warns == []


def test_result_messages_come_first_whatever_order_the_blocks_were_written_in(warns):
    """gateway.py:222-225 — `extend(tool_results)` before the joined user text,
    whatever order the blocks were written in, in array order, and a result with
    no tool_use_id keeps its place with an empty id instead of being dropped.
    tests/test_gateway.py:53 asserts only the role sequence for one result that
    was already written first; the test above covers two results that were.
    Also pins that an `image` nested in a tool_result is flattened away by the
    202 call and never reaches the 204-213 warning branch — the pixel bytes are
    gone and nothing says so, which is the behaviour a reviewer has to be able
    to see before changing."""
    out = gateway.to_openai_request({'model': 'm', 'messages': [{'role': 'user', 'content': [
        {'type': 'text', 'text': 'what did the tools say?'},
        {'type': 'text', 'text': ''},
        {'type': 'tool_result', 'tool_use_id': 'tu_b', 'content': [
            {'type': 'text', 'text': 'body-b'},
            {'type': 'image', 'source': {'type': 'base64', 'data': 'RED-pixels'}}]},
        {'type': 'tool_result', 'content': 'body-a'}]}]})
    assert out['messages'] == [
        {'role': 'tool', 'tool_call_id': 'tu_b', 'content': 'body-b'},
        {'role': 'tool', 'tool_call_id': '', 'content': 'body-a'},
        {'role': 'user', 'content': 'what did the tools say?'}]
    assert 'RED-pixels' not in _blob(out)
    assert warns == []


def test_a_message_that_omits_its_role_is_a_user_message_so_its_results_survive(warns):
    """gateway.py:179 — `msg.get('role') or 'user'`. Flip the default and the
    turn below lands in the assistant branch, where 214-218 quietly drops the
    tool result and the session deadlocks waiting for a result that was sent.
    Every translation test in the repo passes an explicit lowercase role, so this
    `or` has never been asserted."""
    out = gateway.to_openai_request({'model': 'm', 'messages': [
        {'content': [{'type': 'tool_result', 'tool_use_id': 'tu_1', 'content': 'r-one'},
                     {'type': 'text', 'text': 'go'}]},
        {'role': '', 'content': [{'type': 'text', 'text': 'and now'}]}]})
    assert out['messages'] == [
        {'role': 'tool', 'tool_call_id': 'tu_1', 'content': 'r-one'},
        {'role': 'user', 'content': 'go'},
        {'role': 'user', 'content': 'and now'}]
    assert warns == []


# ── boundaries ─────────────────────────────────────────────────────────────

def test_an_empty_user_turn_becomes_no_message_while_an_empty_assistant_turn_keeps_null_content(warns):
    """gateway.py:180-185 and 223-225 against 214-218. The two roles are not
    symmetric: an empty user turn emits NO message at all (the `if joined` guard
    is what stops an upstream 400), while an empty assistant turn is still
    emitted with content None, which is how a pure tool-call turn is spelled
    upstream. Inverting either side is invisible to every test above, which only
    ever feeds non-empty text or a plain string."""
    out = gateway.to_openai_request({'model': 'm', 'messages': [
        {'role': 'user'},
        {'role': 'user', 'content': None},
        {'role': 'user', 'content': []},
        {'role': 'user', 'content': [{'type': 'text', 'text': ''}, {'type': 'text'}]},
        {'role': 'assistant', 'content': []},
        {'role': 'assistant', 'content': [{'type': 'text', 'text': None}]}]})
    assert out['messages'] == [{'role': 'assistant', 'content': None},
                               {'role': 'assistant', 'content': None}]
    assert gateway.to_openai_request({'model': 'm'}) == {'model': 'm', 'messages': []}
    assert warns == []


def test_a_tools_array_that_keeps_no_named_tool_is_still_sent_as_an_empty_array(warns):
    """gateway.py:227-233. Two boundaries meet here and neither is covered: the
    name filter is truthiness, so a present-but-empty name is dropped like a
    missing one; and 228 tests the ARRAY, so an array whose every entry is
    dropped still forwards `"tools": []` rather than omitting the key — the
    difference decides whether a server treats the call as tool-capable. The
    test above drops one nameless tool next to a good one and never looks at
    the caller's body, which must come back unmutated."""
    body = {'model': 'm', 'messages': [], 'tools': [
        {'description': 'no name at all'},
        {'name': '', 'description': 'empty name', 'input_schema': None},
        {'name': 'Glob'}]}
    before = copy.deepcopy(body)
    out = gateway.to_openai_request(body)
    assert body == before
    assert out['tools'] == [{'type': 'function', 'function': {
        'name': 'Glob', 'description': '', 'parameters': {}}}]
    for tools in (None, []):
        assert 'tools' not in gateway.to_openai_request(
            {'model': 'm', 'messages': [], 'tools': tools})
    assert gateway.to_openai_request({'model': 'm', 'messages': [],
                                      'tools': [{'description': 'x'}]})['tools'] == []
    assert warns == []


def test_a_falsy_max_tokens_is_omitted_and_a_null_temperature_is_omitted_while_zero_is_kept(warns):
    """gateway.py:234-237. The two guards are deliberately different — max_tokens
    is truthiness, temperature is `is not None` — and the test above only
    checks max_tokens absent and temperature 0. Sending `max_tokens: 0` or
    `temperature: null` is what a server-side 400 looks like from this module,
    and both keys can only appear if a guard is widened."""
    for max_tokens in (None, 0, '', []):
        assert 'max_tokens' not in gateway.to_openai_request(
            {'model': 'm', 'messages': [], 'max_tokens': max_tokens})
    assert gateway.to_openai_request({'model': 'm', 'messages': [],
                                      'max_tokens': 8})['max_tokens'] == 8
    assert 'temperature' not in gateway.to_openai_request(
        {'model': 'm', 'messages': [], 'temperature': None})
    kept = gateway.to_openai_request({'model': 'm', 'messages': [], 'temperature': 0})
    assert 'temperature' in kept and kept['temperature'] == 0
    assert warns == []


def test_the_stream_flag_is_emitted_only_when_truthy_and_always_as_the_literal_true(warns):
    """gateway.py:238-239. `stream` selects whether the upstream answers with SSE
    at all, so forwarding the caller's raw value (a string, a 1) or forwarding
    `stream: false` for a client that asked for a stream are both silent
    turn-killers. Nothing in the request-translation tests touches this key —
    the stream tests in tests/test_gateway.py all start from the response side."""
    for stream in (True, 'always', 1, [1]):
        out = gateway.to_openai_request({'model': 'm', 'messages': [], 'stream': stream})
        assert out['stream'] is True
    for stream in (None, False, 0, ''):
        assert 'stream' not in gateway.to_openai_request(
            {'model': 'm', 'messages': [], 'stream': stream})
    assert 'stream' not in gateway.to_openai_request({'model': 'm', 'messages': []})
    assert warns == []
