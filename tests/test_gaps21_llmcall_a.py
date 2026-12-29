"""T-1696: gap probes for claude_sessions/llmcall.py.

Selected branches (source lines in this worktree):
1. failure_reason 85-88: a dict under 'result' with a 'message' (the loop's dict arm for 'result').
2. failure_reason 90-93: an envelope with no text field comes back as the raw text.
3. run_headless 141-149 with capture off and no output: the error reads '(no output)' and
   Popen gets stdout=None, stderr=None.
4. run_headless 112-116 and 137: the prompt goes to communicate, cwd and env to Popen.
5. run_headless 137: the caller's timeout reaches communicate (the existing timeout test
   only checks the message text).
6. parse_json 185-189: a fenced object inside prose, and an unclosed fence.
7. unwrap_structured 224-226: an envelope with a null result falls back to the whole envelope.
8. unwrap_structured 222: a scalar structured_output is ignored and the result text is used.

Fake subprocess.Popen, fake proc.kill_tree, fake events.record and quota.note_failure.
No process is started and nothing is written outside tmp_path.

Covered elsewhere, not repeated: exit-zero, timeout message, cancel and kill paths, Popen
failure, the 300-character cut and the watcher thread (tests/test_gaps8_llmcall_b.py); the
'result' string winning and the nested error (tests/test_gaps8_llmcall_a.py:101-111);
the harness argv with no_tools (test_gaps8_llmcall_a.py:57); cost and slice helpers
(tests/test_gaps13_llmcall_a.py).
"""

import json
import subprocess

from claude_sessions import events, llmcall, proc, quota


class FakePopen:
    out = ''
    rc = 0
    last = None

    def __init__(self, cmd, **kw):
        self.cmd = cmd
        self.kw = kw
        self.returncode = FakePopen.rc
        self.input_seen = None
        self.timeout_seen = None
        FakePopen.last = self

    def communicate(self, input=None, timeout=None):
        self.input_seen = input
        self.timeout_seen = timeout
        return FakePopen.out, None

    def poll(self):
        return self.returncode


def _patch(monkeypatch, out='', rc=0):
    FakePopen.out = out
    FakePopen.rc = rc
    recorded = {'events': [], 'failures': []}
    monkeypatch.setattr(subprocess, 'Popen', FakePopen)
    monkeypatch.setattr(proc, 'kill_tree', lambda p: None)
    monkeypatch.setattr(events, 'record', lambda *a, **k: recorded['events'].append(a))
    monkeypatch.setattr(quota, 'note_failure', lambda *a, **k: recorded['failures'].append(a))
    return recorded


def test_a_result_object_with_a_message_is_the_reason():
    assert llmcall.failure_reason(json.dumps({'result': {'message': 'quota hit'}})) == 'quota hit'


def test_an_envelope_with_no_text_field_comes_back_as_raw():
    raw = json.dumps({'usage': {'input_tokens': 3}, 'stop_reason': 'end_turn'})
    assert llmcall.failure_reason(' ' + raw + '\n') == raw


def test_nonzero_exit_with_no_output_and_no_capture(monkeypatch):
    recorded = _patch(monkeypatch, out=None, rc=3)
    res = llmcall.run_headless(['claude', '-p'], 'x', capture_output=False)
    assert FakePopen.last.kw['stdout'] is None and FakePopen.last.kw['stderr'] is None
    assert res.returncode == 3
    assert res.stdout == '' and res.reason == ''
    assert res.error == 'claude exited 3: (no output)'
    assert recorded['events'] == [('subprocess', 'claude exited 3: (no output)')]


def test_prompt_cwd_and_env_reach_the_child(monkeypatch, tmp_path):
    _patch(monkeypatch, out='ok')
    res = llmcall.run_headless(['claude', '-p'], 'hello', cwd=str(tmp_path), env={'A': '1'})
    assert FakePopen.last.input_seen == 'hello'
    assert FakePopen.last.kw['cwd'] == str(tmp_path)
    assert FakePopen.last.kw['env'] == {'A': '1'}
    assert res == llmcall.Result(0, 'ok', '', '', False)


def test_the_callers_timeout_reaches_communicate(monkeypatch):
    _patch(monkeypatch, out='')
    llmcall.run_headless(['claude', '-p'], 'x', timeout=42)
    assert FakePopen.last.timeout_seen == 42


def test_a_fenced_object_inside_prose_is_recovered():
    text = 'Here it is:\n```json\n{"a": 1}\n```\nLet me know.'
    assert llmcall.parse_json(text) == {'a': 1}


def test_an_unclosed_fence_still_recovers_the_object():
    assert llmcall.parse_json('```json\n{"a": [1, 2]}') == {'a': [1, 2]}


def test_envelope_with_null_result_and_no_structured_output_comes_back_whole():
    raw = json.dumps({'result': None, 'total_cost_usd': 0.25})
    assert llmcall.unwrap_structured(raw) == ({'result': None, 'total_cost_usd': 0.25}, 0.25)


def test_a_scalar_structured_output_is_ignored_for_the_result_text():
    raw = json.dumps({'structured_output': 5, 'result': '{"k": 2}', 'total_cost_usd': 1})
    assert llmcall.unwrap_structured(raw) == ({'k': 2}, 1.0)
