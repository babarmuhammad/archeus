"""Inventory row 22 (fyq1805) in a real browser against a real Core: what Archeus knows
about one project, the list each number leads to, and the list's project filter."""
import pytest

from archeus.core.application import knowledge
from archeus.core.domain import ids
from archeus.core.domain.values import Ref

from .conftest import wait
from .test_spa_p16 import Checks, _go, _open
from .test_spa_session_record import _overflows, _shot

PAST = '2020-01-01T00:00:00Z'


def _note(tc, title, pid=None, type='FACT', confirmed=False, **kw):
    actor = Ref('user_device', tc.http('GET', '/v1/sync').json()['client']['principal_id'])

    def make(tx, **_):
        k = knowledge.new_item(tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, type=type,
                               title=title, text=title + '.', source_kind='user',
                               project_id=pid, **kw)
        if confirmed:
            knowledge.confirm(tx, actor=actor, knowledge_item_id=k.id)
    tc.core.db.writer.execute(make, {})


def _project(tc, root, name):
    (root / '.git').mkdir(parents=True)
    return tc.http('POST', '/v1/projects', body={
        'name': name, 'root_paths': [str(root)], 'idempotency_key': name}).json()['project']['id']


@pytest.mark.parametrize('width', [1280, 400])
def test_the_numbers_of_a_project_lead_to_the_list_filtered_that_way(browser, core, tmp_path, width):
    pid = _project(core, tmp_path / 'alpha', 'alpha')
    empty = _project(core, tmp_path / 'empty', 'empty')
    _note(core, 'Plain fact', pid, confirmed=True)
    _note(core, 'Old fact', pid, confirmed=True, valid_until=PAST)
    _note(core, 'A proposal', pid, type='LESSON')
    _note(core, 'Everywhere rule', type='PREFERENCE', confirmed=True)
    check = Checks()
    context, page, errors = _open(browser, core, viewport={'width': width, 'height': 900})
    section = page.locator('section', has=page.get_by_role('heading', name='What Archeus knows'))
    rows = page.locator('[data-knowledge] .title')

    def listed(*titles):
        wait(page, lambda: sorted(rows.all_inner_texts()) == sorted(titles),
             what='the list holds %s, not %s' % (titles, rows.all_inner_texts()))

    def chosen(label):
        return page.get_by_role('combobox', name=label).evaluate(
            'e => e.selectedOptions[0].textContent')

    def number(words):
        _go(page, '#/world/%s' % pid)
        section.get_by_role('link', name=words, exact=True).first.click()      # a total stands first
        wait(page, lambda: page.evaluate('() => document.activeElement.tagName') == 'H1',
             what='focus on the heading')

    _go(page, '#/world/%s' % pid)
    section.get_by_role('link', name='2 confirmed', exact=True).first.wait_for()
    said = section.inner_text()
    for words in ('1 waiting for confirmation', '1 confirmed item is past its valid-until date',
                  'fact', 'lesson', 'Rules that hold everywhere are not counted here.'):
        check(words in said, 'the section says ' + words)
    check('preference' not in said, 'what holds everywhere is not counted')
    # below 600 px the graph is not offered, as everywhere else
    check(section.get_by_role('link', name='Show as a graph').count() == (width >= 600), 'the graph')
    check(not _overflows(page), 'the section fits the width')
    _shot(page, 'knows-%d' % width)

    number('1 confirmed item is past its valid-until date')
    listed('Old fact')
    check(chosen('State') == 'confirmed, past its valid-until date' and chosen('Project') == 'alpha',
          'the filters say what was opened')
    number('1 waiting for confirmation')         # the total, ahead of the type's own
    listed('A proposal')
    number('1 past its valid-until date')
    listed('Old fact')
    check(chosen('Type') == 'fact', 'the type')

    project = page.get_by_role('combobox', name='Project')
    page.get_by_role('combobox', name='Type').select_option('')
    page.get_by_role('combobox', name='State').select_option('')
    listed('Plain fact', 'Old fact', 'A proposal')
    project.select_option(label='No project (rules that hold everywhere)')
    listed('Everywhere rule')
    check(not _overflows(page), 'the filters fit the width')
    _shot(page, 'knowledge-no-project-%d' % width)
    project.select_option(label='All projects')
    listed('Plain fact', 'Old fact', 'A proposal', 'Everywhere rule')

    _go(page, '#/world/%s' % pid)
    section.get_by_role('link', name='Review what waits').click()
    wait(page, lambda: page.locator('[data-review] h3').inner_text() == 'A proposal', what='the review')
    check(chosen('Project') == 'alpha', 'the review of this project')

    _go(page, '#/world/%s' % empty)
    wait(page, lambda: 'Nothing known yet.' in section.inner_text(), what='zero in words')
    check(section.get_by_role('link', name='Review what waits').count() == 0, 'nothing waits')
    check(not errors, errors)
    context.close()
    assert check.n >= 10
