"""The private switch turned on and off by keyboard in a real browser against a real Core."""
import subprocess

import pytest

from .conftest import wait
from .test_spa_new_session import _fits, rig  # noqa: F401 (fixture)
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _shot


@pytest.mark.parametrize('width', [1280, 400])
def test_the_private_switch_goes_on_and_off(browser, rig, tmp_path, width):  # noqa: F811
    folder = tmp_path / 'work'
    subprocess.run(['git', 'init', '-q', str(folder)], check=True)
    pid = rig.http('POST', '/v1/projects', body={
        'name': 'one', 'root_paths': [str(folder)], 'idempotency_key': 'p1'}).json()['project']['id']

    def stored():
        return rig.http('GET', '/v1/projects/%s' % pid).json()['private']
    check = Checks()
    context, page, errors = _open(browser, rig, viewport={'width': width, 'height': 900})
    _go(page, '#/world')
    page.locator('[data-project="%s"] a' % pid).click()
    section = page.locator('[data-private]')
    section.wait_for()
    check('Private project: off.' in section.inner_text(), section.inner_text())

    section.get_by_role('button', name='Make private').press('Enter')
    wait(page, lambda: 'Private project: on.' in section.inner_text(), what='private')
    check(stored() is True, 'Core holds it')
    check('What was shared before stays shared' in section.inner_text(), section.inner_text())
    check(_fits(section), 'the section fits')
    _shot(page, 'project-private-%d' % width)

    section.get_by_role('button', name='Turn private off').press('Enter')
    page.locator('dialog[open]').get_by_role('button', name='Turn private off').press('Enter')
    wait(page, lambda: 'Private project: off.' in section.inner_text(), what='open again')
    check(stored() is False, 'Core holds it')
    check(not errors, errors)
    context.close()
