import io
import sys

from claude_sessions import statusline


class _ClosedPipe(io.StringIO):
    def write(self, s):
        raise BrokenPipeError('reader went away')


def test_main_returns_zero_when_stdout_pipe_is_closed(monkeypatch):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(b'{}')))
    monkeypatch.setattr(sys, 'stdout', _ClosedPipe())
    assert statusline.main([]) == 0
