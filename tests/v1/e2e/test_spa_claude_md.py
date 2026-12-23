"""fyq1768: the CLAUDE.md section against a real Core, wide and on a 400 px phone."""

import os

import pytest

from v1.e2e.test_spa_command_close import PHONE
from v1.e2e.test_spa_p16 import _open
from v1.judge.http import request

SHOTS = os.environ.get('ARCHEUS_SHOTS')


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + '.png'), full_page=True)


@pytest.mark.parametrize('name,view', [
    ('wide', {'viewport': {'width': 1280, 'height': 900}}),
    ('phone', dict(PHONE, viewport={'width': 400, 'height': 844}))])
def test_read_edit_restore_and_a_change_made_elsewhere(browser, core, tmp_path, monkeypatch,
                                                        name, view):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    home = tmp_path / 'login'
    home.mkdir()
    file = home / 'CLAUDE.md'
    r = request(core.base_url, 'POST', '/v1/accounts', token=core.token, body={
        'harness_id': 'claude_code', 'label': 'mine', 'auth_kind': 'subscription_oauth',
        'home_ref': str(home), 'idempotency_key': 'a'})
    assert r.status == 200, r.json()
    context, page, errors = _open(browser, core, **view)
    page.evaluate("() => { location.hash = '#/control/instructions' }")
    page.get_by_text('This account has no CLAUDE.md yet.').wait_for()
    _shot(page, name + '-claude-md-none')
    box = page.get_by_label('Contents')
    save = page.get_by_role('button', name='Save', exact=True)

    box.fill('# mine\nfirst\n')
    save.focus()
    page.keyboard.press('Enter')
    page.get_by_text('No earlier version yet').wait_for()
    page.wait_for_function("() => !document.querySelector('.instructions .btn.primary')?.textContent.includes('…')")
    page.get_by_text('Nothing to save.').wait_for()
    assert file.read_bytes() == b'# mine\nfirst\n'

    # unsaved text outlives leaving the section, and the page asks before closing
    box.fill('# mine\nsecond\n')
    page.get_by_text('Unsaved changes', exact=True).wait_for()
    assert page.evaluate("() => !window.dispatchEvent(new Event('beforeunload', {cancelable: true}))")
    page.evaluate("() => { location.hash = '#/control/about' }")
    page.get_by_text('This Core').first.wait_for()
    page.evaluate("() => { location.hash = '#/control/instructions' }")
    assert box.input_value() == '# mine\nsecond\n'
    save.click()
    page.locator('[data-version]').wait_for()
    assert file.read_bytes() == b'# mine\nsecond\n'

    page.locator('[data-version]').get_by_role('button', name='View').click()
    assert 'first' in page.locator('[data-version] pre').inner_text()
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    _shot(page, name + '-claude-md-versions')
    page.locator('[data-version]').get_by_role('button', name='Restore').click()
    page.locator('dialog.confirm[open]').get_by_role('button', name='Restore').click()
    page.wait_for_function("() => document.querySelectorAll('[data-version]').length === 2")
    page.wait_for_function("() => document.querySelector('.instructions textarea').value.includes('first')")
    assert file.read_bytes() == b'# mine\nfirst\n'

    # changed on disk while being edited: said, nothing written, the edits kept
    box.fill('# mine\nthird\n')
    file.write_bytes(b'# theirs\n')
    save.click()
    page.get_by_role('alert').filter(has_text='changed on disk').wait_for()
    assert box.input_value() == '# mine\nthird\n' and file.read_bytes() == b'# theirs\n'
    _shot(page, name + '-claude-md-changed')
    page.get_by_role('button', name='Keep my edits, to save over it').click()
    save.click()
    page.wait_for_function("() => document.querySelectorAll('[data-version]').length === 3")
    assert file.read_bytes() == b'# mine\nthird\n'

    # a file that cannot be shown whole is said, not shown in part
    file.write_bytes(b'\xff\xfe')
    page.evaluate('() => location.reload()')
    page.get_by_role('alert').filter(has_text='not UTF-8').wait_for()
    _shot(page, name + '-claude-md-error')
    assert not [e for e in errors if '409' not in str(e)], errors
    context.close()
