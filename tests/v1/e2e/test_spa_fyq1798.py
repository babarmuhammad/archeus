"""fyq1798 in a real browser: of two records of one conversation Delete removes the
entry only and says so before and after (Q485); a control device adds a conversation
whose folder is in no project (Q490). Desktop and 400 px."""
import os
import time

import pytest

from archeus.harnesses.sessions import FakeSessions
from v1.integration.test_execution_http import _post

from .conftest import wait
from .test_spa_fyq1787_outside import x  # noqa: F401
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot, sessions_core  # noqa: F401

SAID = 'Removed this entry only. The conversation stays, because another entry uses it.'


@pytest.mark.parametrize('width', [1280, 400])
def test_delete_one_of_two_entries(browser, sessions_core, tmp_path, width):
    from v1.integration.test_sessions_http import _register
    s = _register(sessions_core, tmp_path)
    ref = s['provider_session_ref']
    other = _post(sessions_core, '/v1/sessions', {
        'harness_id': 'fake_a', 'cwd': str(tmp_path), 'provider_session_ref': ref}).json()
    assert _post(sessions_core, '/v1/sessions/%s/close' % s['id']).status == 200
    sessions_core.core.sessions.clock = lambda: time.time() + 600
    check = Checks()
    context, page, errors = _open(browser, sessions_core,
                                  viewport={'width': width, 'height': 900},
                                  reduced_motion='reduce')
    _go(page, '#/control/sessions')
    page.locator('[data-session="%s"]' % s['id']).locator('a').click()
    delete = page.get_by_role('button', name='Delete session').first
    wait(page, lambda: delete.is_enabled(), what='the closed session')
    delete.press('Enter')
    dialog = page.get_by_role('dialog')
    dialog.wait_for()
    asked = dialog.locator('p').inner_text()
    check('Only this entry is removed' in asked and 'file on this computer is removed' not in asked,
          asked)
    check(not _overflows(page), 'the confirmation fits')
    _shot(page, 'delete-entry-confirm-%d' % width)
    page.keyboard.press('Tab')
    page.keyboard.press('Enter')
    page.get_by_text(SAID).wait_for()
    check(os.path.isfile(FakeSessions('fake_a').path(ref)), 'the conversation stayed')
    check(page.get_by_text('This session was deleted.').is_visible(), 'the record says deleted')
    check(not _overflows(page), 'it fits')
    _shot(page, 'delete-entry-done-%d' % width)
    _go(page, '#/control/sessions')
    page.locator('[data-session="%s"]' % other['id']).wait_for()
    check(not page.get_by_text(SAID).count(), 'the sentence stays with its own record')
    check(not errors, errors)
    context.close()


def test_control_adds_a_conversation_in_no_project(browser, x):  # noqa: F811
    loose = x.tmp / 'loose'
    loose.mkdir()
    x.make('abc', 'Trim the sails', cwd=loose)
    check = Checks()
    context, page, errors = _open(browser, x.tc, scopes=('observe', 'control'),
                                  viewport={'width': 400, 'height': 900})
    _go(page, '#/control/sessions')
    box = page.locator('details[data-outside]')
    box.locator('summary').click()
    box.get_by_role('button', name='Show conversations').click()
    add = box.locator('li[data-conversation="abc"]').get_by_role('button', name='Add to Archeus')
    add.wait_for()
    check(add.is_enabled(), 'a control device may add it')
    add.click()
    box.locator('[data-added]').wait_for()
    (got,) = x.tc.http('GET', '/v1/sessions').json()['sessions']
    check(got['project_id'] is None, got)
    _go(page, '#/now')
    _go(page, '#/control/sessions')
    page.locator('[data-session="%s"]' % got['id']).locator('a').first.click()
    page.locator('summary', has_text='Hand off to another harness').click()
    page.get_by_text('This client does not hold the “admin” scope.').first.wait_for()
    check(page.get_by_role('button', name='Hand off', exact=True).is_disabled(), 'no hand-over')
    check(not errors, errors)
    context.close()
