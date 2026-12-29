"""T-3140: repository_graph refuses malformed focus paths before the graph is asked.
Empty segments ('a//b', 'a/') and a NUL byte passed the validator in routes.py."""
import contextlib
from types import SimpleNamespace

import pytest

from archeus.api import routes

CONN = object()


def _req(focus):
    db = SimpleNamespace(read=lambda: contextlib.nullcontext(CONN))
    return SimpleNamespace(query={'focus': [focus]}, params={'id': 'repo_1'},
                           api=SimpleNamespace(db=db))


def _recorder(monkeypatch):
    calls = []

    def fake(conn, repository_id, read, focus, depth, limit):
        calls.append(focus)
        return {}
    monkeypatch.setattr(routes.graph, 'repository_graph', fake)
    return calls


@pytest.mark.parametrize('focus', ['a//b', 'a/', 'a/\x00b', '\x00'],
                         ids=['inner-empty', 'trailing-empty', 'inner-nul', 'bare-nul'])
def test_malformed_focus_is_refused_before_the_graph(monkeypatch, focus):
    calls = _recorder(monkeypatch)
    with pytest.raises(routes.Invalid):
        routes.repository_graph(_req(focus))
    assert calls == []


@pytest.mark.parametrize('focus', ['src/main.py', ''])
def test_clean_or_absent_focus_reaches_the_graph(monkeypatch, focus):
    calls = _recorder(monkeypatch)
    assert routes.repository_graph(_req(focus)) == (200, {})
    assert calls == [focus]
