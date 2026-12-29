"""P22 in a real browser: a session is named and archived, leaves the list and
comes back; its transcript is read as text, paged, and exported; a transcript
that is gone says so and downloads nothing. Desktop and 400 px."""
import os

import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.sessions import FakeSessions

from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal, session_adapters

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open

#: a folder to keep screenshots in, when a person wants to look
SHOTS = os.environ.get('ARCHEUS_SHOTS')


@pytest.fixture
def sessions_core(archeus_home):
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
        sessions=session_adapters(), terminal=JudgeTerminal(archeus_home))).start()
    yield tc
    tc.stop()


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + '.png'), full_page=True)


def _overflows(page):
    return page.evaluate('() => document.documentElement.scrollWidth > window.innerWidth')


@pytest.mark.parametrize('width', [1280, 400])
def test_name_archive_read_export_and_gone(browser, sessions_core, tmp_path, width):
    from v1.integration.test_sessions_http import _register
    turns = [('user', 'Why does <img src=x onerror=alert(1)> fail?'),
             ('assistant', 'Because\n\n    it is text.\n' + 'z' * 300)]
    turns += [('user', 'turn %d' % i) for i in range(2, 130)]
    s = _register(sessions_core, tmp_path, turns=turns)
    check = Checks()
    context, page, errors = _open(browser, sessions_core,
                                  viewport={'width': width, 'height': 900},
                                  reduced_motion='reduce')
    row = page.locator('[data-session="%s"]' % s['id'])

    _go(page, '#/control/sessions')
    row.wait_for()
    row.locator('a').click()
    page.get_by_role('heading', name='Session', exact=True).wait_for()
    page.locator('summary', has_text='Rename').click()
    page.get_by_label('Name (empty').fill('Login bug')
    page.get_by_role('button', name='Save name').press('Enter')
    page.get_by_role('heading', name='Login bug', exact=True).wait_for()
    check(True, 'the name is the heading, saved from the keyboard')

    page.get_by_role('tab', name='Transcript').click()
    said = page.locator('.transcript li')
    said.first.wait_for()
    check(said.count() == 100 and page.locator('.transcript img').count() == 0,
          'a page of 100 messages, markup shown as text')
    check('<img src=x' in said.first.inner_text(), 'the text is there')
    check(not _overflows(page), 'nothing is wider than the window')
    _shot(page, 'transcript-%d' % width)
    page.get_by_role('button', name='Later').press('Enter')
    wait(page, lambda: said.count() == 30, what='the second page')
    check(page.evaluate("() => document.activeElement?.classList.contains('transcript')"),
          'focus stays with the messages after a page turn')
    with page.expect_download() as got:
        page.get_by_role('button', name='Export as Markdown').click()
    md = open(got.value.path(), encoding='utf-8').read()
    check(md.startswith('# Login bug\n') and 'turn 129' in md and '<img src=x' in md,
          'the export holds every page')

    page.get_by_role('button', name='Archive').click()
    page.get_by_role('button', name='Restore to the list').wait_for()
    _go(page, '#/control/sessions')
    page.locator('summary', has_text='Archived (1)').wait_for()
    check(not row.is_visible() and page.get_by_text('Every session is archived.').is_visible(),
          'an archived session is out of the list')
    _shot(page, 'list-archived-%d' % width)
    page.locator('summary', has_text='Archived (1)').click()
    check(not _overflows(page), 'the archived list fits')
    row.locator('a').click()
    _shot(page, 'inspector-%d' % width)
    page.get_by_role('button', name='Restore to the list').click()
    page.get_by_role('button', name='Archive').wait_for()

    os.remove(FakeSessions('fake_a').path(s['provider_session_ref']))
    downloads = []
    page.on('download', lambda d: downloads.append(d))
    page.reload()
    page.get_by_role('tab', name='Transcript').click()
    page.get_by_text('The transcript is gone').wait_for()
    check(not page.get_by_role('button', name='Export as Markdown').count() and not downloads,
          'a gone transcript offers no export and writes no file')
    _shot(page, 'gone-%d' % width)
    check(not errors, errors)
    context.close()
    assert check.n >= 9
