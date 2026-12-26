"""Inventory row 47 in a real browser: a worktree merged into the main one after a
confirmation that says what happens, at 1280 and 400 px."""
import sys

import pytest

from v1.integration.test_fyq1807_merge import make, unhurried  # noqa: F401

from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot, sessions_core  # noqa: F401


@pytest.mark.skipif(sys.platform != 'win32',
                    reason='Core runs git in a project repository on Windows only')
@pytest.mark.parametrize('width', [1280, 400])
def test_a_worktree_is_merged_into_the_main_one(browser, sessions_core, tmp_path, width):  # noqa: F811
    person, main, _side, _rid = make(sessions_core, tmp_path)
    pid = sessions_core.http('GET', '/v1/projects').json()['projects'][0]['id']
    check = Checks()
    context, page, errors = _open(browser, sessions_core,
                                  viewport={'width': width, 'height': 900},
                                  reduced_motion='reduce')
    _go(page, '#/world/%s' % pid)
    rows = page.locator('.saved-files > li')
    rows.first.wait_for()
    other = rows.filter(has_text='branch side')
    other.get_by_role('button', name='side').press('Enter')
    button = page.get_by_role('button', name='Merge into main')
    button.wait_for()
    head = person.head(main)
    button.press('Enter')
    dialog = page.locator('dialog[open]')
    words = dialog.inner_text()
    check('Merge branch side into main' in words and 'Nothing is pushed' in words
          and '1 commit changing 2 files' in words, words)
    check(not _overflows(page), 'nothing is wider than the window')
    _shot(page, 'merge-%d' % width)
    check(person.head(main) == head, 'nothing before the confirmation')
    dialog.locator('button.primary, button.danger').last.click()
    page.get_by_text('Merged side into main as commit').wait_for()
    check(person.head(main) != head and (main / 'new.txt').exists(), 'merged')
    page.get_by_text('Nothing to merge').wait_for()
    check(not button.count(), 'no second press')
    check(not errors, errors)
    context.close()
    assert check.n >= 6
