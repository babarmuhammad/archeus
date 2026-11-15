"""T-2015: round-2 gap probes for claude_sessions/session_menu.py, ui.py, store.py and search.py
(gaps27 cs session-menu/ui B), worktree pv20-fyf2.

Source slice, driven only through pure helpers or injected input (no interactive loop):
 - session_menu.py:18-21      _tag_list(): scalar and falsy tag payloads
 - session_menu.py:148-156    _sid_of(): row-value parsing for resume rows
 - session_menu.py:159-164    _strictly_inside(): containment helper
 - session_menu.py:220-229    _arch_of(), _status_mark()
 - ui.py:454-472              path_completions(): typed-path listing (text, missing dirs, NUL, long input)
 - ui.py:475-476              _join_path()
 - search.py:12-36            build_search_index(): injected entries, partial flag, bad stats/title types

Existing pins not repeated here: test_gaps27_cs_session_menu_a.py (delete/move/rename/export/
row OSC and tag probes), test_gaps27_cs_ui_widgets_a.py (menu, confirm, text input, pager),
test_gaps27_cs_store_a.py (store path validators, temp root), test_gaps27_cs_search_repos_a.py
(global_search query filter through a faked key loop, index survival of bad transcript bytes).

store.py has no JSON reads (it only builds paths and validates names); the malformed-JSON
reads belong to sessions.load_tags and stats, covered by the existing session-menu probes.
"""

import os

import pytest

from claude_sessions import search, session_menu, ui


# ── session_menu._tag_list ───────────────────────────────────────

@pytest.mark.parametrize('value', [None, '', 0, False, []])
def test_tag_list_of_a_falsy_payload_is_empty(value):
    assert session_menu._tag_list(value) == []


def test_tag_list_keeps_a_bare_string_as_one_element_and_stringifies_the_rest():
    assert session_menu._tag_list(['alpha', None, 3, 2.5]) == ['alpha', 'None', '3', '2.5']


def test_tag_list_keeps_the_text_of_a_tag_with_a_newline_untouched():
    assert session_menu._tag_list(['a\nb']) == ['a\nb']


# ── session_menu._sid_of ─────────────────────────────────────────

@pytest.mark.parametrize('val, sid', [
    ('resume:abc-123', 'abc-123'),
    ('resume-named::abc-123::My name', 'abc-123'),
    ('resume-named::abc-123::a::b', 'abc-123'),
    ('resume:a::b', 'a::b'),
    ('new', None),
    ('continue', None),
    ('__noop__', None),
    ('', None),
    (None, None),
])
def test_sid_of_reads_only_resume_rows(val, sid):
    assert session_menu._sid_of(val) == sid


def test_sid_of_a_bare_resume_prefix_yields_an_empty_id_that_is_falsy():
    assert not session_menu._sid_of('resume:')
    assert not session_menu._sid_of('resume-named::')


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/session_menu.py:152 a non-str row value '
                          'reaches val.startswith and raises AttributeError instead of returning None')
def test_sid_of_a_non_string_row_value_is_refused_not_raised():
    assert session_menu._sid_of(5) is None


# ── session_menu._strictly_inside ────────────────────────────────

def test_strictly_inside_accepts_a_child_below_the_parent(tmp_path):
    parent = tmp_path / 'proj'
    child = parent / 'sid' / 'deep'
    child.mkdir(parents=True)
    assert session_menu._strictly_inside(str(parent), str(child)) is True


def test_strictly_inside_refuses_the_parent_itself(tmp_path):
    parent = tmp_path / 'proj'
    parent.mkdir()
    assert session_menu._strictly_inside(str(parent), str(parent)) is False


def test_strictly_inside_refuses_a_prefix_sibling(tmp_path):
    parent = tmp_path / 'proj'
    sibling = tmp_path / 'proj2'
    parent.mkdir()
    sibling.mkdir()
    assert session_menu._strictly_inside(str(parent), str(sibling)) is False


def test_strictly_inside_refuses_a_dotdot_escape(tmp_path):
    parent = tmp_path / 'proj'
    parent.mkdir()
    escaped = os.path.join(str(parent), '..', 'elsewhere')
    assert session_menu._strictly_inside(str(parent), escaped) is False


# ── session_menu._arch_of / _status_mark ─────────────────────────

def test_arch_of_an_empty_folder_is_none_and_a_real_one_names_archived(tmp_path):
    assert session_menu._arch_of('') is None
    assert session_menu._arch_of(None) is None
    assert session_menu._arch_of(str(tmp_path)) == os.path.join(str(tmp_path), 'archived')


def test_status_mark_for_an_unknown_or_missing_state_is_empty():
    assert session_menu._status_mark(None) == ''
    assert session_menu._status_mark('not-a-state') == ''


