"""Control > Help in a real browser against a real Core (inventory row 55): `?`
and the command bar open it, it is read by keyboard at a desktop and a phone
width, and the accessibility check finds nothing serious."""

import os

from .conftest import need, wait
from .test_spa_p16 import AXE, Checks, _go, _open

SECTIONS = ['autonomy', 'automations', 'resources', 'sessions', 'devices', 'instructions',
            'usage', 'logs', 'appearance', 'help', 'about']


def _at_help(page):
    return page.evaluate('() => location.hash') == '#/control/help'


def _blur(page):
    page.evaluate('() => document.activeElement?.blur()')


def test_help_is_opened_and_read_by_keyboard(browser, core):
    need(os.path.isfile(AXE), 'axe-core is not installed (npm ci in clients/app)')
    check = Checks()
    for width, height in ((1280, 800), (400, 800)):
        context, page, errors = _open(browser, core, platform='Win32', bypass_csp=True,
                                      viewport={'width': width, 'height': height})
        _blur(page)
        page.keyboard.press('Shift+?')
        wait(page, lambda page=page: _at_help(page), what='? opens Help')
        page.get_by_role('heading', name='Keys', exact=True).wait_for()
        text = page.locator('main').inner_text()
        for words in ('Every mission, grouped by what it waits on', 'Alt 1', 'Ctrl ,', 'Go to Work',
                      'archeus tui', 'archeus --help', 'Shift F10'):
            check(words in text, '%r at %d' % (words, width))
        listed = page.locator('main section').filter(
            has=page.get_by_role('heading', name='In Control', exact=True))
        for section in SECTIONS:
            check(listed.locator('dl a[href="#/control/%s"]' % section).count() == 1, section)
        check(page.evaluate('() => document.documentElement.scrollWidth <= innerWidth'),
              'no sideways scroll at %d' % width)
        if width == 1280:
            tall = page.evaluate('() => document.documentElement.scrollHeight')
            check(tall <= 2 * height, 'two screens: %d px' % tall)
        page.add_script_tag(path=AXE)
        bad = page.evaluate('async () => (await axe.run(document, {resultTypes: ["violations"]}))'
                            '.violations.filter(v => ["serious", "critical"].includes(v.impact))'
                            '.map(v => v.id)')
        check(not bad, bad)
        # a link of the five first things, by keyboard
        page.get_by_role('link', name='Answer what needs you', exact=True).focus()
        page.keyboard.press('Enter')
        wait(page, lambda page=page: page.evaluate('() => location.hash') == '#/attention',
             what='the link goes to the place')

        _go(page, '#/now')
        page.get_by_placeholder('Tell Archeus what you want…').focus()
        page.keyboard.press('Shift+?')
        page.wait_for_timeout(200)
        check(page.evaluate('() => location.hash') == '#/now', '? in a text field stays text')

        for word in ('Help', 'keys', 'shortcuts'):
            _go(page, '#/now')
            _blur(page)
            page.keyboard.press('Control+k')
            page.locator('dialog.command input').fill(word)
            page.keyboard.press('Shift+?')   # typing in the bar is typing
            page.keyboard.press('Backspace')
            check(page.evaluate('() => location.hash') == '#/now', '? in the bar stays text')
            page.keyboard.press('Enter')
            wait(page, lambda page=page: _at_help(page), what='the bar finds Help by %s' % word)
        check(not errors, errors)
        context.close()
    assert check.n >= 30


def test_help_lists_no_alt_digit_on_linux(browser, core):
    context, page, _errors = _open(browser, core, platform='Linux x86_64')
    _go(page, '#/control/help')
    page.get_by_role('heading', name='Keys', exact=True).wait_for()
    text = page.locator('main').inner_text()
    assert 'Alt 1' not in text and 'Alt J' in text
    context.close()
