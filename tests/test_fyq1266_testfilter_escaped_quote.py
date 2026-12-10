import io
import json
import sys
import types

import pytest

from claude_sessions import testfilter_hook as th

_OWNER = ('OWNER: a # inside quotes is not a comment, so the rewrite is correct; this pin '
          'enshrined the old refusal. Recommendation: assert the rewrite keeps the quoted '
          'argument intact (see tests/test_fyq1329_triage_fixes.py)')


def _rewritten(monkeypatch, capsys, command):
    data = json.dumps({'tool_input': {'command': command}}).encode('utf-8')
    monkeypatch.setattr(sys, 'stdin', types.SimpleNamespace(buffer=io.BytesIO(data)))
    th.main()
    return 'updatedInput' in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=_OWNER)
def test_backslash_escaped_quote_before_hash_is_left_unchanged(monkeypatch, capsys):
    assert not _rewritten(monkeypatch, capsys, 'pytest "a\\" #b"')


def test_plain_trailing_comment_is_still_rewritten(monkeypatch, capsys):
    assert _rewritten(monkeypatch, capsys, 'pytest tests -q # note')


@pytest.mark.xfail(strict=True, reason=_OWNER)
def test_hash_inside_single_quotes_is_not_split(monkeypatch, capsys):
    assert not _rewritten(monkeypatch, capsys, "pytest -k 'a #b'")
