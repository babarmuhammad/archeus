"""What only the programming interface could do, or a screen told wrongly, now on screen:
the hand-back waiver, a policy rule, Cancel mission, the waits in Attention and what Stop
says, at desktop and phone widths."""
import os

import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses.fake import FakeHarness
from v1.e2e.test_spa_command_close import PHONE, _open
from v1.e2e.test_spa_p16 import _go, _mission, _settled, deploy, slow  # noqa: F401
from v1.judge.http import TempCore

expect = pytest.importorskip('playwright.sync_api').expect
SHOTS = os.environ.get('ARCHEUS_SHOTS')
WIDTHS = [('wide', {'viewport': {'width': 1280, 'height': 900}}), ('phone', PHONE)]


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + '.png'), full_page=True)


def _fits(page):
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')


class _Rejects(ports.ScriptedReview):
    def __init__(self):
        super().__init__()
        self.verdicts = type('All', (dict,), {'get': lambda s, k, d=None: 'reject'})()


def _core(home, **over):
    return TempCore(home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()],
        **over)).start()


@pytest.fixture
def silent(archeus_home):
    """The agent ends well and hands nothing back but 'done'."""
    tc = _core(archeus_home, scenarios={'work': [{'emit': {'type': 'result', 'summary': 'done'}}]})
    yield tc
    tc.stop()


@pytest.fixture
def rejecting(archeus_home):
    tc = _core(archeus_home, reviewer=_Rejects())
    yield tc
    tc.stop()


@pytest.mark.parametrize('name,view', WIDTHS)
def test_an_incomplete_hand_back_is_waived_on_the_evidence_tab(browser, silent, name, view):
    mid = _mission(silent)
    _settled(silent, mid, 'REVIEWING')
    context, page, errors = _open(browser, silent, **view)
    _go(page, '#/o/mission/%s/evidence' % mid)
    box = page.locator('[data-handback]')
    box.wait_for()
    assert 'ended without its report' in box.inner_text() \
        or 'report' in box.inner_text(), box.inner_text()
    _shot(page, name + '-handback')
    box.get_by_role('textbox').fill('I read the change myself')
    box.get_by_role('button', name='Waive the report').click()
    box.wait_for(state='detached')
    _fits(page)
    assert not errors, errors
    context.close()


@pytest.mark.parametrize('name,view', WIDTHS)
def test_a_rule_is_tried_and_saved_from_autonomy(browser, core, name, view):
    context, page, errors = _open(browser, core, **view)
    _go(page, '#/control/autonomy')
    form = page.locator('[data-add-rule]')
    form.wait_for()
    form.get_by_label('Action class').select_option('deploy')
    form.get_by_label('Decision').select_option('DENY')
    form.get_by_text('locked', exact=False).wait_for()
    form.get_by_role('button', name='Simulate').click()
    form.get_by_text('nothing was saved', exact=False).wait_for()
    _shot(page, name + '-rule-tried')
    form.get_by_role('button', name='Save rule').click()
    form.get_by_role('button', name='Save rule').wait_for(state='detached')
    rules = core.http('GET', '/v1/policies').json()['rules']
    assert [(r['action_class'], r['decision']) for r in rules] == [('deploy', 'DENY')]
    _fits(page)
    _shot(page, name + '-rule-saved')
    assert not errors, errors
    context.close()


@pytest.mark.parametrize('name,view', WIDTHS)
def test_a_mission_is_cancelled_from_its_screen(browser, deploy, name, view):  # noqa: F811
    mid = _mission(deploy, 'Deploy the docs')
    _settled(deploy, mid, 'APPROVAL_REQUIRED')
    context, page, errors = _open(browser, deploy, **view)
    _go(page, '#/o/mission/%s' % mid)
    page.get_by_role('button', name='Cancel mission…').click()
    card = page.locator('article[aria-label="cancel mission"]')
    card.wait_for()
    assert 'does not come back' in card.inner_text()
    # a person lands on the card: its button is on screen without hunting for it
    expect(card.get_by_role('button', name='Cancel mission', exact=True)).to_be_in_viewport()
    _fits(page)
    _shot(page, name + '-cancel')
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + '-cancel-viewport.png'))
    card.get_by_role('button', name='Cancel mission', exact=True).click()
    _settled(deploy, mid, 'CANCELLED')
    assert not errors, errors
    context.close()


@pytest.mark.parametrize('name,view', WIDTHS)
def test_a_rejected_result_is_listed_under_attention(browser, rejecting, name, view):
    mid = _mission(rejecting)
    _settled(rejecting, mid, 'REVIEWING')
    context, page, errors = _open(browser, rejecting, **view)
    _go(page, '#/attention')
    page.get_by_text('The review rejected the result: you decide').first.wait_for()
    _fits(page)
    _shot(page, name + '-attention')
    assert not errors, errors
    context.close()


def test_stop_on_a_paused_mission_says_it_stays_paused(browser, slow):  # noqa: F811
    mid = _mission(slow)
    _settled(slow, mid, 'EXECUTING')
    r = slow.http('POST', '/v1/missions/%s/pause' % mid, body={'idempotency_key': 'pause-1'})
    assert r.status == 200, r.body
    _settled(slow, mid, 'PAUSED')
    context, page, errors = _open(browser, slow)
    _go(page, '#/o/mission/%s' % mid)
    page.get_by_role('button', name='Stop', exact=True).click()
    page.get_by_text('the mission stays paused', exact=False).wait_for()
    _shot(page, 'wide-stop-paused')
    assert not errors, errors
    context.close()
