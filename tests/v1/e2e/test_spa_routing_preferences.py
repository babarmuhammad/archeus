"""The mission's routing preferences form saves what it shows: a choice made in the chat
while the tab is open is in the form, never silently taken back by the next Save."""

from archeus.core.domain.ids import new_ulid as key

from .test_spa_mission_thread import _say
from .test_spa_p16 import _go, _mission, deploy  # noqa: F401 (a fixture)
from .test_spa_p18 import slow  # noqa: F401 (a fixture)
from .test_spa_thread import _context


def test_a_choice_from_the_chat_survives_a_save_of_the_form(browser, slow):  # noqa: F811
    first = slow.http('POST', '/v1/accounts', body={
        'harness_id': 'fake', 'label': 'Alder', 'auth_kind': 'api_key',
        'idempotency_key': key()}).json()['id']
    mid = _mission(slow, 'Keep my choice')

    def prefs(name):
        got = slow.http('GET', '/v1/missions/' + mid).json().get('resource_preferences') or {}
        return got.get(name)

    context, page, errors = _context(browser, slow)
    try:
        _go(page, '#/o/mission/%s/outcome' % mid)
        page.get_by_role('button', name='Set routing preferences').wait_for()
        _say(slow, mid, 'use Alder')
        assert prefs('preferred_accounts') == [first]
        page.locator('dd').get_by_text(first).first.wait_for(state='attached')  # the tab has read it
        page.get_by_role('button', name='Set routing preferences').click()
        field = page.get_by_label('Workers at once')
        field.fill('6')
        page.get_by_role('button', name='Save preferences').click()
        field.wait_for(state='detached')
        assert prefs('preferred_accounts') == [first]

        # set by another client while the form is open: it says so and cannot be saved over them
        page.locator('dd').get_by_text('6', exact=True).first.wait_for(state='attached')
        page.get_by_role('button', name='Set routing preferences').click()
        field.fill('7')
        r = slow.http('POST', '/v1/missions/%s/resources' % mid, body={
            'forbidden_accounts': [first], 'max_cost_band': 'low', 'max_parallel': 4,
            'idempotency_key': key()})
        assert r.status == 200, r.body
        again = page.get_by_role('button', name='show the current ones')
        again.wait_for()
        save = page.get_by_role('button', name='Save preferences')
        assert save.is_disabled() and field.input_value() == '7'
        again.click()
        assert page.evaluate('document.activeElement.tagName') == 'INPUT'
        assert field.input_value() == '4'
        save.click()
        field.wait_for(state='detached')
        assert (prefs('forbidden_accounts'), prefs('max_cost_band'), prefs('max_parallel')) == (
            [first], 'low', 4)
        assert not errors, errors
    finally:
        context.close()


def test_a_form_open_before_the_first_choice_and_one_of_another_mission(browser, slow):  # noqa: F811
    slow.http('POST', '/v1/accounts', body={'harness_id': 'fake', 'label': 'Alder',
                                            'auth_kind': 'api_key', 'idempotency_key': key()})
    one, two = _mission(slow, 'One'), _mission(slow, 'Two')
    context, page, errors = _context(browser, slow)
    try:
        save = page.get_by_role('button', name='Save preferences')
        for mid in (two, one):
            _go(page, '#/o/mission/%s/outcome' % mid)
            page.get_by_role('button', name='Set routing preferences').wait_for()
        page.get_by_role('button', name='Set routing preferences').click()
        page.get_by_label('Workers at once').fill('9')
        _go(page, '#/o/mission/%s/outcome' % two)
        page.get_by_role('heading', name='Two').wait_for()
        assert save.count() == 0                    # what was typed for One is not offered for Two

        page.get_by_role('button', name='Set routing preferences').click()
        assert save.is_enabled()                    # nothing was ever set
        _say(slow, two, 'use Alder')
        page.get_by_text('changed while this form was open').wait_for()
        assert save.is_disabled()
        assert not errors, errors
    finally:
        context.close()
