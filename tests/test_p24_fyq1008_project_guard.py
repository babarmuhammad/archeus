"""P24 (fyq1008, review R1): every route that reads a project's files takes the
request path through _known_project, the same guard api_claude_md_get uses. A
folder archeus does not know is a BadRequest before anything is read."""

import pytest

from claude_sessions import gui_api


@pytest.fixture
def layout(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    outside = tmp_path / 'outside'
    home = tmp_path / 'acct'
    for d in (proj, outside, home):
        d.mkdir()
    (outside / 'CLAUDE.md').write_text('outside secret\n', encoding='utf-8')
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(proj), 'enc', None)])
    monkeypatch.setattr(gui_api._harnesses, '_homes',
                        lambda: [('acct', str(home))])
    return proj, outside


def _calls(p):
    q = {'path': p, 'enc': 'x'}
    return [
        (gui_api.api_history, dict(q), None),
        (gui_api.api_history_diff, dict(q, key='claude_md', ts='1'), None),
        (gui_api.api_brief, dict(q), None),
        (gui_api.api_worklog_get, dict(q), None),
        (gui_api.api_memory_entity, dict(q, name='n'), None),
        (gui_api.api_lessons_get, dict(q), None),
        (gui_api.api_lessons_post, {}, {'path': p, 'enc': 'x', 'action': 'approve', 'id': '1'}),
        (gui_api.api_ctxaudit, dict(q), None),
        (gui_api.api_ctxaudit_prune_preview, dict(q), None),
        (gui_api.api_ctxaudit_prune, {}, {'path': p, 'enc': 'x'}),
        (gui_api.api_memory_state, dict(q), None),
        (gui_api.api_memory_progress, {'path': p}, None),
        (gui_api.api_memory_map, {'path': p}, None),
        (gui_api.api_recall_preview, dict(q), None),
        (gui_api.api_plan_last, {'path': p}, None),
        (gui_api.api_graph_lite, dict(q), None),
        (gui_api.api_skills_get, {'path': p}, None),
        (gui_api.api_agents_library, {'path': p}, None),
    ]


@pytest.mark.parametrize('index', range(18))
def test_route_refuses_a_folder_outside_known_projects(layout, index):
    _proj, outside = layout
    fn, q, body = _calls(str(outside))[index]
    with pytest.raises(gui_api.BadRequest):
        fn(q, body)


def test_history_still_serves_a_known_project(layout):
    proj, _outside = layout
    out = gui_api.api_history({'path': str(proj), 'enc': 'x'}, None)
    assert 'keys' in out
