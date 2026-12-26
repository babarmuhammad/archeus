"""A session found and linked to a mission, in a real browser, from the
keyboard, at desktop and 400 px."""
import pytest

from archeus.core import ports, runtime
from archeus.harnesses.fake import FakeHarness
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal, session_adapters

from .conftest import wait
from .test_spa_p16 import DEPLOY, Checks, _go, _mission, _open
from .test_spa_session_record import _overflows, _shot


def _post(tc, path, **body):
    r = tc.http('POST', path, body=body)
    assert r.status == 200, r.body
    return r.json()


@pytest.fixture
def sessions_core(archeus_home):
    # a plan that deploys waits for approval, so its mission stays unfinished
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(DEPLOY), executors=[FakeHarness()],
        sessions=session_adapters(), terminal=JudgeTerminal(archeus_home))).start()
    yield tc
    tc.stop()


@pytest.mark.parametrize('width', [1280, 400])
def test_find_a_session_and_continue_a_mission(browser, sessions_core, tmp_path, width):
    from v1.integration.test_sessions_http import _register
    tc = sessions_core
    one = _register(tc, tmp_path)
    _post(tc, '/v1/sessions/%s/rename' % one['id'], title='Tidal tables', idempotency_key='r')
    for i in range(100):
        _post(tc, '/v1/sessions', harness_id='fake_a', cwd=str(tmp_path),
              idempotency_key='s%d' % i)
    mid = _mission(tc, 'Repair the lamp')
    check = Checks()
    context, page, errors = _open(browser, tc, viewport={'width': width, 'height': 900},
                                  reduced_motion='reduce')
    rows = page.locator('[data-session]')
    count = page.locator('[data-count]')

    _go(page, '#/control/sessions')
    rows.first.wait_for()
    check(rows.count() == 100 and count.inner_text() == '101 of 101', 'the first hundred')
    page.get_by_role('button', name='Show more').press('Enter')
    wait(page, lambda: rows.count() == 101, what='the rest')
    page.get_by_label('Search').press_sequentially('tidal')
    wait(page, lambda: rows.count() == 1, what='the one found')
    check(count.inner_text() == '1 of 101', 'the count')
    check(page.get_by_label('Search').input_value() == 'tidal', 'typing is not undone')
    check('q=tidal' in page.url, 'the address keeps the search')
    check('no project' in rows.inner_text(), 'the row says its project')
    check(not _overflows(page), 'nothing is wider than the window')
    _shot(page, 'sessions-%d' % width)
    page.reload()
    rows.first.wait_for()
    check(rows.count() == 1 and page.get_by_label('Search').input_value() == 'tidal',
          'a reload keeps it')

    rows.locator('a').press('Enter')
    page.get_by_role('heading', name='Tidal tables', exact=True).wait_for()
    page.go_back()
    wait(page, lambda: rows.count() == 1 and 'q=tidal' in page.url, what='Back keeps it')
    rows.locator('a').press('Enter')

    link = page.locator('[data-link]')
    link.get_by_label('Mission').select_option(mid)
    link.get_by_role('button', name='Continue mission').press('Enter')
    link.get_by_role('button', name='Change').wait_for()
    check(tc.http('GET', '/v1/sessions/' + one['id']).json()['mission_id'] == mid, 'linked')
    wait(page, lambda: 'Repair the lamp' in link.inner_text(), what='it says which mission')
    check(not _overflows(page), 'the page is not wider than the window')
    _shot(page, 'session-link-%d' % width)
    link.get_by_label('Mission').select_option(label='Not for a mission')
    link.get_by_role('button', name='Change').press('Enter')
    link.get_by_role('button', name='Continue mission').wait_for()
    check(tc.http('GET', '/v1/sessions/' + one['id']).json()['mission_id'] is None, 'taken back')

    page.get_by_role('button', name='Close', exact=True).first.wait_for()
    _go(page, '#/control/sessions?q=zzz&state=lost')
    empty = page.get_by_text('No session matches')
    empty.wait_for()
    check('zzz' in empty.inner_text() and 'Lost' in empty.inner_text(), 'it names the filters')
    page.get_by_role('button', name='Clear filters').press('Enter')
    wait(page, lambda: count.inner_text() == '101 of 101', what='cleared')
    assert not errors, errors
    context.close()
