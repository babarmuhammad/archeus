"""T-3170 · claude_sessions/testfilter_hook.py:45-46: the denylist refuses `|`
and `>` but not `<`, so `pytest < notes.txt` survives the "already plumbed /
chained — hands off" screen and is rewritten with a stdin redirection the user
never typed.

Seams: claude_sessions.testfilter_hook.read_stdin_json (patched in-process),
stdout via capsys. main() is called in-process; no subprocess, no real stdin,
nothing is written — the hook only prints.

The rig below is COPIED (never imported) from
tests/test_gaps18_testfilter_hook_a.py:22-31.
"""

import json
import os
import sys

import pytest

from claude_sessions import testfilter_hook as tf

FILTER = os.path.join(os.path.dirname(os.path.abspath(tf.__file__)),
                      'testfilter_filter.py').replace('\\', '/')


def _run(monkeypatch, capsys, command):
    monkeypatch.setattr(tf, 'read_stdin_json',
                        lambda _s: {'tool_input': {'command': command}})
    assert tf.main() == 0
    return capsys.readouterr().out


def _rewritten(out):
    return json.loads(out)['hookSpecificOutput']['updatedInput']['command']


def _expected(command, py=None):
    py = (sys.executable if py is None else py).replace('\\', '/')
    return f'set -o pipefail; {command} 2>&1 | "{py}" "{FILTER}"  # archeus-testfilter'


def test_a_stdin_redirection_is_never_rewritten(monkeypatch, capsys):
    """F5: `<` is the other shell redirection operator and the denylist misses
    it, so the hook invents a stdin redirect the user never asked for."""
    assert _run(monkeypatch, capsys, 'pytest < notes.txt') == ''


@pytest.mark.parametrize('command', [
    'python -m pytest tests/x < input.txt',      # the other _RUNNERS spelling
    'pytest --tb=short </dev/null',               # no spaces around `<`
])
def test_b_other_stdin_redirection_shapes_are_refused_too(monkeypatch, capsys, command):
    assert _run(monkeypatch, capsys, command) == ''


@pytest.mark.parametrize('command', [
    'pytest -q | tee out',
    'pytest -q > log',
    'pytest -q; echo done',
    'pytest -q `date`',
    'pytest -q $(whoami)',
    'pytest -q  # archeus-testfilter',
    'pytest -q && make lint',
])
def test_c_existing_hands_off_reasons_stay_whole(monkeypatch, capsys, command):
    assert _run(monkeypatch, capsys, command) == ''


def test_d_plain_rewrite_survives(monkeypatch, capsys):
    """The added character may not widen into "refuse everything"."""
    assert _rewritten(_run(monkeypatch, capsys, 'pytest -q')) == _expected('pytest -q')
