"""T-1608 — claude_sessions/search.py index build and the global search key loop
(lines 12-96: build_search_index, global_search).

Every path is under tmp_path. The session iterator, the disk cache save, the
name lookup and the project folder are replaced, so nothing touches ~/.claude
or the real stats cache, and no subprocess or network is used.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import ENTER, ESC, BACK, DOWN, typed, run_flow  # noqa: E402

from claude_sessions import render, search, store


def flat(*parts):
    out = []
    for p in parts:
        out.extend(p)
    return out


def _patch(monkeypatch, tmp_path, rows, partial_tail=False):
    """rows: dicts with sid, mtime, project, name, title, preview."""
    items = []
    for r in rows:
        ppath = str(tmp_path / r['project'])
        stats = {'title': r.get('title', ''), 'preview': r.get('preview', '')}
        items.append((r['mtime'], ppath, 'enc-' + r['project'], r['sid'], stats, str(tmp_path)))
    if partial_tail:
        items.append(None)
    names = {r['sid']: r.get('name', '') for r in rows}
    monkeypatch.setattr(search, 'iter_all_sessions', lambda entries, title='', silent=True: iter(items))
    monkeypatch.setattr(search, 'save_disk_cache', lambda: None)
    monkeypatch.setattr(store, 'project_folder', lambda cfgdir, enc: str(tmp_path))
    monkeypatch.setattr(search, 'load_name', lambda folder, sid: names.get(sid, ''))


ALPHA = {'sid': 's-alpha', 'mtime': 300, 'project': 'alpha', 'title': 'Fix login bug', 'preview': 'red'}
BETA = {'sid': 's-beta', 'mtime': 200, 'project': 'beta', 'title': 'Write docs', 'preview': 'blue'}
GAMMA = {'sid': 's-gamma', 'mtime': 100, 'project': 'gamma', 'title': 'Zebra notes', 'preview': ''}


def test_partial_sentinel_keeps_rows_and_flags_title(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [ALPHA, BETA], partial_tail=True)
    index, partial = search.build_search_index([])
    assert partial is True
    assert [r['sid'] for r in index] == ['s-alpha', 's-beta']

    _patch(monkeypatch, tmp_path, [ALPHA, BETA], partial_tail=True)
    result, cap, _ = run_flow(monkeypatch, flat(ESC), search.global_search, [])
    assert result is None
    assert 'SEARCH ALL SESSIONS (partial index)' in cap.plain


def test_complete_index_has_no_partial_title(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [ALPHA])
    result, cap, _ = run_flow(monkeypatch, flat(ESC), search.global_search, [])
    assert 'SEARCH ALL SESSIONS' in cap.plain
    assert 'partial' not in cap.plain


def test_multiword_query_is_and_and_case_insensitive(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [ALPHA, BETA])
    result, cap, _ = run_flow(monkeypatch, flat(typed('RED  Login'), ESC, ESC), search.global_search, [])
    assert '1 match(es)' in cap.plain


def test_blank_query_shows_full_index(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [ALPHA, BETA])
    result, cap, _ = run_flow(monkeypatch, flat(typed('   '), ESC), search.global_search, [])
    assert '2 match(es)' in cap.plain


@pytest.mark.parametrize('name, title, preview, sid, expected', [
    ('Named', 'T', 'P', 's-1', 'Named'),
    ('', 'Title', 'P', 's-1', 'Title'),
    ('', '', 'Prev', 's-1', 'Prev'),
    ('', '', '', 'abc', 'abc'),
    ('', '', '', '0123456789', '01234567'),
])
def test_display_fallback_chain(monkeypatch, tmp_path, name, title, preview, sid, expected):
    row = {'sid': sid, 'mtime': 1, 'project': 'p', 'name': name, 'title': title, 'preview': preview}
    _patch(monkeypatch, tmp_path, [row])
    index, _ = search.build_search_index([])
    assert index[0]['display'] == expected


def test_haystack_includes_project_basename_or_full_path(monkeypatch, tmp_path):
    proj_dir = str(tmp_path / 'Proj')
    row = {'sid': 's-1', 'mtime': 1, 'project': 'Proj', 'title': 'x'}
    _patch(monkeypatch, tmp_path, [row])
    index, _ = search.build_search_index([])
    assert 'proj' in index[0]['haystack']
    assert index[0]['project'] == 'Proj'

    trailing = str(tmp_path / 'Trail') + os.sep
    monkeypatch.setattr(search, 'iter_all_sessions',
                        lambda entries, title='', silent=True: iter([(1, trailing, 'e', 's-2', {'title': '', 'preview': ''}, str(tmp_path))]))
    index, _ = search.build_search_index([])
    assert index[0]['project'] == trailing
    assert trailing.lower() in index[0]['haystack']


def test_index_build_always_saves_disk_cache(monkeypatch, tmp_path):
    saves = []
    monkeypatch.setattr(search, 'save_disk_cache', lambda: saves.append(1))
    monkeypatch.setattr(search, 'iter_all_sessions', lambda entries, title='', silent=True: iter([]))
    search.build_search_index([])
    assert saves == [1]

    monkeypatch.setattr(search, 'iter_all_sessions', lambda entries, title='', silent=True: iter([None]))
    search.build_search_index([])
    assert saves == [1, 1]


def test_index_is_newest_first(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [GAMMA, ALPHA, BETA])
    index, _ = search.build_search_index([])
    assert [r['sid'] for r in index] == ['s-alpha', 's-beta', 's-gamma']


def test_more_line_when_matches_exceed_rows(monkeypatch, tmp_path):
    rows = [{'sid': f's-{i}', 'mtime': 100 - i, 'project': f'p{i}', 'title': f't{i}'} for i in range(7)]
    _patch(monkeypatch, tmp_path, rows)
    monkeypatch.setattr(render, 'frame_height', lambda: 0)
    result, cap, _ = run_flow(monkeypatch, flat(ESC), search.global_search, [])
    assert '… 2 more' in cap.plain


def test_enter_on_empty_list_does_not_return(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [ALPHA])
    result, cap, _ = run_flow(monkeypatch, flat(typed('zzz'), ENTER, ESC, ESC), search.global_search, [])
    assert result is None


def test_enter_returns_resume_tuple(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [ALPHA, BETA])
    result, cap, _ = run_flow(monkeypatch, flat(ENTER), search.global_search, [])
    assert result == ('resume', str(tmp_path / 'alpha'), 'enc-alpha', 's-alpha', str(tmp_path))


def test_esc_clears_query_before_cancelling(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [ALPHA, BETA])
    result, cap, _ = run_flow(monkeypatch, flat(typed('zzz'), ESC, ENTER), search.global_search, [])
    assert result == ('resume', str(tmp_path / 'alpha'), 'enc-alpha', 's-alpha', str(tmp_path))


def test_back_drops_one_character(monkeypatch, tmp_path):
    zebra = {'sid': 's-zebra', 'mtime': 1, 'project': 'zebra', 'title': 'zebra'}
    _patch(monkeypatch, tmp_path, [ALPHA, zebra])
    result, cap, _ = run_flow(monkeypatch, flat(typed('zz'), BACK, ENTER), search.global_search, [])
    assert result == ('resume', str(tmp_path / 'zebra'), 'enc-zebra', 's-zebra', str(tmp_path))


def test_down_wraps_navigation_within_shown_rows(monkeypatch, tmp_path):
    _patch(monkeypatch, tmp_path, [ALPHA, BETA])
    result, cap, _ = run_flow(monkeypatch, flat(DOWN, DOWN, ENTER), search.global_search, [])
    assert result == ('resume', str(tmp_path / 'alpha'), 'enc-alpha', 's-alpha', str(tmp_path))
