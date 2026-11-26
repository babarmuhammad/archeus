import io
import sys
import types

from claude_sessions import testfilter_filter as tfl


class _StrictBuffer(io.BufferedReader):
    """Fails the test if the filter reads the whole stream in one call."""

    def read(self, size=-1):
        if size is None or size < 0:
            raise AssertionError('whole stream read')
        return super().read(size)


def test_filter_streams_stdin_and_keeps_failures_plus_tail(monkeypatch, capsys):
    lines = [f'FAILED t{i}' for i in range(1000)] + [f'summary {i}' for i in range(10)]
    data = ('\n'.join(lines) + '\n').encode('utf-8')
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=_StrictBuffer(io.BytesIO(data))))

    assert tfl.main() == 0

    out = capsys.readouterr().out.splitlines()
    expected = ([f'FAILED t{i}' for i in range(tfl.MAX_LINES)]
                + [f'summary {i}' for i in range(10)]
                + ['[archeus testfilter: 600 lines suppressed]'])
    assert out == expected
