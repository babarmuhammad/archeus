"""ADR-0055 clause 2 on the screens a person chooses from: the API, the command line and
the terminal app. The session setting is said once."""

import threading
import time

import pytest

from archeus.cli import main as cli
from archeus.cli.tui import screens as SC
from archeus.cli._api import endpoints
from archeus.core import engine, ports, runtime
from archeus.core.application import conversation, resources, sessions
from archeus.core.domain import entities
from archeus.harnesses.fake import FakeHarness

from v1.integration.test_directives import _mission as _chat_mission, _prefs as _chat_prefs
from v1.integration.test_directives import _rig, make  # noqa: F401
from v1.integration.test_execution_http import _post
from v1.integration.test_fyq1782_projects import _device_token, _project
from v1.integration.test_sessions_http import _register
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal, session_adapters
from v1.unit.test_gaps_cli_tui_screens import act, make_app, render, said


@pytest.fixture
def core(archeus_home):
    """A Core whose missions stay in planning, so no first run happens under a test."""
    gate = threading.Event()

    class Held(ports.FixedPlanBrain):
        def call(self, schema, prompt, *, context=None):
            gate.wait(60)
            return super().call(schema, prompt, context=context)

    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=Held(engine.SKELETON_PLAN), executors=[FakeHarness()],
        sessions=session_adapters(), terminal=JudgeTerminal(archeus_home))).start()
    yield tc
    gate.set()
    tc.stop()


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


def test_an_empty_session_field_keeps_the_chosen_session():
    app, posted = make_app({endpoints.list_sessions(): {'sessions': [_session('ses_1', 'L')]}})
    doc = render(app, SC.outcome, MISSION, None)
    act(doc, 'F')['run']('k', {'session_policy': '', 'max_parallel': '2'})
    _path, body = posted.posts[-1]
    assert (body['session_policy'], body['from_session']) == ('from_session', 'ses_1')
    act(doc, 'F')['run']('k2', {'session_policy': 'auto'})
    assert 'from_session' not in posted.posts[-1][1]


def test_the_command_line_says_why_a_session_is_refused(core, tmp_path, capsys):
    mid = _mission(core)
    assert cli.main(['sessionpolicy', mid, 'ses_00000000000000000000000000']) == 2
    assert 'there is no session' in capsys.readouterr().err
    pid = _project(core, tmp_path / 'repo')
    mid = _post(core, '/v1/missions', {'title': 'P', 'objective': 'o',
                                       'project_id': pid}).json()['id']
    sid = _register(core, tmp_path)['id']
    assert cli.main(['sessionpolicy', mid, sid]) == 2
    assert "not of this mission's workspace and project" in capsys.readouterr().err


def test_naming_a_session_takes_admin_on_both_routes(core, tmp_path):
    mid, sid = _mission(core), _register(core, tmp_path)['id']
    control = _device_token(core, ['observe', 'control'])
    pref = {'session_policy': 'from_session', 'from_session': sid}
    r = _post(core, '/v1/missions/%s/resources' % mid, pref, token=control)
    assert (r.status, r.json()['detail']['scope']) == (403, 'admin')
    body = {'title': 'N', 'objective': 'o', 'from_session': sid}
    r = _post(core, '/v1/missions', body, token=control)
    assert (r.status, r.json()['detail']['scope']) == (403, 'admin')
    got = _post(core, '/v1/missions', body)
    assert got.status == 200, got.body
    assert _prefs(core, got.json()['id'])['from_session'] == sid


def test_a_brains_directive_cannot_put_a_session_on_a_mission(make):  # noqa: F811
    rg, _acc = _rig(make, ('Ship it, but not on account A', {
        'kind': 'new_work', 'title': 'Ship it', 'objective': 'Ship.',
        'from_session': 'ses_1', 'resource_directive': {
            'scope': 'mission', 'from_session': 'ses_1', 'session_policy': 'from_session',
            'forbid': {'accounts': ['A']}}}))
    rg.say('Ship it, but not on account A')
    for m in rg.all(entities.Mission):
        assert 'from_session' not in (m.resource_preferences or {})


def test_the_card_that_narrows_keeps_the_chosen_session(make, tmp_path,  # noqa: F811
                                                        monkeypatch):
    rg, acc = _rig(make)
    mid = _chat_mission(rg)
    sid = rg.run(sessions.open_session, harness_id='fake', cwd=str(tmp_path), mode='manual',
                 provider_session_ref='ref-1')['id']
    rg.run(resources.set_mission_resources, mission_id=mid,
           preferences={'session_policy': 'from_session', 'from_session': sid})
    monkeypatch.setattr(conversation, 'blocks_work', lambda *a: 'a run of it uses that one')
    reply, _it = rg.say("don't use account A for M")
    (card,) = [c for c in reply['cards'] if c['type'] == 'change']
    assert card['command']['body']['forbidden_accounts'] == [acc['A']]
    assert card['command']['body']['from_session'] == sid


def test_confirming_a_chats_preference_card_keeps_the_chosen_session(make, tmp_path):  # noqa: F811
    rg, _acc = _rig(make)
    mid = _chat_mission(rg)
    sid = rg.run(sessions.open_session, harness_id='fake', cwd=str(tmp_path), mode='manual',
                 provider_session_ref='ref-1')['id']
    rg.run(resources.set_mission_resources, mission_id=mid,
           preferences={'session_policy': 'from_session', 'from_session': sid})
    reply, _it = rg.say('use account Shared for M')       # widening: a card, not a write
    (card,) = [c for c in reply['cards'] if c['type'] == 'change']
    rg.run(resources.set_mission_resources, mission_id=mid,
           preferences=card['command']['body'])
    assert _chat_prefs(rg, mid)['from_session'] == sid
