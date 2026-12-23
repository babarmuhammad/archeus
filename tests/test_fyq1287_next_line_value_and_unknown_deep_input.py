"""fyq1287 (owner answers 2026-12-09, Q116 and Q117).

Q117: a guard that cannot flatten an unknown tool's input refuses, with the same message
as the json.loads path. Q116: the first token of the line after a key whose separator ends
a line is a value, even with no digit, unless that line is a key line or a heading.
"""

import io
import sys

import pytest

from archeus.core.redact import redact
from claude_sessions import guard_hook


@pytest.fixture
def run_guard(monkeypatch, capsys):
    def _run(raw, pattern='x', msg='blocked'):
        monkeypatch.setattr(sys, 'argv', ['guard_hook.py', 'command', pattern, msg])
        monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw.encode('utf-8'))))
        code = guard_hook.main()
        return code, capsys.readouterr().err
    return _run


def test_unknown_tool_whose_input_cannot_be_flattened_is_refused_with_message(run_guard, monkeypatch):
    def _boom(value):
        raise RecursionError('too deep')
    monkeypatch.setattr(guard_hook, '_flat', _boom)
    code, err = run_guard('{"tool_name":"mcp__demo__run","tool_input":{"command":"git status"}}')
    assert code == 2
    assert err == 'archeus: guard input is nested too deeply to read, refused\n'


def test_unknown_tool_with_real_deep_input_is_refused(run_guard):
    # on Python 3.12 and later json.loads reads this and _flat overflows; the refusal holds either way
    raw = '{"tool_name":"mcp__demo__run","tool_input":{"command":' + '[' * 5000 + '"git status"' + ']' * 5000 + '}}'
    code, _ = run_guard(raw)
    assert code == 2


@pytest.mark.parametrize('text, out', [
    ('password=\ncorrecthorse battery (note)', 'password=\n[redacted] battery (note)'),
    ('api_key = \ncorrecthorse battery\n', 'api_key = \n[redacted] battery\n'),
    ('password:\nhunter two words\n', 'password:\n[redacted] two words\n'),
    ('"token":\nhunter two words\n', '"token":\n[redacted] two words\n'),
])
def test_plain_word_passphrase_on_the_line_after_a_separator_is_masked(text, out):
    assert redact(text) == out


@pytest.mark.parametrize('text', [
    'password=\n# Heading with words\n',
    'password=\n\nplain words here\n',
    'password=\nHOST=local and words\n',
    'password=\nDB_HOST: local words\n',
])
def test_heading_or_key_line_after_a_separator_is_not_masked(text):
    assert redact(text) == text
