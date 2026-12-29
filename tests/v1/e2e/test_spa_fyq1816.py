"""A phone's resume and hand-off under the account's own permission mode (owner Q502): the
refusal offers manual and plan right there. Made-up account folder; nothing runs."""
from v1.integration.test_fyq1794_permission_modes import _flag, x  # noqa: F401  (fixture)

from .conftest import Tunnel, wait
from .test_spa_p16 import _go

PHONE = {'width': 390, 'height': 844}


def test_the_refusal_offers_manual_and_plan_right_there(browser, x):  # noqa: F811
    sid = x.start().json()['id']
    x.opened(sid)
    code = x.tc.http('POST', '/v1/devices/pair/start',
                     body={'name': 'Phone', 'scopes': ['observe', 'control']}).json()['code']
    context = browser.new_context(viewport=PHONE, is_mobile=True, has_touch=True)
    context.route('**/v1/**', Tunnel(x.tc))
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(x.tc.base_url + '/#pair=' + code)
    page.get_by_role('button', name='Pair').click()
    page.get_by_role('heading', name='Now', exact=True).wait_for()
    _go(page, '#/o/session/' + sid)
    page.get_by_role('button', name='Resume', exact=True).click()
    offered = page.get_by_role('group', name='Modes that ask first')
    offered.wait_for()
    assert x.count() == 1
    assert 'account’s own permission mode' in page.locator('.session-actions').inner_text()
    offered.get_by_role('button', name='manual').wait_for()
    offered.get_by_role('button', name='plan').click()
    assert page.evaluate('() => document.documentElement.scrollWidth') <= PHONE['width']
    page.get_by_role('button', name='Resume', exact=True).click()
    wait(page, lambda: x.count() == 2, what='the resume in plan')
    assert _flag(x.argv()) == 'plan'
    wait(page, lambda: not offered.count(), what='the offer is gone once it went through')
    page.locator('summary', has_text='Hand off').click()
    page.get_by_label('Target harness').select_option('claude_code')
    page.get_by_label('Permissions', exact=False).last.select_option('account')
    page.get_by_role('button', name='Hand off', exact=True).click()
    offered.get_by_role('button', name='manual').click()
    page.get_by_role('button', name='Hand off', exact=True).click()
    wait(page, lambda: x.count() == 3, what='the hand-off in manual')
    assert _flag(x.argv()) == 'default' and not errors, errors
    context.close()
