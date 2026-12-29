import io
import sys


def test_an_unparseable_guard_input_blocks_instead_of_allowing(monkeypatch):
    from claude_sessions import guard_hook
    monkeypatch.setattr(sys, 'argv', ['guard_hook', 'command', r'rm\s+-rf'])
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(b'not json')))
    assert guard_hook.main() == 2
