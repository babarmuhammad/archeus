"""Hiding a project and the folder field, by keyboard, in a real browser against a real Core.
Every folder is made here; the home folder and the drive list are pinned."""
import os
import subprocess

import pytest

from archeus.infra import folders

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot


@pytest.mark.parametrize('width', [1280, 400])
def test_a_folder_is_picked_by_keyboard_and_a_project_hidden(browser, core, tmp_path,
                                                             monkeypatch, width):
    home = tmp_path / 'home'
    for name in ('alpha', 'alps'):
        (home / name).mkdir(parents=True)
    subprocess.run(['git', 'init', '-q', str(home / 'alpha')], check=True)
    (home / 'alfile.txt').write_text('x')
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setattr(folders, 'drive_roots', lambda *a: [])
    check = Checks()
    context, page, errors = _open(browser, core, viewport={'width': width, 'height': 900})

    _go(page, '#/world')
    page.locator('summary', has_text='New project').click()
    page.get_by_label('Name').fill('one')
    field = page.get_by_role('combobox', name='Root path on the computer running Archeus')
    field.focus()
    options = page.get_by_role('option')
    wait(page, lambda: options.all_inner_texts() == [str(home)], what='the home folder is offered')
    field.fill(str(home / 'al'))
    wait(page, lambda: options.all_inner_texts() == [str(home / 'alpha'), str(home / 'alps')],
         what='the folders, no file')
    check('Not a folder on that computer' in page.locator('.folder-field').inner_text(),
          'a folder that is not there says so')
    field.press('Escape')
    check(options.count() == 0 and field.get_attribute('aria-expanded') == 'false',
          'Escape closes')
    field.press('ArrowDown')
    wait(page, lambda: options.count() == 2, what='an arrow opens it again')
    check(field.get_attribute('aria-activedescendant') == options.nth(0).get_attribute('id'),
          'the arrow names the row')
    field.press('ArrowDown')
    field.press('ArrowUp')
    check(not _overflows(page), 'the list fits the width')
    _shot(page, 'folders-%d' % width)
    field.press('Enter')
    check(field.input_value() == str(home / 'alpha') + os.sep, 'Enter takes the folder')
    field.fill(str(home / 'alp'))
    wait(page, lambda: options.count() == 2, what='typed again')
    field.press('ArrowDown')
    field.press('Tab')
    check(field.input_value() == str(home / 'alpha') + os.sep, 'Tab takes it')
    check(not field.evaluate('e => e === document.activeElement'), 'and moves on')
    page.get_by_role('button', name='Create project').click()
    row = page.locator('[data-project]')
    wait(page, lambda: row.count() == 1, what='the project is made')

    row.locator('a').click()
    page.get_by_role('button', name='Hide project').click()
    dialog = page.locator('dialog[open]')
    check('needs you is still shown' in dialog.inner_text(), 'it says what does not change')
    dialog.get_by_role('button', name='Hide project').click()
    wait(page, lambda: page.get_by_role('button', name='Show again').count() == 1, what='hidden')
    _go(page, '#/world')
    wait(page, lambda: 'Every project is hidden.' in page.locator('main').inner_text(), what='left out')
    check(row.count() == 0, 'no row')
    page.get_by_label('Show hidden projects').check()
    check('Hidden' in row.inner_text(), 'marked')
    check(not _overflows(page), 'the hidden row fits the width')
    _shot(page, 'hidden-%d' % width)
    row.get_by_role('button', name='Show again').click()
    wait(page, lambda: page.get_by_label('Show hidden projects').count() == 0
         and row.get_by_role('button').count() == 0, what='back in the list')
    assert not errors, errors
    context.close()
