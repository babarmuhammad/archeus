from harness import run_flow    # noqa: E402

from claude_sessions import session_menu, ui   # noqa: E402


def test_session_menu_search_bar_prints_the_filter_through_render_clean(monkeypatch, tmp_path):
    rows = [(1.0, 'sid-1', 'hello preview', 0)]
    # events fed straight to the menu: a C1 control char reaches the filter the way a UTF-8 byte does on POSIX
    events = [('up',), ('char', 'a'), ('char', '\x9b'), *[('char', c) for c in '31m'],
              ('char', 'b'), ('down',), ('esc',)]
    monkeypatch.setattr(ui, '_pushback', list(events))
    _ret, cap, _exhausted = run_flow(monkeypatch, [], session_menu.sessions_menu,
                                     rows, str(tmp_path), 'alpha', str(tmp_path))
    out = ''.join(cap.chunks)
    assert '[ ab ]' in out
    assert '\x9b' not in out
