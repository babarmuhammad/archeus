"""T-2076 (gaps27 follow-ups, P20): three defects found after the gaps27 slices.

- gui_api.py api_agent_read / api_agent_delete call `.lower()` on the `file`
  value before any type check, so a JSON null or number answers 500 instead of 400.
- harnesses/calls.py _failed passes the raw `reason` / `error` to CallResult.detail,
  unredacted, on the timeout, unavailable, model and failed paths.
- claude_sessions/launch.py appends the interactive opening message after `--`
  with no NUL check, while every other launch value is refused on NUL.

Stand-ins only: no process starts, no home is read, no model is called.
"""

import pytest

from archeus.harnesses import calls
from archeus.harnesses.sessions import ClaudeCodeSessions, SessionSpec
from claude_sessions import gui_api, launch as launch_mod, llmcall

SECRET = 'sk-ant-abcdefghijklmnopqrstuvwx'


def _result(rc=0, stdout='', reason='', error='', timed_out=False):
    return llmcall.Result(rc, stdout, reason, error, timed_out)


@pytest.mark.parametrize('value', [None, 5])
def test_agent_read_refuses_a_non_string_file_as_bad_request(value):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agent_read, {'file': value}, None)


@pytest.mark.parametrize('value', [None, 7])
def test_agent_delete_refuses_a_non_string_file_as_bad_request(value):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agent_delete, {}, {'file': value})


@pytest.mark.parametrize('result', [
    _result(rc=None, error='timed out with ' + SECRET, timed_out=True),
    _result(rc=None, error='could not start with ' + SECRET),
    _result(rc=1, reason='Model "' + SECRET + '" is unknown to this account'),
    _result(rc=1, reason='the call failed with ' + SECRET),
    _result(rc=1, error='the call failed with ' + SECRET),
], ids=['timeout', 'unavailable', 'model-unavailable', 'failed-reason', 'failed-error'])
def test_failed_detail_is_redacted_on_every_path(result):
    got = calls._failed(result)
    assert got.error is not None
    assert SECRET not in got.detail
    assert SECRET[len('sk-ant-'):] not in got.detail


def test_opening_with_a_nul_byte_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(launch_mod, 'get_claude_exe', lambda: 'claude-exe')
    spec = SessionSpec('ses_1', str(tmp_path), home=str(tmp_path / 'cfg'),
                       opening='hello\x00--dangerously-skip-permissions')
    with pytest.raises(RuntimeError, match='NUL byte'):
        ClaudeCodeSessions().launch_argv(spec)
