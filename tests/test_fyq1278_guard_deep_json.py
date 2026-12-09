"""fyq1278 (P24, triage R1): a payload nested past the recursion limit must be refused.

json.loads raises RecursionError on very deep input. The guard used to catch that in
the broad parse except and exit 0 (allow) before any block rule ran, so the model could
bypass a block-* rule by nesting its command. A guard that cannot read its input refuses.
"""

import io
import sys

import pytest

from claude_sessions import guard_hook

DEPTH = 2000


@pytest.fixture
def run_guard(monkeypatch, capsys):
    def _run(raw, pattern=r'rm\s+-rf', msg='blocked by archeus'):
        monkeypatch.setattr(sys, 'argv', ['guard_hook.py', 'command', pattern, msg])
        monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw.encode('utf-8'))))
        code = guard_hook.main()
        return code, capsys.readouterr().err
    return _run


def _nested_lists_in_command(depth=DEPTH):
    return ('{"tool_name":"Bash","tool_input":{"command":' + '[' * depth + '"rm -rf /"'
            + ']' * depth + '}}')


def _nested_dicts_in_input(depth=DEPTH):
    return ('{"tool_name":"Bash","tool_input":{"command":"rm -rf /","extra":' + '{"a":' * depth
            + '1' + '}' * depth + '}}')


def test_command_nested_under_lists_past_the_recursion_limit_is_refused(run_guard):
    code, err = run_guard(_nested_lists_in_command())
    assert code == 2
    assert err == 'archeus: guard input is nested too deeply to read, refused\n'


def test_dicts_nested_past_the_recursion_limit_in_tool_input_are_refused(run_guard):
    code, err = run_guard(_nested_dicts_in_input())
    assert code == 2
    assert 'nested too deeply' in err


def test_a_matching_bash_command_is_still_blocked(run_guard):
    code, err = run_guard('{"tool_name":"Bash","tool_input":{"command":"rm -rf build"}}',
                          msg='no rm -rf')
    assert code == 2
    assert err == 'archeus: no rm -rf\n'


def test_a_non_matching_bash_command_is_still_allowed(run_guard):
    code, err = run_guard('{"tool_name":"Bash","tool_input":{"command":"git status"}}')
    assert code == 0
    assert err == ''


@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq1140_guard_rules.py '
                   'test_unknown_tool_with_unreadable_input_is_allowed_without_traceback pins '
                   'allow (exit 0) when _flat raises RecursionError for an unknown tool; '
                   'recommendation: refuse (exit 2) like the json.loads path')
def test_unknown_tool_whose_flatten_raises_recursion_error_is_refused(run_guard, monkeypatch):
    def _boom(value):
        raise RecursionError('too deep')
    monkeypatch.setattr(guard_hook, '_flat', _boom)
    code, _ = run_guard('{"tool_input":{"command":"rm -rf /"}}')
    assert code == 2
