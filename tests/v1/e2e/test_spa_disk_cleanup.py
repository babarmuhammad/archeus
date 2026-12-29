"""P22-43 in a real browser against a real Core: Control > About looks, lists, and
removes that list after one confirmation, at a desktop and a phone width. Every
folder it walks is one this test made."""

import os
import threading
import time

import pytest

from archeus.core.application import cleanup
from claude_sessions import config, diskgc

from v1.integration.test_fyq1777_disk_cleanup import leftovers, link_folder, put, talk

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open


@pytest.fixture
def home(tmp_path, monkeypatch):
    login = tmp_path / 'login'
    login.mkdir()
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(login))
    monkeypatch.setattr(config, 'config_dir', str(login))
    monkeypatch.setattr(config, '_USERPROFILE', str(tmp_path / 'profile'))
    return login


def test_control_about_shows_the_list_and_removes_it_after_one_confirmation(home, browser, core):
    check = Checks()
    for width in (1280, 400):
        files = leftovers(home)
        chat = talk(home, 'old-%d' % width)
        context, page, errors = _open(browser, core, viewport={'width': width, 'height': 900})
        _go(page, '#/control/about')
        section = page.locator('section').filter(has=page.get_by_role('heading', name='Disk clean-up'))
        section.get_by_role('button', name='Look for leftovers').click()
        wait(page, lambda section=section: 'garden' in section.inner_text(), what='the list is shown')
        for words in ('default', 'Older than 30 days', 'paste-cache', 'file-history'):
            check(words in section.inner_text(), '%s at %d' % (words, width))
        check(all(f.is_file() for f in files), 'looking removes nothing')
        old = section.get_by_role('checkbox', name='Old conversations')
        check(not old.is_checked(), 'old conversations are not selected at first')
        check(section.get_by_role('checkbox', name='Caches and snapshots').is_checked(), 'caches are')
        if width == 400:
            old.check()
        label = 'Remove %s' % ('5 files' if width == 400 else '4 files')
        section.get_by_role('button', name=label).click()
        dialog = page.get_by_role('dialog')
        said = dialog.inner_text()
        check(label in said and 'cannot be undone' in said, said)
        check(('cannot be brought back' in said) == (width == 400), said)
        check(page.evaluate('() => document.documentElement.scrollWidth <= innerWidth'),
              'no sideways scroll at %d' % width)
        check(all(f.is_file() for f in files), 'nothing before the yes')
        dialog.get_by_role('button', name=label).click()
        wait(page, lambda section=section: 'Removed' in section.inner_text(), what='the outcome')
        check(not any(f.exists() for f in files), 'the listed files are gone at %d' % width)
        check(chat.exists() == (width == 1280), 'the conversation only when ticked')
        check(not errors, errors)
        context.close()
        if chat.exists():
            chat.unlink()


def test_the_app_names_a_linked_store_and_a_removal_that_stopped(home, browser, core, tmp_path,
                                                                 monkeypatch):
    check = Checks()
    put(tmp_path / 'outside' / 'p')
    link_folder(home / 'shell-snapshots', tmp_path / 'outside')
    put(home / 'paste-cache' / 'a')
    put(home / 'paste-cache' / 'b')
    real, calls = diskgc._remove, []

    def second_breaks(path, cfg):
        calls.append(path)
        if len(calls) == 2:
            raise RuntimeError('injected')
        return real(path, cfg)
    monkeypatch.setattr(diskgc, '_remove', second_breaks)
    context, page, errors = _open(browser, core, viewport={'width': 400, 'height': 900})
    _go(page, '#/control/about')
    section = page.locator('section').filter(has=page.get_by_role('heading', name='Disk clean-up'))
    section.get_by_role('button', name='Look for leftovers').click()
    wait(page, lambda: 'paste-cache' in section.inner_text(), what='the list is shown')
    check('shell-snapshots: skipped: linked folder' in section.inner_text(), section.inner_text())
    section.get_by_role('button', name='Remove 2 files').click()
    page.get_by_role('dialog').get_by_role('button', name='Remove 2 files').click()
    wait(page, lambda: 'Removed 1 file' in section.inner_text(), what='the outcome')
    check('stopped before the end' in section.inner_text(), section.inner_text())
    check(not errors, errors)
    context.close()


def test_looking_during_a_removal_keeps_the_list_and_then_tells_the_outcome(home, browser, core,
                                                                            monkeypatch):
    check = Checks()
    put(home / 'paste-cache' / 'a')
    put(home / 'paste-cache' / 'b')
    gate, real, usual = threading.Event(), diskgc._remove, cleanup.DEADLINE_S

    def held(path, cfg):
        assert gate.wait(30)
        return real(path, cfg)
    monkeypatch.setattr(diskgc, '_remove', held)
    context, page, errors = _open(browser, core, viewport={'width': 1280, 'height': 900})
    _go(page, '#/control/about')
    section = page.locator('section').filter(has=page.get_by_role('heading', name='Disk clean-up'))
    look = section.get_by_role('button', name='Look for leftovers')
    look.click()
    wait(page, lambda: 'paste-cache' in section.inner_text(), what='the list is shown')
    monkeypatch.setattr(cleanup, 'DEADLINE_S', 0.2)
    try:
        section.get_by_role('button', name='Remove 2 files').click()
        page.get_by_role('dialog').get_by_role('button', name='Remove 2 files').click()
        wait(page, lambda: page.get_by_role('dialog').count() == 0, what='the removal is asked')
        look.click()
        wait(page, lambda: 'A removal is running' in section.inner_text(), what='it is said')
        check('paste-cache' in section.inner_text(), section.inner_text())
        # a removal that ends before its request does is told by that request, and the next look clears it
        wait(page, lambda: 'Still removing' in section.inner_text(), what='its request gave up waiting')
    finally:
        monkeypatch.setattr(cleanup, 'DEADLINE_S', usual)
        gate.set()
    # the files go first and the outcome is written after them: one look between says "running"
    wait(page, lambda: not core.core.api.cleanup._busy(), what='the removal ends')
    check(not any((home / 'paste-cache' / n).exists() for n in 'ab'), 'the files are gone')
    look.click()
    wait(page, lambda: 'Removed 2 files' in section.inner_text(), what='the outcome')
    check('A removal is running' not in section.inner_text(), section.inner_text())
    check(not errors, errors)
    context.close()
