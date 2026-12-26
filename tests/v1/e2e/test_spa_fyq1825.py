"""fyq1825 in a real browser: a saved mission says its session setting once, and a person
chooses the session it starts from, at both widths and in both themes."""
import os
import time

import pytest

from archeus.core import ports, runtime
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.sessions import FakeSessions
from v1.e2e.test_spa_command_close import PHONE, _open
from v1.integration.test_execution_http import _post
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal, session_adapters

SHOTS = os.environ.get('ARCHEUS_SHOTS')
WIDE = {'viewport': {'width': 1280, 'height': 900}}


@pytest.fixture
def core(archeus_home):
    # never planned: a session can only be chosen before a first run
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.ScriptedBrain({}), executors=[FakeHarness()],
        sessions=session_adapters(), terminal=JudgeTerminal(archeus_home))).start()
    yield tc
    tc.stop()


def _prefs(core, mid):
    return core.http('GET', '/v1/missions/%s' % mid).json()['resource_preferences']


def _settled(core, mid):
    """A save names the version it read, and the engine moves a new mission."""
    seen, deadline = None, time.monotonic() + 30
    while time.monotonic() < deadline:
        now = core.http('GET', '/v1/missions/%s' % mid).json()['version']
        if now == seen:
            return
        seen = now
        time.sleep(1)


@pytest.mark.parametrize('name,view', [
    ('wide-light', dict(WIDE, color_scheme='light')), ('wide-dark', dict(WIDE, color_scheme='dark')),
    ('phone-light', dict(PHONE, color_scheme='light')),
    ('phone-dark', dict(PHONE, color_scheme='dark'))])
def test_one_session_setting_and_the_choice(browser, core, tmp_path, name, view):
    FakeSessions('fake_a').write('ref-1', [('user', 'hello')])
    sid = _post(core, '/v1/sessions', {
        'harness_id': 'fake_a', 'cwd': str(tmp_path), 'provider_session_ref': 'ref-1'}).json()['id']
    _post(core, '/v1/sessions/%s/rename' % sid, {'title': 'Login work'})
    mid = _post(core, '/v1/missions', {'title': 'M', 'objective': 'o'}).json()['id']
    _settled(core, mid)
    assert _post(core, '/v1/missions/%s/resources' % mid, {'session_policy': 'new'}).status == 200
    context, page, errors = _open(browser, core, **view)
    page.evaluate("id => { location.hash = '#/o/mission/' + id + '/outcome' }", mid)
    section = page.locator('section', has=page.get_by_role('heading', name='Scope and control'))
    section.get_by_text('always a new').first.wait_for()
    assert section.inner_text().count('always a new') == 1
    section.get_by_role('button', name='Set routing preferences…').click()
    pick = section.locator('label', has_text='Session').locator('select')
    pick.select_option(label='Login work')
    if SHOTS:
        pick.scroll_into_view_if_needed()
        page.screenshot(path=os.path.join(SHOTS, name + '-form.png'))
    section.get_by_role('button', name='Save preferences').click()
    section.get_by_role('link', name='starts from Login work').wait_for()
    got = _prefs(core, mid)
    assert (got['session_policy'], got['from_session']) == ('from_session', sid)
    assert section.inner_text().count('Login work') == 1
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    if SHOTS:
        section.scroll_into_view_if_needed()
        page.screenshot(path=os.path.join(SHOTS, name + '-saved.png'))
    assert not errors, errors
    context.close()
