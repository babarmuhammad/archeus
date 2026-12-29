"""P22-42 in a real browser against a real Core: Control > About lists versions
and one button checks for updates, at a desktop and a phone width."""

from claude_sessions import versions
from v1.integration.test_fyq1775_updates import feeds, installed  # noqa: F401  (fixtures)

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open


def test_control_about_lists_versions_and_checks_on_demand(feeds, installed, browser, core):  # noqa: F811
    check = Checks()
    for width in (1280, 400):
        context, page, errors = _open(browser, core, viewport={'width': width, 'height': 900})
        _go(page, '#/control/about')
        section = page.locator('section').filter(has=page.get_by_role(
            'heading', name='Installed tools and updates'))
        row = section.locator('[data-tool="claude_code"]')
        row.wait_for()
        if width == 1280:
            check('not checked yet' in row.inner_text(), 'nothing is claimed before a check')
            check(feeds.asked == [], 'opening the screen asks nothing')
            section.get_by_role('button', name='Check for updates').click()
        wait(page, lambda row=row: '2.1.300' in row.inner_text(), what='the checked version is shown')
        for words in ('2.1.200', 'update available',
                      'npm install -g @anthropic-ai/claude-code@latest'):
            check(words in row.inner_text(), '%s at %d' % (words, width))
        check('Archeus does not check this tool' in section.inner_text(), 'pi says why it has none')
        check(page.evaluate('() => document.documentElement.scrollWidth <= innerWidth'),
              'no sideways scroll at %d' % width)
        check(not errors, errors)
        context.close()
    check(len(feeds.asked) == 2 and versions.NPM_URL in [q.full_url for q in feeds.asked],
          'one check, one request per feed')
