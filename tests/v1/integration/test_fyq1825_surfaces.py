"""ADR-0055 clause 2 on the screens a person chooses from: the API, the command line and
the terminal app. The session setting is said once."""

import time

from archeus.cli import main as cli
from archeus.cli.tui import screens as SC
from archeus.cli._api import endpoints

from v1.integration.test_execution_http import _post
from v1.integration.test_sessions_http import _register, core  # noqa: F401
from v1.unit.test_gaps_cli_tui_screens import act, make_app, render, said


def _mission(tc):
    mid = _post(tc, '/v1/missions', {'title': 'M', 'objective': 'o'}).json()['id']
    seen, deadline = None, time.monotonic() + 30      # a save names the version it read
    while time.monotonic() < deadline:
        now = tc.http('GET', '/v1/missions/%s' % mid).json()['version']
        if now == seen:
            break
        seen = now
        time.sleep(1)
    return mid


def _prefs(tc, mid):
    return tc.http('GET', '/v1/missions/%s' % mid).json()['resource_preferences']


def test_the_command_line_chooses_a_session_and_keeps_the_other_preferences(core, tmp_path,
                                                                            capsys):
    mid, sid = _mission(core), _register(core, tmp_path)['id']
    assert _post(core, '/v1/missions/%s/resources' % mid,
                 {'forbidden_harnesses': ['fake']}).status == 200
    assert cli.main(['sessionpolicy', mid, sid]) == 0
    assert 'starts from session %s' % sid in capsys.readouterr().out
    got = _prefs(core, mid)
    assert (got['session_policy'], got['from_session'], got['forbidden_harnesses']) == (
        'from_session', sid, ['fake'])
    assert cli.main(['sessionpolicy', mid]) == 0
    assert sid in capsys.readouterr().out
    assert cli.main(['sessionpolicy', mid, 'auto']) == 0
    assert 'from_session' not in _prefs(core, mid)


MISSION = {'id': 'msn_1', 'objective': 'o', 'workspace_id': 'ws_global', 'project_id': 'prj_1',
           'resource_preferences': {'session_policy': 'from_session', 'from_session': 'ses_1'}}


def _session(sid, title, **over):
    return dict({'id': sid, 'title': title, 'workspace_id': 'ws_global', 'project_id': 'prj_1',
                 'mode': 'manual', 'harness_id': 'fake_a', 'state': 'OPEN'}, **over)


def test_the_terminal_app_says_the_setting_once_and_lists_what_can_be_chosen():
    app, posted = make_app({endpoints.list_sessions(): {'sessions': [
        _session('ses_1', 'Login work'), _session('ses_2', 'Another project', project_id='prj_2'),
        _session('ses_3', 'An agent run', mode='headless')]}})
    doc = render(app, SC.outcome, MISSION, None)
    text = said(doc)
    assert 'starts from Login work' in text
    assert 'session_policy' not in text and 'from_session' not in text
    assert 'ses_1  Login work' in text
    assert 'Another project' not in text and 'An agent run' not in text
    act(doc, 'F')['run']('k', {'session_policy': 'ses_1'})
    path, body = posted.posts[-1]
    assert path == endpoints.set_mission_resources('msn_1')
    assert (body['session_policy'], body['from_session']) == ('from_session', 'ses_1')
