"""A scheduled automation made, tried and turned on from the app, in a real browser
against a real Core (fyq1793). Light and dark, wide and phone."""
import subprocess

import pytest

from .conftest import wait
from .test_spa_new_session import _field, _fits
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot


@pytest.mark.parametrize('width,theme', [(1440, 'light'), (400, 'dark')])
def test_create_try_and_enable(browser, core, tmp_path, width, theme):
    for name in ('shown', 'gone'):
        subprocess.run(['git', 'init', '-q', str(tmp_path / name)], check=True)
        r = core.http('POST', '/v1/projects', body={'name': name, 'idempotency_key': name,
                                                    'root_paths': [str(tmp_path / name)]})
        assert r.status == 200, r.body
    gone = r.json()['project']['id']
    r = core.http('POST', '/v1/projects/%s/hide' % gone, body={'hidden': True, 'idempotency_key': 'h'})
    assert r.status == 200, r.body

    def stored():
        return core.http('GET', '/v1/automations').json()['automations']
    check = Checks()
    context, page, errors = _open(browser, core, color_scheme=theme,
                                  viewport={'width': width, 'height': 900})
    _go(page, '#/control/automations')
    form = page.locator('form[data-new-automation]')
    form.wait_for()
    check('No automation yet' in page.locator('main').inner_text(), 'the empty text')
    check(_field(form, 'Project').locator('option').all_inner_texts() == ['No project', 'shown'],
          'a hidden project is left out')
    create = form.get_by_role('button', name='Create automation')
    check(create.is_disabled(), 'nothing to send yet')
    form.get_by_label('Name').fill('Nightly')
    form.get_by_label('How often: every').fill('8')
    wait(page, lambda: 'from 1 minute to 7 days' in form.inner_text(), what='the period is bounded')
    form.get_by_label('How often: every').fill('2')
    _field(form, 'Unit').select_option('h')
    check('one period after you turn it on' in form.inner_text(), 'not a clock time')
    form.get_by_label('Mission title').fill('Run {nope}')
    form.get_by_label('Mission objective').fill('Run the tests')
    form.get_by_label('What must be true').fill('All pass\nReport read')
    create.press('Enter')
    wait(page, lambda: 'is not a placeholder' in form.inner_text(), what='Core refuses')
    check(form.get_by_label('Name').input_value() == 'Nightly' and not stored(), 'kept as typed')
    errors[:] = [e for e in errors if '400' not in e]     # the refusal just asked for
    form.get_by_label('Mission title').fill('Run the tests')
    create.dblclick()
    section = page.locator('section', has=page.locator('h2', has_text='Nightly'))
    section.wait_for()
    check('nothing happens until you turn it on' in section.inner_text(), section.inner_text())
    a, = stored()
    check(a['state'] == 'DRAFT' and a['trigger']['every'] == '2h', a)
    check(len(a['template']['success_criteria']) == 2, a['template'])
    check('Created as Draft' in page.locator('main').inner_text(), 'said')

    section.get_by_role('button', name='Try it').press('Enter')
    tried = section.locator('[data-tried]')
    wait(page, lambda: tried.count() == 1, what='the answer')
    check('come due 360 times' in tried.inner_text(), tried.inner_text())
    check('Nothing was started' in tried.inner_text(), tried.inner_text())
    check(stored()[0]['state'] == 'DRAFT', 'trying turns nothing on')
    section.get_by_role('button', name='Enable').press('Enter')
    wait(page, lambda: stored()[0]['state'] == 'ENABLED', what='enabled')
    wait(page, lambda: section.get_by_role('button', name='Disable').count() == 1, what='shown enabled')
    wait(page, lambda: 'Created as Draft' not in page.locator('main').inner_text(), what='no longer said')
    page.locator('summary', has_text='Create a scheduled automation').click()
    check(_fits(form) and not _overflows(page), 'fits at %d px' % width)
    _shot(page, 'automations-%d-%s' % (width, theme))
    check(not errors, errors)
    context.close()
