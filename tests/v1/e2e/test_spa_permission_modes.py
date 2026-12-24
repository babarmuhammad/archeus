"""Permission mode and presets in the new-session form, in a real browser against a real
Core whose terminal only records."""
import subprocess

from archeus.core import engine, ports, runtime
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.sessions import FakeSessions
from v1.judge.http import TempCore

import pytest

from .conftest import wait
from .test_spa_new_session import Terminal, _field, _fits
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _shot

MODES = [{'id': 'account', 'name': 'the account’s own', 'meaning': 'as it is set', 'not_for': []},
         {'id': 'plan', 'name': 'plan', 'meaning': 'read-only until you approve', 'not_for': []},
         {'id': 'auto', 'name': 'auto', 'meaning': 'a classifier reviews',
          'not_for': ['fake-large']}]
PRESETS = [{'name': 'Deep', 'meaning': 'hard work', 'model': 'fake-model', 'effort': 'high'}]


@pytest.mark.parametrize('width', [1280, 400])
def test_a_preset_fills_the_fields_and_the_mode_is_sent(browser, archeus_home, tmp_path, width):
    harness = FakeHarness(id='fake_a', capabilities=('interactive', 'resume', 'headless'),
                          models=('fake-model', 'fake-large'), efforts=('low', 'high'))
    terminal = Terminal(archeus_home)
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[harness], callers=[],
        sessions=[FakeSessions('fake_a', modes=MODES, presets=PRESETS)],
        terminal=terminal)).start()
    try:
        folder = tmp_path / 'work'
        subprocess.run(['git', 'init', '-q', str(folder)], check=True)
        r = tc.http('POST', '/v1/projects', body={'name': 'one', 'root_paths': [str(folder)],
                                                  'idempotency_key': 'p1'})
        assert r.status == 200, r.body
        check = Checks()
        context, page, errors = _open(browser, tc, viewport={'width': width, 'height': 900})
        _go(page, '#/control/sessions')
        page.locator('summary', has_text='New session').click()
        form = page.locator('details[data-new-session]')
        start = form.get_by_role('button', name='Start session')
        wait(page, start.is_enabled, what='the form')
        form.get_by_role('button', name='Deep').click()
        check(_field(form, 'Model').input_value() == 'fake-model', 'the preset fills the model')
        check(_field(form, 'Effort').input_value() == 'high', 'and the effort')
        _field(form, 'Model').select_option('fake-large')
        _field(form, 'Permissions').select_option('auto')
        wait(page, start.is_disabled, what='auto is refused for that model')
        check('does not work with fake-large' in form.inner_text(), form.inner_text())
        _field(form, 'Permissions').select_option('plan')
        check('read-only until you approve' in form.inner_text(), 'the meaning is shown')
        check(_fits(form), 'the form fits')
        _shot(page, 'permission-modes-%d' % width)
        start.click()
        wait(page, lambda: terminal.launches(), what='the launch')
        argv = terminal.launches()[0]['argv']
        check(argv[argv.index('--permission-mode') + 1] == 'plan', argv)
        page.locator('a.row-link', has_text='session').first.click()
        wait(page, lambda: 'Permissions: plan' in page.locator('body').inner_text(),
             what='the mode on the session page')
        _shot(page, 'permission-modes-session-%d' % width)
        check(not errors, errors)
        context.close()
    finally:
        tc.stop()
