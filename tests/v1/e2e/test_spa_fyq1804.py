"""Row 14 (Q500): "Sign in" beside an account reaches the terminal, here a recorder: nothing
is opened and no tool is started."""
import os

import pytest

from archeus.core import engine, ports, runtime
from archeus.harnesses.fake import FakeCaller
from claude_sessions import harnesses, proc
from v1.e2e.test_spa_command_close import PHONE, _open
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal

SHOTS = os.environ.get('ARCHEUS_SHOTS')


def _never(*a, **kw):
    raise AssertionError('a real terminal was asked for')


@pytest.fixture
def rig(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setattr(proc, 'spawn_terminal', _never)
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: str(tmp_path / 'bin' / 'tool'))
    monkeypatch.setattr(harnesses, 'disabled', set)
    terminal = JudgeTerminal(archeus_home)
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), terminal=terminal,
        callers=[FakeCaller('claude_code', auth_ok=False)])).start()
    assert tc.core.sessions.node is terminal        # before anything is pressed
    (tmp_path / 'account').mkdir()
    for n, kind in enumerate(('subscription_oauth', 'api_key')):
        r = tc.http('POST', '/v1/accounts', body={
            'harness_id': 'claude_code', 'label': 'Work' if not n else 'Keyed', 'auth_kind': kind,
            'home_ref': str(tmp_path / ('account' if not n else 'keyed')),
            'idempotency_key': 'add-%d' % n})
        assert r.status == 200, r.body
    tc.terminal = terminal
    yield tc
    tc.stop()


def _row(page, label):
    return page.locator('[data-account]').filter(has=page.locator('strong', has_text=label))


@pytest.mark.parametrize('name,view', [('wide', {'viewport': {'width': 1280, 'height': 900}}),
                                       ('phone', PHONE)])
def test_sign_in_is_pressed_beside_the_account(browser, rig, name, view):
    context, page, errors = _open(browser, rig, **view)
    if name == 'phone':
        page.set_viewport_size({'width': 400, 'height': 860})
    page.evaluate("() => { location.hash = '#/control/resources' }")
    row = _row(page, 'Work')
    button = row.get_by_role('button', name='Sign in', exact=True)
    button.wait_for()
    row.get_by_text('No login was found. Press Sign in, then check again.').wait_for()
    keyed = _row(page, 'Keyed')
    assert not keyed.get_by_role('button', name='Sign in', exact=True).count()
    button.click()
    row.get_by_role('status').filter(has_text='Opening a terminal window').wait_for()
    assert 'Check login again' in row.get_by_role('status').inner_text()
    (launch,) = rig.terminal.launches()
    assert len(launch['argv']) >= 1 and 'CLAUDE_CONFIG_DIR' in launch['env_keys']
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    if SHOTS:
        row.scroll_into_view_if_needed()
        page.screenshot(path=os.path.join(SHOTS, name + '.png'))
    button.click()
    row.get_by_text('already opening').wait_for()
    assert not row.get_by_role('status').filter(has_text='Opening a terminal window').count()
    assert len(rig.terminal.launches()) == 1
    assert all('409' in e for e in errors), errors          # the refused second press
    context.close()


def test_on_another_device_there_is_no_button_and_the_reason_is_shown(browser, rig):
    context, page, errors = _open(browser, rig, viewport={'width': 1280, 'height': 900})

    def elsewhere(route):
        response = route.fetch()
        body = response.json()
        body['client']['origin'] = 'paired'
        route.fulfill(response=response, json=body)
    context.route('**/v1/sync*', elsewhere)
    page.reload()
    page.evaluate("() => { location.hash = '#/control/resources' }")
    row = _row(page, 'Work')
    row.get_by_text('Sign in on the computer running Archeus').wait_for()
    assert not row.get_by_role('button', name='Sign in', exact=True).count()
    assert rig.terminal.launches() == []
    context.unroute_all(behavior='ignoreErrors')    # a /v1/sync may still be on its way
    context.close()
