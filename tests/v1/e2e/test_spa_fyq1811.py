"""Row 20 (fyq1811) in a real browser: "Update" on a tool with a newer version confirms, then
reaches the terminal, here a recorder: nothing is opened and no updater is started."""
import os

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.application import updates
from claude_sessions import config, harnesses, pi, proc, versions
from v1.e2e.test_spa_command_close import PHONE, _open
from v1.judge.http import TempCore
from v1.judge.support import JudgeTerminal

SHOTS = os.environ.get('ARCHEUS_SHOTS')


def _never(*a, **kw):
    raise AssertionError('a real terminal was asked for')


@pytest.fixture
def rig(archeus_home, tmp_path, monkeypatch):
    monkeypatch.setattr(proc, 'spawn_terminal', _never)
    exe = str(tmp_path / 'bin' / 'claude')
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: exe if hid in (None, 'claude')
                        else str(tmp_path / 'bin' / hid) if hid == 'codex' else None)
    monkeypatch.setattr(config, 'get_claude_exe', lambda: exe)
    monkeypatch.setattr(harnesses, 'disabled', set)
    monkeypatch.setattr(versions, 'install_mode', lambda: 'native')
    monkeypatch.setattr(versions, '_channel', lambda: 'latest')
    monkeypatch.setattr(versions, 'installed_version', lambda: '2.1.200')
    monkeypatch.setattr(versions, '_read_cache', lambda path: {'latest': '2.1.300', 'fetched': 1.0})
    monkeypatch.setattr(updates, '_codex_version', lambda exe: '')
    monkeypatch.setattr(pi, '_version', lambda exe: '')
    terminal = JudgeTerminal(archeus_home)
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), terminal=terminal)).start()
    assert tc.core.sessions.node is terminal        # before anything is pressed
    tc.terminal = terminal
    yield tc
    tc.stop()


@pytest.mark.parametrize('name,view', [('wide', {'viewport': {'width': 1280, 'height': 900}}),
                                       ('phone', PHONE)])
def test_update_is_confirmed_and_opens_one_window(browser, rig, name, view):
    context, page, errors = _open(browser, rig, **view)
    if name == 'phone':
        page.set_viewport_size({'width': 400, 'height': 860})
    page.evaluate("() => { location.hash = '#/control/resources' }")
    tool = page.locator('[data-tool-setup="claude_code"]')
    button = tool.get_by_role('button', name='Update', exact=True)
    button.click()
    dialog = page.get_by_role('dialog')
    assert 'runs: claude update' in dialog.inner_text()
    assert rig.terminal.launches() == []                    # asked first
    dialog.get_by_role('button', name='Update', exact=True).click()
    tool.get_by_role('status').filter(has_text='Close the window when it is done').wait_for()
    (launch,) = rig.terminal.launches()
    assert launch['argv'][-1] == 'update'
    tool.get_by_role('button', name='Check for updates').wait_for()
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    if SHOTS:
        tool.scroll_into_view_if_needed()
        page.screenshot(path=os.path.join(SHOTS, name + '.png'))
    button.click()
    dialog.get_by_role('button', name='Update', exact=True).click()
    tool.get_by_text('already opening').wait_for()
    assert not tool.get_by_role('status').count() and len(rig.terminal.launches()) == 1
    assert all('409' in e for e in errors), errors          # the refused second press
    context.close()


def test_codex_offers_to_run_its_updater_and_claims_no_update(browser, rig):
    context, page, errors = _open(browser, rig, viewport={'width': 1280, 'height': 900})
    page.evaluate("() => { location.hash = '#/control/resources' }")
    tool = page.locator('[data-tool-setup="codex"]')
    button = tool.get_by_role('button', name='Run its updater', exact=True)
    button.click()
    assert not tool.get_by_role('button', name='Update', exact=True).count()
    dialog = page.get_by_role('dialog')
    said = dialog.inner_text()
    assert 'does not check for newer versions of Codex' in said and 'runs: codex update' in said
    dialog.get_by_role('button', name='Run its updater', exact=True).click()
    tool.get_by_role('status').filter(has_text='Close the window when it is done').wait_for()
    (launch,) = rig.terminal.launches()
    assert launch['argv'][-1] == 'update' and not errors, errors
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
    tool = page.locator('[data-tool-setup="claude_code"]')
    tool.get_by_text('Update on the computer running Archeus').wait_for()
    assert not tool.get_by_role('button', name='Update', exact=True).count()
    assert rig.terminal.launches() == []
    context.unroute_all(behavior='ignoreErrors')
    context.close()
