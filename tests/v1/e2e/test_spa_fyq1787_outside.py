"""A conversation started outside Archeus found and added from the app, by
keyboard, in a real browser against a real Core whose terminal only records."""
import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses.fake import FakeHarness
from v1.integration.test_fyq1787_outside import (
    Claude,
    Rig,
    conversation,
    second_account,
)
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot


@pytest.fixture
def x(archeus_home, tmp_path):
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
        sessions=[Claude()], terminal=JudgeTerminal(archeus_home))).start()
    yield Rig(tc, tmp_path)
    tc.stop()


@pytest.mark.parametrize('width', [1280, 400])
def test_find_and_add_a_conversation_by_keyboard(browser, x, width):
    x.make('abc', 'Trim the sails')
    x.make('gone', 'Mend the net ' + 'z' * 150, cwd=x.work / ('long-' + 'n' * 60))
    check = Checks()
    context, page, errors = _open(browser, x.tc, viewport={'width': width, 'height': 900})
    _go(page, '#/control/sessions')
    box = page.locator('details[data-outside]')
    box.locator('summary').focus()
    page.keyboard.press('Enter')
    folder = box.get_by_label('Folder contains')
    folder.focus()
    page.keyboard.type('work')
    page.keyboard.press('Enter')
    row = box.locator('li[data-conversation="abc"]')
    row.wait_for()
    said = box.inner_text()
    check('Trim the sails' in said and 'one · used' in said, said)
    check('Its folder is no longer there' in box.locator('li[data-conversation="gone"]').inner_text(),
          'the gone folder is said')
    check(not _overflows(page), 'it fits')
    _shot(page, 'outside-%d' % width)
    add = row.get_by_role('button', name='Add to Archeus')
    add.focus()
    page.keyboard.press('Enter')
    box.locator('[data-added]').wait_for()
    wait(page, lambda: box.locator('li[data-conversation="abc"]').count() == 0,
         what='the added one leaves the list')
    sessions = x.tc.http('GET', '/v1/sessions').json()['sessions']
    check([s['title'] for s in sessions] == ['Trim the sails'], sessions)
    page.locator('li[data-session="%s"]' % sessions[0]['id']).wait_for()
    check(not _overflows(page), 'it still fits')
    check(not errors, errors)
    context.close()

    context, page, errors = _open(browser, x.tc, scopes=('observe',),
                                  viewport={'width': width, 'height': 900})
    _go(page, '#/control/sessions')
    page.locator('li[data-session="%s"]' % sessions[0]['id']).wait_for()
    check(not page.locator('details[data-outside]').count(), 'not offered without control')
    context.close()


def test_a_conversation_another_account_holds_is_said_and_offers_nothing(browser, x):
    x.make('abc', 'Trim the sails')
    assert x.add('abc').status == 200
    home, other = second_account(x)
    conversation(home, x.work, 'abc', 'Trim the sails', 1_700_000_000)
    check = Checks()
    context, page, errors = _open(browser, x.tc, viewport={'width': 400, 'height': 900})
    _go(page, '#/control/sessions')
    box = page.locator('details[data-outside]')
    box.locator('summary').click()
    box.get_by_label('Account').select_option(other)
    box.get_by_role('button', name='Show conversations').click()
    row = box.locator('li[data-conversation="abc"]')
    row.wait_for()
    check('Already in Archeus under the account “mine”' in row.inner_text(), row.inner_text())
    check(not row.get_by_role('button').count(), 'nothing to press')
    check(not _overflows(page), 'it fits')
    check(not errors, errors)
    context.close()
