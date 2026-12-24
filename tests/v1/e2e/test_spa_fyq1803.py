"""Adding a folder on a project's page in a real browser against a real Core. Every folder is
made here; the home folder is pinned."""
import pytest

from archeus.infra import folders

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot


@pytest.mark.parametrize('width', [1280, 400])
def test_a_folder_is_added_to_a_project_after_a_confirmation(browser, core, tmp_path,
                                                            monkeypatch, width):
    first, second = tmp_path / 'first', tmp_path / 'second'
    for p in (first, second):
        (p / '.git').mkdir(parents=True)
    monkeypatch.setattr(folders, '_home', lambda: str(tmp_path))
    pid = core.http('POST', '/v1/projects', body={
        'name': 'one', 'root_paths': [str(first)], 'idempotency_key': 'p1'}).json()['project']['id']
    check = Checks()
    context, page, errors = _open(browser, core, viewport={'width': width, 'height': 900})

    _go(page, '#/world/%s' % pid)
    page.locator('summary', has_text='Add a folder').click()
    button = page.get_by_role('button', name='Add folder')
    field = page.get_by_role('combobox', name='Folder on the computer running Archeus')
    field.fill(str(first))
    field.press('Tab')          # leaves the field: no suggestion list over the button
    button.click()
    dialog = page.locator('dialog[open]')
    check('may work in that folder too' in dialog.inner_text(), 'it says what widens')
    dialog.get_by_role('button', name='Add folder').click()
    wait(page, lambda: 'already in this project' in page.locator('main').inner_text(),
         what='the refusal is said')
    field.fill(str(second))
    field.press('Tab')          # leaves the field: no suggestion list over the button
    check(not _overflows(page), 'the form fits the width')
    _shot(page, 'add-folder-%d' % width)
    button.click()
    dialog.get_by_role('button', name='Add folder').click()
    wait(page, lambda: str(second) in page.locator('main').inner_text(), what='the new root is shown')
    wait(page, lambda: field.input_value() == '', what='the field is emptied')
    check(not _overflows(page), 'two roots fit the width')
    _shot(page, 'added-folder-%d' % width)
    refused, = errors           # the browser logs the one refusal above
    assert '400' in refused, errors
    context.close()
