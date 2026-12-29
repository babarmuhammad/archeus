"""Q511 on a project's page in a real browser: a folder that does not answer is said in
Core's words. The search is a child that only sleeps."""
from archeus.core.world import inspection

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open


def test_a_folder_that_does_not_answer_is_said(browser, core, tmp_path, monkeypatch):
    for name in ('a', 'b'):
        (tmp_path / name / '.git').mkdir(parents=True)
    pid = core.http('POST', '/v1/projects', body={
        'name': 'one', 'root_paths': [str(tmp_path / 'a')],
        'idempotency_key': 'p1'}).json()['project']['id']
    monkeypatch.setattr(inspection, '_CHILD', 'import time; time.sleep(600)', raising=False)
    monkeypatch.setattr(inspection, 'WALK_SECONDS', 2, raising=False)
    check = Checks()
    context, page, errors = _open(browser, core, viewport={'width': 1280, 'height': 900})
    _go(page, '#/world/%s' % pid)
    page.locator('summary', has_text='Add a folder').click()
    field = page.get_by_role('combobox', name='Folder on the computer running Archeus')
    field.fill(str(tmp_path / 'b'))
    field.press('Tab')
    page.get_by_role('button', name='Add folder').click()
    page.locator('dialog[open]').get_by_role('button', name='Add folder').click()
    wait(page, lambda: 'did not answer in time' in page.locator('main').inner_text(),
         what='the refusal is said')
    check('Nothing was saved' in page.locator('main').inner_text(), 'and that nothing was kept')
    refused, = errors
    assert '400' in refused, errors
    context.close()
