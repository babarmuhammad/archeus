"""fyq1815 in a real browser: the admin box of the pairing form, by keyboard, at both widths."""
import os

import pytest

from archeus.api import auth
from archeus.cli.tui import present
from v1.e2e.test_spa_command_close import PHONE, _open
from v1.judge.http import request

SHOTS = os.environ.get('ARCHEUS_SHOTS')
BOX = 'Give this device admin rights'


@pytest.mark.parametrize('name,view', [('wide', {'viewport': {'width': 1280, 'height': 900}}),
                                       ('phone', PHONE)])
def test_admin_is_ticked_warned_paired_and_said(browser, core, name, view):
    context, page, errors = _open(browser, core, **view)
    page.evaluate("() => { location.hash = '#/control/devices' }")
    page.get_by_label('Name (what the new client is called here)').fill('Test phone')
    box = page.get_by_role('checkbox', name=BOX)
    assert not box.is_checked() and present.ADMIN_WARNING not in page.content()
    box.focus()
    page.keyboard.press('Space')
    warning = page.get_by_text(present.ADMIN_WARNING)
    assert box.is_checked() and warning.is_visible()
    # the box's description is the warning, so a screen reader says it too
    assert box.evaluate("e => document.getElementById(e.getAttribute('aria-describedby'))"
                        ".textContent") == present.ADMIN_WARNING
    assert not page.locator('.pairing').count()                 # warned before any code
    if SHOTS:
        warning.scroll_into_view_if_needed()
        page.screenshot(path=os.path.join(SHOTS, name + '-ticked.png'))
    page.get_by_role('button', name='Start pairing').click()
    shown = page.locator('.pairing')
    shown.get_by_text('This code gives admin rights').wait_for()
    assert not box.is_checked()
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    if SHOTS:
        shown.scroll_into_view_if_needed()
        page.screenshot(path=os.path.join(SHOTS, name + '-code.png'))
    code = shown.locator('.mono', has_text='#pair=').inner_text().split('#pair=')[1].strip()
    got = request(core.base_url, 'POST', '/v1/devices/pair/redeem',
                  body={'code': code, 'platform': 'web', 'pin': '482913'}).json()
    assert got['scopes'] == list(auth.SCOPES)
    row = page.locator('li[data-device="%s"]' % got['device_id'])
    row.get_by_text('has admin rights').wait_for()
    assert not errors, errors
    context.close()