# ── ui.path_completions ──────────────────────────────────────────

def test_path_completions_of_an_empty_text_offers_only_existing_drives(monkeypatch):
    monkeypatch.setattr(ui.os.path, 'isdir', lambda p: p == 'C:\\')
    assert ui.path_completions('   ') == ('', '', ['C:\\'])


def test_path_completions_lists_child_directories_only_and_matches_case_insensitively(tmp_path):
    (tmp_path / 'Proj').mkdir()
    (tmp_path / 'projects').mkdir()
    (tmp_path / 'pro.txt').write_text('x', encoding='utf-8')
    base, partial, names = ui.path_completions(os.path.join(str(tmp_path), 'PR'))
    assert base == str(tmp_path)
    assert partial == 'PR'
    assert sorted(names) == ['Proj', 'projects']


def test_path_completions_of_a_missing_folder_returns_no_names_and_keeps_the_partial(tmp_path):
    typed = os.path.join(str(tmp_path), 'nope', 'ab')
    base, partial, names = ui.path_completions(typed)
    assert base == os.path.join(str(tmp_path), 'nope')
    assert partial == 'ab'
    assert names == []


def test_path_completions_with_a_nul_byte_lists_nothing_and_does_not_raise(tmp_path):
    assert ui.path_completions(os.path.join(str(tmp_path), 'a\x00b'))[2] == []


def test_path_completions_of_a_very_long_text_returns_nothing_and_does_not_raise(tmp_path):
    base, partial, names = ui.path_completions(os.path.join(str(tmp_path), 'x' * 20000))
    assert names == []
    assert len(partial) == 20000


@pytest.mark.xfail(strict=True, raises=AttributeError,
               reason='defect: claude_sessions/ui.py:457 text.strip() on a None prompt value raises '
                      'AttributeError instead of returning an empty listing')
def test_path_completions_of_none_is_an_empty_listing_not_an_error():
    assert ui.path_completions(None)[2] == []


# ── ui._join_path ────────────────────────────────────────────────

def test_join_path_with_no_base_returns_the_name_unchanged():
    assert ui._join_path('', 'x') == 'x'
    assert ui._join_path(None, 'x') == 'x'


def test_join_path_joins_a_base_and_a_child(tmp_path):
    assert ui._join_path(str(tmp_path), 'child') == os.path.join(str(tmp_path), 'child')


# ── search.build_search_index (injected entries) ─────────────────

@pytest.fixture
def index_fake(monkeypatch, tmp_path):
    def install(items):
        monkeypatch.setattr(search, 'iter_all_sessions', lambda entries, label, silent=True: iter(items))
        monkeypatch.setattr(search, 'save_disk_cache', lambda: None)
        return search.build_search_index([], silent=True)
    return install


def _item(tmp_path, mtime, sid, stats=None, name_dir='-proj'):
    folder = tmp_path / 'cfg' / 'projects' / name_dir
    folder.mkdir(parents=True, exist_ok=True)
    ppath = str(tmp_path / 'work' / 'proj')
    return (mtime, ppath, name_dir, sid, stats or {}, str(tmp_path / 'cfg'))


def test_build_index_of_no_sessions_is_empty_and_not_partial(index_fake):
    assert index_fake([]) == ([], False)


def test_build_index_sorts_newest_first_and_keeps_the_project_basename(tmp_path, index_fake):
    rows, partial = index_fake([
        _item(tmp_path, 100.0, 'aaaaaaaa-1'),
        _item(tmp_path, 300.0, 'bbbbbbbb-2'),
        _item(tmp_path, 200.0, 'cccccccc-3'),
    ])
    assert partial is False
    assert [r['sid'] for r in rows] == ['bbbbbbbb-2', 'cccccccc-3', 'aaaaaaaa-1']
    assert all(r['project'] == 'proj' for r in rows)


def test_build_index_stops_at_a_none_item_and_reports_partial(tmp_path, index_fake):
    rows, partial = index_fake([_item(tmp_path, 1.0, 'keep0001'), None,
                                _item(tmp_path, 2.0, 'never001')])
    assert partial is True
    assert [r['sid'] for r in rows] == ['keep0001']


def test_build_index_haystack_survives_non_string_title_and_missing_preview(tmp_path, index_fake):
    rows, _ = index_fake([_item(tmp_path, 1.0, 'sid00001', stats={'title': 7, 'preview': None})])
    assert '7' in rows[0]['haystack']
    assert rows[0]['haystack'] == rows[0]['haystack'].lower()


def test_build_index_with_an_empty_sid_shows_an_empty_display_not_an_error(tmp_path, index_fake):
    rows, _ = index_fake([_item(tmp_path, 1.0, '')])
    assert rows[0]['display'] == ''
    assert rows[0]['sid'] == ''
