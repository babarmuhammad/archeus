"""The folders of a project's page in a real browser against a real Core. Every folder is
made here; the home folder is pinned."""
import pytest

from archeus.infra import folders

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot


@pytest.mark.parametrize('width', [1280, 400])
def test_a_folder_is_made_first_and_another_removed(browser, core, tmp_path, monkeypatch, width):
    first, second = tmp_path / 'first', tmp_path / 'second'
    for p in (first, second):
        (p / '.git').mkdir(parents=True)
    monkeypatch.setattr(folders, '_home', lambda: str(tmp_path))
    pid = core.http('POST', '/v1/projects', body={
        'name': 'one', 'root_paths': [str(first), str(second)],
        'idempotency_key': 'p1'}).json()['project']['id']
    roots = lambda: core.http('GET', '/v1/projects/%s' % pid).json()['root_paths']
    check = Checks()
    context, page, errors = _open(browser, core, viewport={'width': width, 'height': 900})

    _go(page, '#/world/%s' % pid)
    page.locator('summary', has_text='Folders').click()
    dialog = page.locator('dialog[open]')
    page.get_by_role('button', name='Make this the first folder').click()
    check('instructions are the ones read' in dialog.inner_text(), 'it says what changes')
    dialog.get_by_role('button', name='Make this the first folder').click()
    wait(page, lambda: roots() == [str(second), str(first)], what='the second folder is first')
    row = page.locator('li', has_text=str(first))
    wait(page, lambda: row.get_by_role('button', name='Remove folder').count() == 1,
         what='the page is read again')
    check(not _overflows(page), 'the folders fit the width')
    _shot(page, 'folders-%d' % width)
    row.get_by_role('button', name='Remove folder').click()
    check('Nothing on disk is touched' in dialog.inner_text(), 'it says what is kept')
    dialog.get_by_role('button', name='Remove folder').click()
    wait(page, lambda: roots() == [str(second)], what='the folder is out')
    wait(page, lambda: str(first) not in page.locator('main').inner_text(), what='it is gone')
    check(first.is_dir(), 'the folder itself is kept')
    assert errors == [], errors
    context.close()
