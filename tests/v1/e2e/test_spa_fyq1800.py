"""Row 37, list only, in a real browser against a real Core: Control → Resources
shows the hooks of an account, on a wide and on a narrow screen. No command is run."""

import time

import pytest

from archeus.harnesses import sources

from .test_spa_opt_ins import _section, _write
from .test_spa_p16 import Checks, _go, _open


@pytest.mark.parametrize('width', [1280, 400])
def test_the_hooks_of_an_account_are_listed_from_their_count(browser, core, tmp_path,
                                                             monkeypatch, width):
    monkeypatch.setattr(sources, 'MANAGED', str(tmp_path / 'no-managed.json'))
    home = str(tmp_path / 'home')
    long = 'guard-' + 'x' * 180
    _write(str(tmp_path / 'home' / 'settings.json'), {
        'hooks': {'PreToolUse': [{'matcher': 'Bash', 'hooks': [
            {'type': 'command', 'command': long, 'timeout': 30}]}]},
        'hooks_disabled': {'Stop': [{'hooks': [{'type': 'command', 'command': 'parked'}]}]}})
    core.http('POST', '/v1/accounts', body={
        'harness_id': 'fake', 'label': 'Work', 'auth_kind': 'api_key', 'home_ref': home,
        'idempotency_key': 'acc-%f' % time.time()})
    check = Checks()
    context, page, errors = _open(browser, core, viewport={'width': width, 'height': 900})
    _go(page, '#/control/resources')
    section = _section(page)
    own = section.locator('[data-loadable="source:user"]')
    own.get_by_role('button', name='See the hooks').click()
    hooks = section.locator('[data-hooks]')
    hooks.locator('li').first.wait_for()
    said = hooks.inner_text()
    check(long in said and 'Before Claude runs a tool' in said and 'Bash' in said, 'the hook')
    check('parked' in said and 'Switched off' in said, 'the parked one says it is off')
    check('adds Archeus’s own policy hook' in said, 'what Archeus runs load')
    check(page.evaluate('document.activeElement.hasAttribute("data-hooks")'), 'focus follows')
    check(hooks.locator('button').count() == 0, 'nothing to edit or switch')
    check(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),
          'nothing wider than the screen')
    section.get_by_role('button', name='Hide hooks').click()
    check(section.locator('[data-hooks]').count() == 0, 'closes again')
    check(not errors, 'no console error: %s' % errors)
    assert check.n == 8
    context.close()
