import io
import sys

import pytest


@pytest.mark.xfail(strict=True, reason='OWNER: test_tui_hooks.py:108 and test_gaps27_cs_guard_deny_a '
                   'pin allow (exit 0) on unparseable input; owner decides fail-closed')
def test_an_unparseable_guard_input_blocks_instead_of_allowing(monkeypatch):
    from claude_sessions import guard_hook
    monkeypatch.setattr(sys, 'argv', ['guard_hook', 'command', r'rm\s+-rf'])
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(b'not json')))
    assert guard_hook.main() == 2
