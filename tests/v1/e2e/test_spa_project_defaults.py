"""A project's defaults set by keyboard in a real browser against a real Core; New
session then starts with them. The terminal only records: nothing is opened."""
import subprocess

import pytest

from .conftest import wait
from .test_spa_new_session import _field, _fits, rig  # noqa: F401 (fixture)
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _shot


@pytest.mark.parametrize('width', [1280, 400])
def test_defaults_are_saved_by_keyboard_and_preselected(browser, rig, tmp_path, width):  # noqa: F811
    folder = tmp_path / 'work'
    subprocess.run(['git', 'init', '-q', str(folder)], check=True)
    pid = rig.http('POST', '/v1/projects', body={
        'name': 'one', 'root_paths': [str(folder)], 'idempotency_key': 'p1'}).json()['project']['id']
    check = Checks()
    context, page, errors = _open(browser, rig, viewport={'width': width, 'height': 900})
    _go(page, '#/world')
    page.locator('[data-project="%s"] a' % pid).click()
    section = page.locator('[data-defaults]')
    section.wait_for()
    check('Nothing is set' in section.inner_text(), section.inner_text())

    section.get_by_role('button', name='Change defaults…').press('Enter')
    cost = _field(section, 'Cost ceiling')
    check(cost.locator('option').all_inner_texts() == ['none', 'low', 'medium'],
          'a default only lowers the ceiling')
    cost.select_option('low')
    model = _field(section, 'Model')
    _field(section, 'Tool').select_option('fake_a')
    wait(page, lambda: model.locator('option').count() == 3, what='the models')
    model.select_option('fake-large')
    _field(section, 'Effort').select_option('high')
    check(_fits(section), 'the form fits')
    section.get_by_role('button', name='Save defaults').press('Enter')
    wait(page, lambda: 'cost ceiling low' in section.inner_text(), what='saved')
    check('fake-large' in section.inner_text(), section.inner_text())
    _shot(page, 'project-defaults-%d' % width)

    page.locator('summary', has_text='New session').press('Enter')
    form = page.locator('details[data-new-session]')
    wait(page, lambda: _field(form, 'Model').input_value() == 'fake-large', what='preselected')
    check(_field(form, 'Effort').input_value() == 'high', 'effort preselected')
    check(not rig.terminal.launches(), 'nothing starts by itself')

    section.get_by_role('button', name='Clear').press('Enter')
    page.locator('dialog[open]').get_by_role('button', name='Clear').press('Enter')
    wait(page, lambda: 'Nothing is set' in section.inner_text(), what='cleared')
    check(not errors, errors)
    context.close()
