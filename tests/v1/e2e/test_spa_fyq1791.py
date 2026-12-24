"""Inventory row 47 in a real browser: a repository's worktrees and one's changes, at 1280
and 400 px, by keyboard."""
import sys

import pytest

from v1.integration.test_fyq1791_worktrees import git, register, repo, tree, write

from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot, sessions_core  # noqa: F401


@pytest.mark.skipif(sys.platform != 'win32',
                    reason='Core runs git in a project repository on Windows only')
@pytest.mark.parametrize('width', [1280, 400])
def test_worktrees_and_their_changes(browser, sessions_core, tmp_path, width):  # noqa: F811
    main = repo(tmp_path / 'main')
    side = tree(main, 'side-' + 'long_' * 12, '-b', 'side')
    write(side, 'a.txt', 'one\n' + 'w' * 400 + '\n')
    write(main, 'a.txt', 'one\nmine\n')
    git(main, 'worktree', 'lock', str(side))
    register(sessions_core, main)
    pid = sessions_core.http('GET', '/v1/projects').json()['projects'][0]['id']
    check = Checks()
    context, page, errors = _open(browser, sessions_core,
                                  viewport={'width': width, 'height': 900},
                                  reduced_motion='reduce')
    _go(page, '#/world/%s' % pid)
    page.get_by_role('heading', name='Worktrees', exact=True).wait_for()
    rows = page.locator('.saved-files > li')
    rows.first.wait_for()
    check(rows.count() == 2, 'both worktrees')
    other = rows.nth(1)
    words = other.inner_text()
    check('branch side' in words and '1 file changed' in words and 'locked' in words, words)
    check('Changed the same file as main' in words and 'a.txt' in words, words)
    check(not page.locator('.diff').count(), 'no contents before a worktree is chosen')
    other.get_by_role('button', name='side-').press('Enter')
    page.locator('.diff li.add').first.wait_for()
    check(page.locator('.diff li.add').first.inner_text().startswith('+'), 'a sign, not only a colour')
    check(not _overflows(page), 'nothing is wider than the window')
    _shot(page, 'worktrees-%d' % width)
    choice = page.get_by_label('Compare')
    choice.focus()
    choice.press('ArrowDown')
    page.get_by_text('Nothing changed in this comparison.').wait_for()
    check(choice.input_value() == 'staged', 'chosen by keyboard')
    check(not errors, errors)
    context.close()
    assert check.n >= 7
