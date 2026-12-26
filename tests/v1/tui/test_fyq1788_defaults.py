"""A project's defaults in the terminal client. Core is a stub: nothing is launched."""
from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC

from .test_fyq1778_new_session import PAGE, PROJECT, _app, _new, _text

DEFAULTS = dict(PROJECT, resource_preferences={'forbidden_accounts': ['acc_1'],
                                               'max_cost_band': 'low'},
                session_defaults={'harness_id': 'fake_a', 'account_id': 'acc_1',
                                  'effort': 'high'},
                session_defaults_now={'harness_id': 'fake_a', 'account_id': 'acc_1',
                                      'effort': 'high'},
                defaults_notes=['Account “work” is disabled.'], session_notes=[])


def test_the_project_page_says_what_applies_and_saves_and_clears():
    app = _app(PAGE, scopes=('observe', 'control', 'admin'), project=DEFAULTS)
    said = _text(app)
    assert 'Defaults' in said and 'never account work' in said and 'cost ceiling low' in said
    assert 'Account “work” is disabled.' in said and 'do not change missions that already' in said
    set_, = [a for a in app._doc.acts if a['label'] == 'Set defaults']
    assert set_['scope'] == 'admin'
    app.execute(set_, {name: '' for name, _label, _req in set_['fields']}
                | {'max_cost_band': 'medium', 'effort': '-'})
    path, body = app.sent.pop()
    assert path == endpoints.set_project_defaults('prj_1') and body['expected_version'] == 1
    assert body['resource_preferences']['forbidden_accounts'] == ['acc_1']
    assert body['resource_preferences']['max_cost_band'] == 'medium'
    assert body['session_defaults'] == {'harness_id': 'fake_a', 'account_id': 'acc_1'}
    clear, = [a for a in app._doc.acts if a['label'] == 'Clear defaults']
    app.execute(clear, {})
    body = app.sent.pop()[1]
    assert body['resource_preferences'] == {} and body['session_defaults'] == {}


def test_new_session_starts_with_the_defaults_and_a_typed_choice_is_for_that_session():
    app = _app(PAGE, project=DEFAULTS)
    labels = dict((n, label) for n, label, _r in _new(app)['fields'])
    assert 'the project’s: work' in labels['account'] and 'high' in labels['effort']
    app.execute(_new(app), {})
    body = app.sent.pop()[1]
    assert (body['harness_id'], body['account_id'], body['model'], body['effort']) == (
        'fake_a', 'acc_1', None, 'high')
    app.execute(_new(app), {'account': '-', 'effort': 'low'})
    body = app.sent.pop()[1]
    assert (body['account_id'], body['effort']) == (None, 'low')


def test_the_mission_line_says_what_came_from_the_project():
    said = SC.from_project({'forbidden_accounts': ['acc_1'], 'max_cost_band': 'low',
                            'from_project': [{'key': 'forbidden_accounts', 'id': 'acc_1'},
                                             {'key': 'max_cost_band', 'id': 'low'}]})
    assert said == ' (from the project: forbidden accounts acc_1, max cost band low)'
    assert SC.from_project({'max_cost_band': 'low'}) == ''
