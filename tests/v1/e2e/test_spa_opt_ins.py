"""P20 slice E in a real browser against a real Core (p20-design-gate D6,
ADR-0049): what an execution may load from its settings sources.

Control → Resources lists what an account or a project has and switches it
(rows 33-35); an execution's
inspector shows, beside its Why, the inventory Core recorded at its spawn — the
flags it was given and what became of each item. Every word is Core's record.
Check floors keep a test that silently checks nothing from passing."""

import json
import os
import time

import pytest

from archeus.harnesses import sources

from .conftest import wait
from .test_spa_p16 import Checks, _go, _mission, _open


def _section(page):
    return page.locator('section', has=page.get_by_role(
        'heading', name='What runs started by Archeus may load', exact=True))


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def _on(core, name):
    return [o['name'] for o in core.http('GET', '/v1/opt-ins').json()['opt_ins']
            if o['opted_in']] == [name]


@pytest.mark.parametrize('width', [1280, 400])
def test_what_is_installed_is_listed_and_switched_from_the_list(browser, core, tmp_path,
                                                                monkeypatch, width):
    monkeypatch.setattr(sources, 'MANAGED', str(tmp_path / 'no-managed.json'))
    home = str(tmp_path / 'home')
    name = 'a-server-with-a-long-name-that-must-wrap-on-a-narrow-screen'
    _write(os.path.join(home, '.claude.json'), {'mcpServers': {name: {'command': 'secret-cmd'}}})
    core.http('POST', '/v1/accounts', body={
        'harness_id': 'fake', 'label': 'Work', 'auth_kind': 'api_key', 'home_ref': home,
        'idempotency_key': 'acc-%f' % time.time()})
    check = Checks()
    context, page, errors = _open(browser, core, viewport={'width': width, 'height': 900})
    _go(page, '#/control/resources')
    row = _section(page).locator('[data-loadable="mcp:%s"]' % name)
    row.wait_for()
    check('not switched on here' in row.inner_text(), 'off until switched on')
    check('A run Archeus starts' in _section(page).inner_text(), 'what the switch means')
    own = _section(page).locator('[data-loadable="source:user"]')
    check(own.inner_text().startswith('This account’s settings'), 'the row starts with its name')
    own.get_by_role('button', name='Switch on this account’s settings').click()
    own.get_by_role('dialog').wait_for()
    check('does not count' in own.get_by_role('dialog').inner_text(), 'it says what is not counted')
    own.get_by_role('dialog').get_by_role('button', name='Cancel').click()
    check('secret-cmd' not in page.content(), 'no command line in the page')
    row.get_by_role('button', name='Switch on %s' % name).click()
    dialog = row.get_by_role('dialog')
    dialog.wait_for()
    check(name in dialog.inner_text(), 'the confirmation names it')
    check(core.http('GET', '/v1/opt-ins').json()['opt_ins'] == [], 'nothing before the yes')
    dialog.get_by_role('button', name='Switch on %s' % name).click()
    wait(page, lambda: _on(core, name), what='Core records the opt-in')
    off = row.get_by_role('button', name='Switch off %s' % name)
    off.wait_for()
    off.click()
    row.get_by_role('button', name='Switch on %s' % name).wait_for()
    check(core.http('GET', '/v1/opt-ins').json()['opt_ins'][0]['opted_in'] is False,
          'off without a dialog')
    r = core.http('POST', '/v1/opt-ins', body={
        'owner_id': core.http('GET', '/v1/accounts').json()['accounts'][0]['id'], 'kind': 'mcp',
        'name': name, 'opted_in': True, 'idempotency_key': 'k-%f' % time.time()})
    assert r.status == 200, r.body
    wait(page, lambda: '· switched on here' in row.inner_text(),
         what='a switch made elsewhere reaches the open list')
    check(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),
          'nothing wider than the screen')
    check(not errors, 'no console error: %s' % errors)
    assert check.n == 10
    context.close()


def test_an_execution_shows_what_it_inherited_beside_its_why(browser, core):
    check = Checks()
    _mission(core, 'Inherit nothing')
    deadline = time.monotonic() + 30
    eid = None
    while eid is None and time.monotonic() < deadline:
        evs = core.http('GET', '/v1/events').json()['events']
        eid = next((e['subject']['id'] for e in evs if e['type'] == 'execution.prepared'), None)
        time.sleep(0.1)
    assert eid, 'no execution was prepared'
    context, page, errors = _open(browser, core)
    _go(page, '#/o/execution/%s' % eid)
    inv = page.locator('[data-inventory]')
    inv.wait_for()
    text = inv.inner_text()
    check('Settings sources loaded' in text and 'none' in text, 'no source loaded, said')
    check('only the opted in: none' in text, 'MCP strict with no server')
    check('disabled' in text, 'skills disabled')
    check('predicted before the spawn' in text, 'not claimed as observed')
    check(page.get_by_text('Why', exact=True).count() >= 1, 'beside the Why')
    check(not errors, 'no console error: %s' % errors)
    assert check.n == 6
    context.close()
