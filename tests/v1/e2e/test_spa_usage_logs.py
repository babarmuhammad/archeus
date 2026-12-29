"""fyq1766: the Usage and Logs sections against a real Core, wide and on a 400 px phone."""

import os

import pytest

from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from v1.e2e.test_spa_command_close import PHONE, _open

SHOTS = os.environ.get('ARCHEUS_SHOTS')
ACTOR = Ref('user_device', ids.new_id('principal'))


def _shot(page, name):
    if SHOTS:
        page.screenshot(path=os.path.join(SHOTS, name + '.png'), full_page=True)


def _seed(db):
    project, decision = ids.new_id('project'), ids.new_id('route_decision')

    def run(tx, **_):
        for r in (entities.Project(id=project, workspace_id=ids.GLOBAL_WORKSPACE, name='Atlas'),
                  entities.RouteDecision(id=decision, subject=Ref('archeus_call', 'x'),
                                         purpose='planner', project_id=project),
                  entities.UsageLedger(id=ids.new_id('usage_ledger'), route_decision_id=decision,
                                       account_ref='main', tokens_in=1200, cost_usd=0.0042,
                                       basis='partial')):
            tx.insert(r, actor=ACTOR)
        for _n in range(60):
            tx.append(new_event('mission.updated', Ref('mission', ids.new_id('mission')), ACTOR,
                                payload={'title': 'PAYLOADWORD'}, workspace=ids.GLOBAL_WORKSPACE))
        tx.append(new_event('project.created', Ref('project', project), ACTOR, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})


def _narrow(page):
    assert page.evaluate('() => document.documentElement.scrollWidth <= innerWidth')


@pytest.mark.parametrize('name,view', [
    ('wide', {'viewport': {'width': 1280, 'height': 900}}),
    ('phone', dict(PHONE, viewport={'width': 400, 'height': 844}))])
def test_usage_and_logs_show_what_core_holds(browser, core, name, view):
    context, page, errors = _open(browser, core, **view)
    page.evaluate("() => { location.hash = '#/control/usage' }")
    page.get_by_text('No usage recorded yet.').wait_for()
    _shot(page, name + '-usage-empty')
    _seed(core.core.db)
    page.evaluate('() => location.reload()')
    page.locator('[data-usage="main"]').wait_for()
    said = page.locator('[data-usage="main"]').inner_text()
    assert 'at least 1,200' in said and 'unknown' in said and '$0.0042' in said
    # an account nobody registered is still told apart from another one, behind Details
    page.locator('[data-usage="main"]').get_by_text('Details').click()
    page.locator('[data-usage="main"]').get_by_text('main', exact=True).wait_for()
    _shot(page, name + '-usage-account')
    page.get_by_label('Group by').select_option('project')
    page.locator('[data-usage]').get_by_text('Atlas').wait_for()
    _narrow(page)
    _shot(page, name + '-usage')

    # a deep link on a cold load: the log asks Core as soon as it opens
    page.evaluate("() => { location.hash = '#/control/logs' }")
    page.evaluate('() => location.reload()')
    page.locator('[data-event]').first.wait_for()
    seqs = lambda: [int(e) for e in page.locator('[data-event]').evaluate_all(
        'all => all.map((x) => x.dataset.event)')]
    first = seqs()
    assert first == sorted(first, reverse=True) and len(first) == 50
    assert 'PAYLOADWORD' not in page.locator('[data-log]').inner_text()
    _narrow(page)
    _shot(page, name + '-logs')
    older = page.get_by_role('button', name='Load older entries')
    older.focus()
    page.keyboard.press('Enter')
    page.wait_for_function("() => document.querySelectorAll('[data-event]').length > 50")
    both = seqs()
    assert both == sorted(set(both), reverse=True)
    log = page.locator('[data-log]')
    assert 'project.created' in log.inner_text()
    page.get_by_label('Kind').select_option('mission')
    assert 'project.created' not in log.inner_text() and 'mission.updated' in log.inner_text()
    page.get_by_label('Kind').select_option('')

    # Core not answering is said, not left loading
    page.route('**/v1/sync', lambda route: route.abort())
    page.get_by_role('button', name='Show newer').click()
    page.get_by_role('alert').filter(has_text='the log is unavailable').wait_for()
    _shot(page, name + '-logs-error')
    assert not [e for e in errors if 'ERR_FAILED' not in str(e)], errors
    context.close()
