"""fyq1492: the history diff must not show an unreadable side as an empty file, and a
BOM-prefixed memory graph must diff by its facts, not by its lines."""
import json

import pytest

from claude_sessions import diffview, gui_api


@pytest.fixture
def proj(tmp_path, monkeypatch):
    monkeypatch.setattr(gui_api, '_known_project', lambda p: str(tmp_path))
    monkeypatch.setattr(gui_api, '_folder', lambda c, e: None)
    return tmp_path


def _diff(key):
    return gui_api.api_history_diff({'path': 'x', 'enc': 'x', 'key': key, 'ts': '1'}, {})


def _deleted(res):
    return [l for l in res.get('diff', []) if l.startswith('-') and not l.startswith('---')]


def test_unreadable_live_file_is_not_diffed_as_empty(proj, monkeypatch):
    (proj / 'CLAUDE.md').write_text('line one\nline two\n', encoding='utf-8')
    monkeypatch.setattr(diffview, 'read_version', lambda *a: 'line one\nline two\n')
    def denied(*a, **kw):
        raise PermissionError('denied')
    monkeypatch.setattr(gui_api.os, 'open', denied)
    res = _diff('claude_md')
    assert res.get('error')
    assert not _deleted(res)


def test_directory_at_live_path_is_not_diffed_as_empty(proj, monkeypatch):
    (proj / 'CLAUDE.md').mkdir()
    monkeypatch.setattr(diffview, 'read_version', lambda *a: 'line one\n')
    res = _diff('claude_md')
    assert res.get('error')
    assert not _deleted(res)


def test_truly_empty_live_file_still_diffs_as_empty(proj, monkeypatch):
    (proj / 'CLAUDE.md').write_text('', encoding='utf-8')
    monkeypatch.setattr(diffview, 'read_version', lambda *a: 'old line\n')
    res = _diff('claude_md')
    assert 'error' not in res
    assert '+old line' in res['diff']


def test_bom_graph_on_live_side_diffs_by_facts(proj, monkeypatch):
    live = proj / 'graph.json'
    graph = {'entities': [{'name': 'a', 'repo': 'r'}, {'name': 'b', 'repo': 'r'}], 'relations': []}
    live.write_bytes(b'\xef\xbb\xbf' + json.dumps(graph).encode('utf-8'))
    old = json.dumps({'entities': [{'name': 'a', 'repo': 'r'}], 'relations': []})
    monkeypatch.setattr(diffview, 'read_version', lambda *a: old)
    monkeypatch.setattr(diffview, 'target_path', lambda *a: str(live))
    res = _diff('memory_graph')
    assert '@@ what restoring would change @@' in res['diff']
    assert '- b' in res['diff']
