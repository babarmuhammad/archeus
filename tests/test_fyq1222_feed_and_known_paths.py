"""Fyq1222 (triage fyq1214 T-2575 #1 and #5): a feed reading with a window name the
usage model does not know is refused by the feed gate instead of raising from
observe(); the agents-session and client-project GET handlers take a project path
only when it is a known project, as their siblings do."""

from types import SimpleNamespace

import pytest

from claude_sessions import clientstate, gui_api
from archeus.core.application import resources

ACC = 'acc_1'
GOOD = {'observed_at': 1_700_000_000, 'windows': {'5h': 10}, 'source': 'scripted'}


def test_a_reading_with_an_unknown_window_name_is_refused():
    bad = dict(GOOD, windows={'weekly': 10})
    assert resources._feed_reading_ok(bad) is False


def test_a_reading_with_a_non_string_window_key_is_refused():
    assert resources._feed_reading_ok(dict(GOOD, windows={5: 10})) is False


def test_a_reading_with_known_windows_is_still_accepted():
    assert resources._feed_reading_ok(GOOD) is True


def test_observe_stores_nothing_and_raises_nothing_for_an_unknown_window(monkeypatch):
    monkeypatch.setattr(resources, 'latest_usage', lambda conn, aid: None)
    monkeypatch.setattr(resources, 'new_event', lambda *a, **k: None)
    inserted = []
    tx = SimpleNamespace(conn=None, insert=lambda s, actor: inserted.append(s),
                         append=lambda e: None)
    resources.observe(tx, actor='core', readings={ACC: dict(GOOD, windows={'weekly': 10})})
    assert inserted == []


@pytest.mark.xfail(strict=True, reason='OWNER: pinned by test_fyq431_rows (source "s" accepted); '
                   'a source outside the usage sources should be refused by the gate')
def test_a_reading_with_an_unknown_source_is_refused():
    assert resources._feed_reading_ok(dict(GOOD, source='headers')) is False


@pytest.mark.xfail(strict=True, reason='OWNER: pinned by test_gaps27 (a non-finite pct raises '
                   'ValueError from observe); a bad pct should be skipped like a bad shape')
def test_a_reading_with_a_non_numeric_pct_is_refused_by_the_gate():
    assert resources._feed_reading_ok(dict(GOOD, windows={'5h': '72'})) is False


@pytest.fixture
def layout(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    outside = tmp_path / 'outside'
    proj.mkdir()
    outside.mkdir()
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(proj), 'enc', None)])
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: str(tmp_path / 'folder'))
    return proj, outside


def test_agents_session_get_refuses_a_path_that_is_not_a_known_project(layout, monkeypatch):
    _proj, outside = layout
    asked = []
    monkeypatch.setattr('claude_sessions.agents.suggest_agents',
                        lambda *a: asked.append(a) or [])
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agents_session_get,
                     {'path': str(outside), 'enc': 'e'}, {})
    assert asked == []


def test_client_project_refuses_a_path_that_is_not_a_known_project(layout, monkeypatch):
    _proj, outside = layout
    asked = []
    monkeypatch.setattr(clientstate, 'project_state',
                        lambda *a: asked.append(a) or {})
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_client_project, {'path': str(outside), 'enc': 'e'}, {})
    assert asked == []


def test_client_project_passes_a_known_project_on(layout, monkeypatch):
    proj, _outside = layout
    asked = []
    monkeypatch.setattr(clientstate, 'project_state',
                        lambda *a: asked.append(a) or {'cost': 1})
    got = gui_api.call(gui_api.api_client_project, {'path': str(proj), 'enc': 'e'}, {})
    assert asked and asked[0][0] == str(proj) and got['known'] is True
