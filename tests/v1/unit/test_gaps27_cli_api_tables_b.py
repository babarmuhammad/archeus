"""T-2151 probes for `archeus/cli/_api.py` and `archeus/cli/tui/_tables.py`.

Both modules are generated and hold no HTTP client and no table renderer: `_api.py`
is the route-path builders (`endpoints`, `_path`, `_q`) and `_tables.py` is constant
data. Token and base-URL handling, response parsing, HTTP error mapping and timeouts
live in `archeus/cli/tui/client.py` and `archeus/cli/main.py`, and cell rendering
lives in `archeus/cli/tui/view.py` and `claude_sessions/render.py`. None of that is
probed here. Width, control and bidi cell probes are already in
`test_gaps27_tui_tables_a.py` and `test_gaps21_tables_a.py`; route id and query
edges are in `test_gaps_cli_api.py`, `test_gaps10_cli_api_a.py`,
`test_gaps23_cli_api_a.py`, `test_cli_api_dot_ids.py` and `test_gaps27_cli_b.py`.

Probes (file:line as of this worktree):
- pass         _api.py:17-24 lone surrogate id: UnicodeEncodeError before any path is built.
- pass         _api.py:17-21 bool id: TypeError (quote refuses it, nothing sent).
- pass         _api.py:22-23 '.%2e' id: the encoded dot is kept as '%252e', never a dot segment.
- DEFECT      _api.py:21 bytes id: accepted and quoted as text ('abc'), though the comment
              at that line promises a non-text id raises TypeError.
- DEFECT      _api.py:13-14 list query value: str() of the list is sent as the filter
              (`%5B%27a%27...`), a silent wrong request instead of a refusal.
- pass         _tables.py:6-40 DESTINATIONS: keyboard keys unique per modifier.
- pass         _tables.py:50-62 INSPECTOR_TABS: keys unique within each entity, every
              tab name is a TABS entry.
- pass         _tables.py:6-40, 42-48: destination and control-section ids are unique.
"""

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import _tables as T


def test_a_lone_surrogate_id_raises_before_any_path_is_built():
    with pytest.raises(UnicodeEncodeError):
        endpoints.get_mission('\ud800')


def test_a_bool_id_is_refused_before_any_path_is_built():
    with pytest.raises(TypeError):
        endpoints.get_mission(True)


def test_a_percent_encoded_dot_is_kept_as_text_not_a_dot_segment():
    assert endpoints.get_mission('.%2e') == '/v1/missions/.%252e'


@pytest.mark.xfail(strict=True, reason='archeus/cli/_api.py:21 bytes id is quoted as text '
                   '(b"abc" -> /v1/missions/abc); the comment there says a non-text id raises TypeError')
def test_a_bytes_id_is_refused_like_any_non_text_id():
    with pytest.raises(TypeError):
        endpoints.get_mission(b'abc')


@pytest.mark.xfail(strict=True, reason='archeus/cli/_api.py:13-14 a list query value is str()-ed '
                   'into the query string (state=%5B%27a%27...) instead of refused')
def test_a_list_query_value_is_refused_not_stringified():
    with pytest.raises(TypeError):
        endpoints.list_missions(state=['a', 'b'])


def test_destination_keyboard_keys_are_unique_per_modifier():
    pairs = [(d['mod'], d['key']) for d in T.DESTINATIONS]
    tui = [d['tui'] for d in T.DESTINATIONS]
    assert len(set(pairs)) == len(pairs)
    assert len(set(tui)) == len(tui)


def test_every_inspector_tab_set_has_unique_keys_and_known_tabs():
    for entity, tabs in T.INSPECTOR_TABS.items():
        assert all(t in T.TABS for t in tabs), entity
        keys = [T.TABS[t]['key'] for t in tabs]
        assert len(set(keys)) == len(keys), entity


def test_destination_and_control_section_ids_are_unique():
    dest_ids = [d['id'] for d in T.DESTINATIONS]
    section_ids = [s['id'] for s in T.CONTROL_SECTIONS]
    assert len(set(dest_ids)) == len(dest_ids)
    assert len(set(section_ids)) == len(section_ids)
