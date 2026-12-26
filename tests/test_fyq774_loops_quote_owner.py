"""fyq774 OWNER pin: loops._quote_win (test_gaps9_loops_a.py pins its quote-only-when-spaced rule)
does not double a trailing backslash before the closing quote, so a cfgdir ending in '\' with a
space shifts the schtasks /tr command line. The fix (subprocess.list2cmdline) changes the pinned
output, so it waits for the owner.
"""

import subprocess

import pytest

from claude_sessions import loops


@pytest.mark.xfail(strict=True, reason='OWNER: _quote_win quoting is pinned by test_gaps9_loops_a.py')
def test_quote_win_escapes_a_trailing_backslash_before_the_closing_quote():
    argv = ['C:/x/claude.exe', '--cfgdir', 'C:/My Accounts/.claude\\']
    assert loops._quote_win(argv) == subprocess.list2cmdline(argv)
