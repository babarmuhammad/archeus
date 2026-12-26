"""PROPOSED-215-5: codex.launch_argv put any effort string into
`-c model_reasoning_effort=...`. The launch path guards it first (launch.py
drops values outside the harness list), but launch_argv itself did not check.
The scale is Codex's own (harnesses.HARNESSES['codex']['efforts']): the Claude
list has max and ultracode, which Codex rejects."""
import pytest

from claude_sessions import codex


@pytest.mark.parametrize('effort', ['max', 'ultracode', 'extreme', 'high\nx'])
def test_codex_argv_drops_effort_outside_codex_scale(effort):
    argv = codex.launch_argv('codex.exe', 'new', {'effort': effort}, '')
    assert not any('model_reasoning_effort' in a for a in argv)


def test_codex_argv_keeps_a_codex_effort():
    argv = codex.launch_argv('codex.exe', 'new', {'effort': 'high'}, '')
    assert argv[1:3] == ['-c', 'model_reasoning_effort=high']
