"""A person with no account connects one on the Resources screen, wide and on a phone."""

import os

import pytest

from v1.e2e.test_spa_command_close import PHONE, _open

SHOTS = os.environ.get('ARCHEUS_SHOTS')


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + '.png'), full_page=True)


@pytest.mark.parametrize('name,view', [('wide', {'viewport': {'width': 1280, 'height': 900}}),
                                       ('phone', PHONE)])
def test_an_account_is_added_from_the_screen(browser, core, tmp_path, name, view):
    context, page, errors = _open(browser, core, **view)
    page.evaluate("() => { location.hash = '#/control/resources' }")
    page.get_by_text('Archeus needs one to run a mission').wait_for()
    add = page.get_by_role('button', name='Add account', exact=True)
    assert add.is_disabled() or add.get_attribute('aria-disabled') == 'true'
    _shot(page, name + '-empty')
    page.get_by_label('Name for this account').fill('Main')
    page.get_by_label('Login folder').fill('relative/folder')
    page.get_by_text('Give the full path of the folder').wait_for()
    page.get_by_label('Login folder').fill(str(tmp_path / 'no login here'))
    add.click()
    page.locator('[data-account]').wait_for()
    assert 'Main' in page.locator('[data-account]').inner_text()
    page.get_by_role('status').filter(has_text='Added').or_(
        page.get_by_role('status').filter(has_text='Login found')).first.wait_for()
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    _shot(page, name + '-added')
    assert not errors, errors
    context.close()
