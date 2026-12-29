"""P22 in a real browser: a session is deleted after a confirmation that names it,
opens on the safe choice and works from the keyboard. Desktop and 400 px."""
import os
import time

import pytest

from archeus.harnesses.sessions import FakeSessions

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot, sessions_core  # noqa: F401


@pytest.mark.parametrize('width', [1280, 400])
def test_delete_a_session_from_the_record(browser, sessions_core, tmp_path, width):
    from v1.integration.test_sessions_http import _register
    s = _register(sessions_core, tmp_path)
    other = _register(sessions_core, tmp_path)
    mine, kept = (FakeSessions('fake_a').path(x['provider_session_ref']) for x in (s, other))
    sessions_core.core.sessions.clock = lambda: time.time() + 600     # written long ago
    check = Checks()
    context, page, errors = _open(browser, sessions_core,
                                  viewport={'width': width, 'height': 900},
                                  reduced_motion='reduce')
    row = page.locator('[data-session="%s"]' % s['id'])
    delete = page.get_by_role('button', name='Delete session').first
    dialog = page.get_by_role('dialog')

    _go(page, '#/control/sessions')
    row.locator('a').click()
    page.get_by_role('heading', name='Session', exact=True).wait_for()
    check(delete.is_disabled() and page.get_by_text('Close the session first.').is_visible(),
          'an open session cannot be deleted, and says why')
    page.get_by_role('button', name='Close', exact=True).first.click()
    wait(page, lambda: delete.is_enabled(), what='the closed session')

    delete.press('Enter')
    dialog.wait_for()
    check(dialog.locator('p').inner_text() == (
        'Delete “fake_a session” (%s)? Its conversation file on this computer is removed; '
        'so is the folder of the same name (subagents, tool results and anything else in it). Close its terminal first. '
        'This cannot be undone. Missions and their history stay.' % s['id']),
        'the confirmation names the session and what goes')
    check(page.evaluate("() => document.activeElement?.textContent") == 'Cancel',
          'focus starts on the safe choice')
    check(not _overflows(page), 'the confirmation fits')
    _shot(page, 'delete-confirm-%d' % width)
    page.keyboard.press('Enter')
    dialog.wait_for(state='hidden')
    delete.press('Enter')
    dialog.wait_for()
    page.keyboard.press('Escape')
    dialog.wait_for(state='hidden')
    check(os.path.isfile(mine) and delete.is_enabled(), 'Cancel and Escape delete nothing')

    delete.press('Enter')
    dialog.wait_for()
    page.keyboard.press('Tab')
    page.keyboard.press('Enter')
    page.get_by_text('This session was deleted.').wait_for()
    check(not os.path.exists(mine) and os.path.isfile(kept), 'that file went, the other stayed')
    check(not page.get_by_role('button', name='Delete session').count(),
          'a deleted session offers no commands')
    _go(page, '#/control/sessions')
    page.locator('[data-session="%s"]' % other['id']).wait_for()
    check(not row.count(), 'it is out of the list')
    check(not errors, errors)
    context.close()
