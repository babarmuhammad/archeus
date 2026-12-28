"""fyq1839 in a real browser: from a session's page a person starts a mission that begins
with what that session knows; the session is only read."""
import os
import subprocess
import time

import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.sessions import FakeSessions
from v1.e2e.conftest import wait
from v1.e2e.test_spa_command_close import PHONE, _open
from v1.integration.test_execution_http import _post
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal, session_adapters

SHOTS = os.environ.get('ARCHEUS_SHOTS')
WIDE = {'viewport': {'width': 1280, 'height': 900}}
BUTTON = 'Start a mission from this session'


@pytest.fixture
def core(archeus_home):
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
        sessions=session_adapters(), terminal=JudgeTerminal(archeus_home))).start()
    yield tc
    tc.stop()


def _session(core, tmp_path, project_id=None):
    FakeSessions('fake_a').write('ref-1', [('user', 'the login keeps the old cookie name')])
    body = {'harness_id': 'fake_a', 'cwd': str(tmp_path), 'provider_session_ref': 'ref-1'}
    if project_id:
        body['project_id'] = project_id
    r = _post(core, '/v1/sessions', body)
    assert r.status == 200, r.body
    sid = r.json()['id']
    _post(core, '/v1/sessions/%s/rename' % sid, {'title': 'Login work'})
    return sid


def _read(core, sid):
    return (core.http('GET', '/v1/sessions/%s' % sid).json(),
            core.http('GET', '/v1/sessions/%s/transcript' % sid).json())


def _missions(core):
    return core.http('GET', '/v1/missions').json()['missions']


def _form(page, sid):
    page.evaluate("id => { location.hash = '#/o/session/' + id }", sid)
    opener = page.get_by_role('button', name=BUTTON)
    opener.wait_for(timeout=10_000)
    opener.click()
    return opener, page.get_by_role('dialog', name=BUTTON)


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + '.png'))


def _focused(locator):
    return locator.evaluate('e => e === document.activeElement')


@pytest.mark.parametrize('name,view', [
    ('wide-light', dict(WIDE, color_scheme='light')), ('wide-dark', dict(WIDE, color_scheme='dark')),
    ('phone-light', dict(PHONE, color_scheme='light')),
    ('phone-dark', dict(PHONE, color_scheme='dark'))])
def test_a_mission_from_the_session_page(browser, core, tmp_path, name, view):
    subprocess.run(['git', 'init', '-q', str(tmp_path / 'work')], check=True)
    r = _post(core, '/v1/projects', {'name': 'one', 'root_paths': [str(tmp_path / 'work')]})
    assert r.status == 200, r.body
    pid = r.json()['project']['id']
    sid = _session(core, tmp_path / 'work', pid)
    before = _read(core, sid)
    context, page, errors = _open(browser, core, **view)

    opener, form = _form(page, sid)
    goal = form.get_by_label('Goal')
    assert _focused(goal)
    said = form.inner_text()
    for words in ('Login work', 'stays as it is', 'starts as soon as you send it',
                  'only the last part'):
        assert words in said, said
    send = form.get_by_role('button', name='Start mission')
    assert send.is_disabled() and 'Write the goal first.' in said
    page.keyboard.press('Escape')
    form.wait_for(state='hidden')
    assert _focused(opener) and page.evaluate('() => location.hash').endswith(sid)

    opener.click()
    goal.fill('Keep the old cookie name')
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    _shot(page, name + '-form')

    # held back, so the second press comes while the first is on its way; the first
    # answer is Core's refusal of a session it does not have
    sent = []

    def hold(route):
        if route.request.method != 'POST':
            return route.continue_()
        body = route.request.post_data_json
        sent.append(body)
        time.sleep(0.5)
        if len(sent) == 1:
            return route.continue_(post_data=dict(body, from_session='ses_nothing'))
        route.continue_()

    page.route('**/v1/missions', hold)
    send.click()
    refusal = form.get_by_role('alert')
    refusal.wait_for()
    assert 'there is no session ses_nothing' in refusal.inner_text()
    _shot(page, name + '-refused')
    assert not _missions(core)

    send.evaluate('b => { b.click(); b.click() }')
    wait(page, lambda: page.evaluate('() => location.hash').startswith('#/o/mission/'),
         what='the mission page')
    page.get_by_role('heading', name='Keep the old cookie name', exact=True).wait_for()
    _shot(page, name + '-mission')
    assert len(sent) == 2, sent
    (made,) = _missions(core)
    assert made['id'] in page.evaluate('() => location.hash')
    got = core.http('GET', '/v1/missions/%s' % made['id']).json()
    assert got['project_id'] == pid and got['objective'] == 'Keep the old cookie name'
    assert got['resource_preferences']['from_session'] == sid
    assert _read(core, sid) == before
    # the browser's own note of the one refusal above
    assert len(errors) == 1 and '400' in errors[0], errors
    context.close()


def test_a_session_that_cannot_be_read_leads_to_the_blocked_mission(browser, core, tmp_path):
    sid = _session(core, tmp_path)
    os.remove(FakeSessions('fake_a').path('ref-1'))
    context, page, errors = _open(browser, core, **WIDE)
    _opener, form = _form(page, sid)
    form.get_by_label('Goal').fill('Go on')
    form.get_by_role('button', name='Start mission').click()
    page.get_by_role('heading', name='Go on', exact=True).wait_for()
    (made,) = _missions(core)
    wait(page, lambda: _missions(core)[0]['state'] == 'BLOCKED', what='blocked')
    page.get_by_role('tab', name='Timeline').click()
    reason = page.get_by_text('cannot be handed over').first
    reason.wait_for()
    assert 'conversation is gone' in reason.inner_text()
    _shot(page, 'blocked-timeline')
    assert made['project_id'] is None
    assert not errors, errors
    context.close()


def test_no_button_for_an_agent_run(browser, core, tmp_path):
    r = _post(core, '/v1/missions', {'title': 'M', 'objective': 'o'})
    assert r.status == 200, r.body
    context, page, errors = _open(browser, core, **WIDE)
    deadline = time.monotonic() + 60
    while True:
        runs = [s for s in core.http('GET', '/v1/sessions').json()['sessions']
                if s['mode'] == 'headless']
        if runs:
            break
        assert time.monotonic() < deadline, 'no agent run'
        page.wait_for_timeout(200)
    page.evaluate("id => { location.hash = '#/o/session/' + id }", runs[0]['id'])
    page.get_by_role('button', name='Delete session').wait_for()
    assert page.get_by_role('button', name=BUTTON).count() == 0
    assert not errors, errors
    context.close()
