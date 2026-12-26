"""P22 row 24 (fyq1786) in a real browser against a real Core: going through what
Archeus learned, one item after another, by keyboard."""

from archeus.core.application import knowledge
from archeus.core.domain import ids
from archeus.core.domain.values import Ref

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open


def _write(tc, fn, **kw):
    actor = Ref('user_device', tc.http('GET', '/v1/sync').json()['client']['principal_id'])
    return tc.core.db.writer.execute(lambda tx, **_: fn(tx, actor, **kw), {})


def _note(tc, title, supersedes=None):
    return _write(tc, lambda tx, actor: knowledge.new_item(
        tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, type='LESSON', title=title,
        text=title + ', in full.', source_kind='user', supersedes_id=supersedes).id)


def _move(tc, verb, kid):
    r = tc.http('POST', '/v1/knowledge/%s/%s' % (kid, verb), body={'idempotency_key': verb + kid})
    assert r.status == 200, r.body


def _state(tc, kid):
    return tc.http('GET', '/v1/knowledge/' + kid).json()['state']


def test_each_candidate_is_read_and_decided_by_one_key(browser, core):
    check = Checks()
    old = _note(core, 'Deploys run on Friday')
    _move(core, 'confirm', old)
    gone = _note(core, 'A rule since withdrawn')
    _move(core, 'confirm', gone)
    a = _note(core, 'First learned')
    b = _note(core, 'Deploys run on Monday', supersedes=old)
    c = _note(core, 'Third learned')
    d = _note(core, 'Replaces a withdrawn rule', supersedes=gone)
    e = _note(core, 'Fifth learned')
    _move(core, 'retract', gone)

    context, page, errors = _open(browser, core, viewport={'width': 1280, 'height': 900})
    posts = []
    page.on('request', lambda r: posts.append(r.url) if r.method == 'POST' and '/v1/knowledge/' in r.url else None)
    head = page.locator('[data-review] h3')
    spoken = page.locator('[data-review-said]')

    def at(title):
        wait(page, lambda: head.count() == 1 and head.inner_text() == title, what='at ' + title)

    def focused(title):
        wait(page, lambda: page.evaluate('() => document.activeElement.tagName + "|" + document.activeElement.textContent')
             == 'H3|' + title, what='focus on ' + title)

    def says(text):
        wait(page, lambda: spoken.inner_text() == text, what='said: %s, not %s' % (text, spoken.inner_text()))

    _go(page, '#/world')
    page.get_by_role('tab', name='Knowledge').click()
    page.get_by_role('link', name='To review · 5').focus()
    page.keyboard.press('Enter')
    at('First learned')
    wait(page, lambda: page.evaluate('() => document.activeElement.textContent') == 'To review', what='focus on entry')
    check('5 to review' in page.locator('[data-review]').inner_text(), 'how many wait')
    check('First learned, in full.' in page.locator('[data-review]').inner_text(), 'the whole text')
    check(spoken.get_attribute('role') == 'status', 'what happened is said')
    for name, key in (('Confirm', 'C'), ('Reject', 'R'), ('Skip', 'S')):
        button = page.get_by_role('button', name=name, exact=True)
        check(button.locator('kbd').inner_text().strip() == key and button.get_attribute('aria-keyshortcuts') == key,
              'the key is named on the button: ' + name)
    check('A rejected item cannot be brought back.' in page.locator('[data-review]').inner_text(), 'no undo is promised')

    # keys do nothing inside a field
    page.locator('[data-review] select').focus()
    page.keyboard.press('c')
    page.keyboard.press('s')
    page.wait_for_timeout(300)
    check(not posts and head.inner_text() == 'First learned', 'nothing happened in the field')
    head.focus()

    page.keyboard.press('c')
    at('Deploys run on Monday')
    focused('Deploys run on Monday')
    says('Confirmed. 4 left.')
    check(_state(core, a) == 'CONFIRMED', 'Core confirmed it')
    side = page.locator('[data-beside="replaces"]')
    side.wait_for()
    check('Deploys run on Friday, in full.' in side.inner_text(), 'the one it would replace is beside it')

    page.keyboard.press('r')
    at('Third learned')
    focused('Third learned')
    says('Rejected. 3 left.')
    check(_state(core, b) == 'RETRACTED' and _state(core, old) == 'CONFIRMED', 'Core rejected it')

    _move(core, 'confirm', c)                                   # someone else decides it
    at('Replaces a withdrawn rule')
    focused('Replaces a withdrawn rule')
    says('“Third learned” was already decided (confirmed); passed over. 2 left.')

    page.keyboard.press('c')                                    # Core refuses: what it replaces is gone
    alert = page.locator('[data-review] [role="alert"]')
    alert.wait_for()
    check(alert.inner_text().strip() != '', 'it says why')
    check(head.inner_text() == 'Replaces a withdrawn rule' and _state(core, d) == 'CANDIDATE', 'and keeps the item')

    page.set_viewport_size({'width': 400, 'height': 844})
    check(page.evaluate('() => document.documentElement.scrollWidth - innerWidth') <= 0, 'a phone: nothing scrolls sideways')
    page.keyboard.press('s')
    at('Fifth learned')
    focused('Fifth learned')
    says('Skipped. 1 left.')
    page.keyboard.press('s')
    at('None is left')
    focused('None is left')
    says('Skipped. 0 left.')
    check('2 were skipped' in page.locator('[data-review]').inner_text(), 'the skipped ones are named')
    check(page.evaluate('() => document.documentElement.scrollWidth - innerWidth') <= 0, 'the end fits a phone')

    # the next review holds the skipped ones
    _go(page, '#/world')
    _go(page, '#/world/review')
    at('Replaces a withdrawn rule')
    check('2 to review' in page.locator('[data-review]').inner_text(), 'skipped ones come back')
    _move(core, 'reject', d)
    _move(core, 'reject', e)
    wait(page, lambda: head.inner_text() == 'None is left', what='decided elsewhere, to the end')
    _go(page, '#/world')
    _go(page, '#/world/review')
    at('Nothing waits to be reviewed')
    errors = [x for x in errors if '409' not in x and '400' not in x]     # the refused confirm
    check(not errors, errors)
    context.close()
    assert check.n >= 15


def test_without_control_the_decisions_are_not_offered(browser, core):
    check = Checks()
    a = _note(core, 'First learned')
    _note(core, 'Second learned')
    context, page, errors = _open(browser, core, scopes=('observe',))
    posts = []
    page.on('request', lambda r: posts.append(r.url) if r.method == 'POST' and '/v1/knowledge/' in r.url else None)
    _go(page, '#/world/review')
    head = page.locator('[data-review] h3')
    wait(page, lambda: head.count() == 1 and head.inner_text() == 'First learned', what='the first item')
    check(page.get_by_role('button', name='Confirm', exact=True).count() == 0, 'no Confirm')
    check(page.get_by_role('button', name='Reject', exact=True).count() == 0, 'no Reject')
    check('“control”' in page.locator('[data-review]').inner_text(), 'and it says why')
    page.keyboard.press('c')
    page.keyboard.press('r')
    page.keyboard.press('s')
    wait(page, lambda: head.inner_text() == 'Second learned', what='skip still works')
    check(not posts and _state(core, a) == 'CANDIDATE', 'nothing was sent')
    check(not errors, errors)
    context.close()
    assert check.n >= 5
