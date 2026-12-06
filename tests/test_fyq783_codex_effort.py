"""fyq783: the Codex launch drops a reasoning effort outside Codex's own scale.

Claude Code's `max` and `ultracode` must never reach `codex -c model_reasoning_effort=`.
The existing effort tests all use `high`, which is inside the scale, so they could not
tell this guard from no guard.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import codex


def _effort_args(effort):
    argv = codex.launch_argv('codex.exe', 'new', {'effort': effort}, '')
    return [argv[i + 1] for i, a in enumerate(argv) if a == '-c']


def test_a_codex_effort_inside_the_scale_is_passed_as_config():
    assert _effort_args('high') == ['model_reasoning_effort=high']


def test_a_claude_only_effort_is_not_passed_to_codex():
    for effort in ('max', 'ultracode', 'off'):
        assert _effort_args(effort) == [], effort
