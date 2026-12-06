import io
import json
import sys
import types

import pytest

from claude_sessions import testfilter_hook as th


def _rewritten(monkeypatch, capsys, command):
    data = json.dumps({'tool_input': {'command': command}}).encode('utf-8')
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=io.BytesIO(data)))
    th.main()
    return 'updatedInput' in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason='OWNER: the hand-off on any "<" also skips a pytest node id '
                   'such as test_x[<lambda>0]; test_testfilter_stdin_denylist pins that a stdin '
                   'redirect is never rewritten. Recommendation: hand off on a "<" outside quotes '
                   'and outside [...] only.')
def test_a_less_than_in_a_node_id_still_gets_the_filter(monkeypatch, capsys):
    assert _rewritten(monkeypatch, capsys, 'pytest "tests/t.py::test_x[<lambda>0]" -q')


def test_a_heredoc_is_still_handed_off(monkeypatch, capsys):
    assert not _rewritten(monkeypatch, capsys, 'pytest tests/t.py <<EOF -q')
