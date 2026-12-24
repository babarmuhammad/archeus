"""fyq1773: a project's CLAUDE.md on its page against a real Core, wide and on a 400 px phone."""

import subprocess

import pytest

from v1.e2e.test_spa_claude_md import _shot
from v1.e2e.test_spa_command_close import PHONE
from v1.e2e.test_spa_p16 import _open
from v1.judge.http import request

BLOCK = '<!-- AUTOGEN:START -->\ntree row\n<!-- AUTOGEN:END -->\n'


@pytest.mark.parametrize('name,view', [
    ('wide', {'viewport': {'width': 1280, 'height': 900}}),
    ('phone', dict(PHONE, viewport={'width': 400, 'height': 844}))])
def test_create_read_by_part_save_and_restore(browser, core, tmp_path, monkeypatch, name, view):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    root = tmp_path / 'repo'
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    file = root / 'CLAUDE.md'
    r = request(core.base_url, 'POST', '/v1/projects', token=core.token,
                body={'name': 'repo', 'root_paths': [str(root)], 'idempotency_key': 'p'})
    assert r.status == 200, r.json()
    context, page, errors = _open(browser, core, **view)
    page.evaluate("(id) => { location.hash = '#/world/' + id }", r.json()['project']['id'])
    page.get_by_text('This project has no CLAUDE.md yet.').wait_for()
    page.get_by_text('uncommitted change of yours').wait_for()
    box = page.get_by_label('Contents')
    save = page.get_by_role('button', name='Save', exact=True)

    box.fill('# mine\nfirst\n')
    save.click()
    page.get_by_text('Nothing to save.').wait_for()
    assert page.get_by_text('No earlier version yet').is_visible()
    assert file.read_bytes() == b'# mine\nfirst\n'

    file.write_text('# mine\nfirst\n' + BLOCK + 'see @docs/a.md\n', encoding='utf-8', newline='\n')
    page.evaluate('() => location.reload()')
    tool = page.locator('[data-part="AUTOGEN"]')
    tool.wait_for()
    assert 'tokens' in tool.inner_text()
    tool.locator('summary').click()
    assert 'tree row' in tool.locator('pre').inner_text()
    page.get_by_text('Not counted, the files').wait_for()
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    _shot(page, name + '-project-claude-md')

    box.fill(box.input_value().replace('first', 'second'))
    save.click()
    page.locator('[data-version]').wait_for()
    assert file.read_bytes() == ('# mine\nsecond\n' + BLOCK + 'see @docs/a.md\n').encode()
    # the version kept has no tool block, so it cannot come back over a file that has one:
    # the next one can
    box.fill(box.input_value().replace('second', 'third'))
    save.click()
    page.wait_for_function("() => document.querySelectorAll('[data-version]').length === 2")
    page.locator('[data-version]').first.get_by_role('button', name='Restore').click()
    page.locator('dialog.confirm[open]').get_by_role('button', name='Restore').click()
    page.wait_for_function("() => document.querySelector('.instructions textarea').value.includes('second')")
    assert file.read_bytes() == ('# mine\nsecond\n' + BLOCK + 'see @docs/a.md\n').encode()
    _shot(page, name + '-project-claude-md-versions')
    assert not errors, errors
    context.close()
