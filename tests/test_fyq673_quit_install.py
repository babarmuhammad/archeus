"""fyq673: the quit-time self-install is registered only when the version check started.

When the background check cannot start, update_on_quit must not be armed: it
would stage an install from a cached answer that this launch never checked.
"""

import ast
from pathlib import Path

MAIN = Path(__file__).resolve().parents[1] / 'claude_sessions' / 'main.py'


def _calls(node, attr):
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == attr
               for n in ast.walk(node))


def test_quit_install_is_registered_inside_the_guard_of_the_version_check():
    tree = ast.parse(MAIN.read_text(encoding='utf-8'))
    guarded = [n for n in ast.walk(tree)
               if isinstance(n, ast.Try) and any(_calls(s, 'start_background_check') for s in n.body)]
    assert len(guarded) == 1
    assert any(_calls(s, 'register') for s in guarded[0].body)
