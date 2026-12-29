"""fyq1796: what Claude Code loads, on a project's page against a real Core."""

import os
import subprocess

import pytest

from archeus.harnesses import sources
from v1.e2e.test_spa_claude_md import _shot
from v1.e2e.test_spa_command_close import PHONE
from v1.e2e.test_spa_p16 import _open
from v1.judge.http import request


@pytest.mark.parametrize('name,view', [
    ('wide', {'viewport': {'width': 1280, 'height': 900}}),
    ('phone', dict(PHONE, viewport={'width': 400, 'height': 844}))])
def test_the_list_beside_the_projects_instructions(browser, core, tmp_path, monkeypatch, name,
                                                   view):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    # the folders above tmp_path are the real person's: no test looks into them
    real, top = sources._claude_mds, os.path.join(os.path.normcase(str(tmp_path)), '')
    monkeypatch.setattr(sources, '_claude_mds', lambda wd: [
        m for m in real(wd) if os.path.normcase(m[2]).startswith(top)])
    root = tmp_path / 'a-rather-long-folder-name-for-a-phone' / 'repo'
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    (root.parent / 'CLAUDE.md').write_text('from above\n@repo/notes.md @repo/gone.md\n',
                                           encoding='utf-8')
    (root / 'notes.md').write_text('n', encoding='utf-8')
    (root / 'CLAUDE.md').write_text('# mine\n', encoding='utf-8')
    r = request(core.base_url, 'POST', '/v1/projects', token=core.token,
                body={'name': 'repo', 'root_paths': [str(root)], 'idempotency_key': 'p'})
    assert r.status == 200, r.json()
    context, page, errors = _open(browser, core, **view)
    page.evaluate("(id) => { location.hash = '#/world/' + id }", r.json()['project']['id'])
    above = page.locator('.loaded li[data-kind="parent"]')
    above.first.wait_for()
    assert above.count() == 1                       # the empty places are counted, not listed
    text = above.inner_text()
    assert 'repo/notes.md: there' in text and 'repo/gone.md: missing' in text
    page.get_by_text('more places in parent folders have no file').wait_for()
    page.get_by_text('imports are not counted').wait_for()
    page.get_by_text('No Claude Code account is registered').wait_for()
    assert 'from above' not in page.locator('.loaded').inner_text()
    assert page.locator('.loaded button').count() == 1      # only the project's own file
    page.locator('.loaded button').click()
    assert page.evaluate("() => document.activeElement.tagName") == 'TEXTAREA'

    # a save here changes the list too
    mine = page.locator('.loaded li[data-kind="project"]').first
    before = mine.inner_text()
    page.get_by_label('Contents').fill('# mine\n' + 'more ' * 100)
    page.get_by_role('button', name='Save', exact=True).click()
    page.wait_for_function(
        "t => document.querySelector('.loaded li[data-kind=\"project\"]').innerText !== t",
        arg=before)
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')
    _shot(page, name + '-loaded-claude-md')
    assert not errors, errors
    context.close()
