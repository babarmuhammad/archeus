"""P22 in a real browser: the saved file versions of a session, at 1280 and 400 px."""
import os

import pytest

from v1.integration.test_session_file_versions import saved

from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot, sessions_core  # noqa: F401


@pytest.mark.parametrize('width', [1280, 400])
def test_files_and_their_diff(browser, sessions_core, tmp_path, width):  # noqa: F811
    wide = 'w' * 400
    sid, _ = saved(sessions_core, tmp_path, {
        'older.txt': ['only one\n'],
        'src/' + 'deep_' * 12 + 'a.py': ['one\n', 'one\ntwo\n', 'one\n' + wide + '\n']})
    check = Checks()
    context, page, errors = _open(browser, sessions_core,
                                  viewport={'width': width, 'height': 900},
                                  reduced_motion='reduce')
    _go(page, '#/o/session/%s' % sid)
    page.get_by_role('tab', name='Versions').click()
    page.get_by_role('heading', name='Saved file versions').wait_for()
    files = page.locator('.saved-files > li')
    files.first.wait_for()
    check(files.count() == 2 and 'a.py' in files.first.inner_text(), 'newest first')
    check(not page.locator('.diff').count(), 'no contents before a file is chosen')
    files.first.get_by_role('button').press('Enter')
    rows = page.locator('.diff li')
    rows.first.wait_for()
    check(page.get_by_label('From version').input_value() == '2'
          and page.get_by_label('To version').input_value() == '3', 'the last two versions')
    check(page.locator('.diff li.add').inner_text().startswith('+')
          and page.locator('.diff li.del').inner_text().startswith('-'),
          'added and removed carry a sign, not only a colour')
    check(not _overflows(page), 'nothing is wider than the window')
    _shot(page, 'files-%d' % width)
    page.get_by_label('From version').select_option('1')
    page.locator('.diff li.del').wait_for(state='detached')
    rows.first.wait_for()
    check(page.locator('.diff li.add').count() == 1, 'the diff of the chosen versions')
    files.nth(1).get_by_role('button').click()
    page.get_by_text('Only one version is saved').wait_for()
    check(not errors, errors)
    context.close()
    assert check.n >= 7
