"""fyq1835 (Q518) in a real browser acting as a paired phone: an admin code asks for a PIN
before it is spent, and a change that loosens protection asks for that PIN in place."""
import os

import pytest

from archeus.api import auth

from .conftest import TUNNEL, Tunnel, wait
from .test_spa_command_close import PHONE

SHOTS = os.environ.get('ARCHEUS_SHOTS')
PIN = '482913'
WIDE = {'viewport': {'width': 1280, 'height': 900}}

pytestmark = pytest.mark.core(remote_hosts=(TUNNEL,))


@pytest.fixture
def remote(archeus_home):
    from v1.judge.http import TempCore
    tc = TempCore(archeus_home, remote_hosts=(TUNNEL,)).start()
    yield tc
    tc.stop()


def _shot(page, name):
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth'), name
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, 'fyq1835-%s.png' % name), animations='disabled')


@pytest.mark.parametrize('scheme', ['light', 'dark'])
@pytest.mark.parametrize('size,view', [('wide', WIDE), ('phone', PHONE)])
def test_a_phone_pairs_with_a_pin_and_gives_it_to_loosen(browser, remote, size, view, scheme):
    code = remote.http('POST', '/v1/devices/pair/start',
                       body={'scopes': list(auth.SCOPES)}).json()['code']
    context = browser.new_context(color_scheme=scheme, **view)
    context.route('**/v1/**', Tunnel(remote))
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(remote.base_url + '/#pair=' + code)
    page.get_by_role('button', name='Pair').click()
    page.get_by_text('This code gives admin rights, so choose a PIN').wait_for()
    _shot(page, '%s-%s-pair' % (size, scheme))
    page.get_by_label('PIN, 6–12 digits').fill(PIN)
    page.get_by_role('button', name='Pair').click()
    page.get_by_role('heading', name='Now', exact=True).wait_for()

    page.evaluate("() => { location.hash = '#/control/autonomy' }")
    use = page.get_by_role('button', name='Use autonomous')
    use.click()
    ask = page.locator('dialog[open]')
    ask.wait_for()
    field = ask.get_by_label('This client’s PIN (step-up)')
    assert ask.get_by_role('button', name='Use autonomous').is_disabled()
    _shot(page, '%s-%s-ask' % (size, scheme))
    field.fill('111111')
    field.press('Enter')
    # a wrong PIN is asked again, empty
    wait(page, lambda: ask.count() == 1 and field.input_value() == '', what='asked again')
    ask.get_by_text('that PIN was not accepted', exact=False).wait_for()
    field.fill(PIN)
    ask.get_by_role('button', name='Use autonomous').click()
    wait(page, lambda: use.is_disabled(), what='the profile is in force')
    assert not page.locator('dialog[open]').count()

    page.get_by_role('button', name='Use careful').click()        # lowering asks nothing
    careful = page.get_by_role('button', name='Use careful')
    wait(page, lambda: careful.is_disabled(), what='lowered')
    assert not page.locator('dialog[open]').count()
    assert not errors, errors
    context.close()
